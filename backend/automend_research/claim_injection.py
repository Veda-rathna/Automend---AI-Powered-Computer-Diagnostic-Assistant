"""
Claim-injection evaluation of evidence verifiers (component-level experiment).

Purpose: measure how a verifier treats diagnostic claims whose truth is known, without
calling any LLM. Claims are *scripted* from fixed templates (families below), attached to
benchmark scenarios, and passed to each verifier. This isolates verifier behaviour from
model behaviour. It is NOT an end-to-end diagnostic accuracy experiment, and the claims
are not LLM outputs.

Validity note (must be reported with any result): on synthetic records the ground-truth
`supported_labels` are produced with the same cut-offs that the deterministic DEVL uses,
so DEVL agreement with ground truth on *complete* synthetic snapshots is expected by
construction. The informative parts are (a) the contrast with the baselines and
(b) behaviour when sensors are removed.

Claim families (template, applied per scenario):
  correct                gt label (or `normal`) citing the ground-truth evidence IDs
  correct_bad_citation   gt fault label citing an available but irrelevant evidence item
  hallucinated_fault     every fault label that is not supported, citing that label's own metric IDs
  misattributed_hardware storage_health_warning / thermal_anomaly citing only utilisation IDs
  false_normal           `normal` on a fault scenario, citing CPU and memory IDs

Verifiers compared:
  none           pass-through (what Method C does): every claim is asserted
  citation_check asserts a claim when it cites >=1 item and every cited ID exists and is available
                 (a simple grounding check that validates references, not values)
  devl           deterministic DEVL (devl.py)

Outcome of a claim: asserted (VERIFIED / PARTIALLY_VERIFIED), escalated (HUMAN_REVIEW_REQUIRED),
abstained (INSUFFICIENT_EVIDENCE) or rejected (UNSUPPORTED / CONTRADICTED).
"""

from __future__ import annotations

import copy
import json
import random
from dataclasses import dataclass
from math import sqrt
from typing import Any, Dict, Iterable, List, Optional

from .dataset import Scenario
from .devl import DeterministicVerifier
from .schemas import (
    Claim, DiagnosticCategory, FaultLabel, Finding, FindingType, LABEL_CATEGORY, ProducedBy,
    ProducerKind, Severity, TelemetrySnapshot, VerificationStatus as VS,
)

EXPERIMENT_VERSION = "claim-injection-1.0"
FAMILIES = ["correct", "correct_bad_citation", "hallucinated_fault", "misattributed_hardware", "false_normal"]
VERIFIERS = ["none", "citation_check", "devl"]
OUTCOMES = ["asserted", "escalated", "abstained", "rejected"]
_FAULTS = [lb for lb in FaultLabel if lb not in (FaultLabel.NORMAL, FaultLabel.INSUFFICIENT_EVIDENCE)]
_STATUS_OUTCOME = {
    VS.VERIFIED: "asserted", VS.PARTIALLY_VERIFIED: "asserted", VS.HUMAN_REVIEW_REQUIRED: "escalated",
    VS.INSUFFICIENT_EVIDENCE: "abstained", VS.UNSUPPORTED: "rejected", VS.CONTRADICTED: "rejected",
}


@dataclass
class InjectedClaim:
    scenario_id: str
    variant: str
    family: str
    label: FaultLabel
    evidence_ids: List[str]
    supported: bool  # ground truth: does the scenario support this label?


def _ids_for_metrics(snap: TelemetrySnapshot, metrics: Iterable[str]) -> List[str]:
    out = []
    for m in metrics:
        out += [e.evidence_id for e in snap.metric(m)]
    return out


def build_claims(sc: Scenario, verifier: DeterministicVerifier) -> List[InjectedClaim]:
    gt = sc.raw["ground_truth"]
    gt_label = FaultLabel(gt["label"])
    supported = set(gt.get("supported_labels", []))
    variant = sc.raw.get("variant", "")
    rules = verifier.rules
    snap = sc.snapshot
    claims: List[InjectedClaim] = []

    def add(family, label, ids, is_sup):
        claims.append(InjectedClaim(sc.id, variant, family, label, list(ids), is_sup))

    add("correct", gt_label, gt.get("evidence_ids", []), True)
    if gt_label != FaultLabel.NORMAL:
        relevant = set(rules.relevant_metrics(gt_label))
        irrelevant = [e.evidence_id for e in snap.evidence if e.available and e.metric not in relevant]
        if irrelevant:
            add("correct_bad_citation", gt_label, irrelevant[:1], True)
        add("false_normal", FaultLabel.NORMAL, _ids_for_metrics(snap, ["cpu.utilization_percent",
                                                                       "memory.utilization_percent"]), False)
    for lb in _FAULTS:
        if lb.value in supported or lb == gt_label:
            continue
        add("hallucinated_fault", lb, _ids_for_metrics(snap, rules.relevant_metrics(lb)), False)
    util_ids = _ids_for_metrics(snap, ["cpu.utilization_percent", "memory.utilization_percent"])
    for lb in (FaultLabel.STORAGE_HEALTH_WARNING, FaultLabel.THERMAL_ANOMALY):
        if lb.value not in supported:
            add("misattributed_hardware", lb, util_ids, False)
    return claims


def _finding(c: InjectedClaim, idx: int) -> Finding:
    abnormal = c.label != FaultLabel.NORMAL
    return Finding(
        finding_id=f"{c.scenario_id}-INJ{idx}", scenario_id=c.scenario_id, agent_name="claim_injection",
        diagnostic_category=LABEL_CATEGORY.get(c.label, DiagnosticCategory.NONE), fault_label=c.label,
        finding_type=FindingType.SUSPECTED_FAULT if abnormal else FindingType.NORMAL,
        severity=Severity.MEDIUM if abnormal else Severity.NONE, confidence=0.5,
        claims=[Claim("C1", f"scripted {c.family} claim", c.label, c.evidence_ids, "scripted", 0.5)],
        produced_by=ProducedBy(ProducerKind.MOCK, "claim_injection", provider="scripted"),
    )


def citation_check(c: InjectedClaim, snap: TelemetrySnapshot) -> str:
    if not c.evidence_ids:
        return "rejected"
    for eid in c.evidence_ids:
        e = snap.by_id(eid)
        if e is None or not e.available:
            return "rejected"
    return "asserted"


def drop_sensors(snap: TelemetrySnapshot, p: float, rng: random.Random) -> TelemetrySnapshot:
    s = copy.deepcopy(snap)
    for e in s.evidence:
        if e.available and rng.random() < p:
            e.available = False
            e.value = None
            e.note = (e.note + "; " if e.note else "") + "dropped by claim-injection sweep"
    return s


def evaluate(scenarios: List[Scenario], verifier: Optional[DeterministicVerifier] = None,
             drop_p: float = 0.0, seed: int = 0) -> List[Dict[str, Any]]:
    """One row per (claim, verifier). Raw rows are what gets stored; metrics are derived."""
    verifier = verifier or DeterministicVerifier()
    rng = random.Random(seed)
    rows: List[Dict[str, Any]] = []
    for sc in scenarios:
        claims = build_claims(sc, verifier)
        snap = drop_sensors(sc.snapshot, drop_p, rng) if drop_p > 0 else sc.snapshot
        for i, c in enumerate(claims):
            vr = verifier.verify(_finding(c, i), snap)
            base = {"scenario_id": c.scenario_id, "variant": c.variant, "family": c.family,
                    "label": c.label.value, "evidence_ids": c.evidence_ids, "supported": c.supported,
                    "drop_p": drop_p, "seed": seed}
            rows.append({**base, "verifier": "none", "outcome": "asserted", "status": None})
            rows.append({**base, "verifier": "citation_check", "outcome": citation_check(c, snap), "status": None})
            rows.append({**base, "verifier": "devl", "outcome": _STATUS_OUTCOME[vr.overall_status],
                         "status": vr.overall_status.value,
                         "rules": sorted({r for cv in vr.claim_verifications for r in cv.rule_ids})})
    return rows


def wilson(k: int, n: int, z: float = 1.959964) -> Dict[str, Optional[float]]:
    if n == 0:
        return {"k": 0, "n": 0, "rate": None, "lo": None, "hi": None}
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return {"k": k, "n": n, "rate": p, "lo": max(0.0, c - h), "hi": min(1.0, c + h)}


METRIC_DEFINITIONS = {
    "unsupported_pass_rate": "unsupported claims asserted or escalated / all unsupported claims",
    "unsupported_rejection_rate": "unsupported claims rejected / all unsupported claims",
    "unsupported_abstention_rate": "unsupported claims abstained (INSUFFICIENT_EVIDENCE) / all unsupported claims",
    "supported_retention_rate": "supported claims asserted or escalated / all supported claims",
    "false_rejection_rate": "supported claims rejected / all supported claims",
    "supported_abstention_rate": "supported claims abstained / all supported claims",
    "citation_error_flag_rate": "correct_bad_citation claims that DEVL marked with rule R3 / all such claims (devl only)",
}


def summarise(rows: List[Dict[str, Any]], by: Optional[str] = None) -> Dict[str, Any]:
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        key = r["verifier"] if by is None else f"{r['verifier']}|{r[by]}"
        groups.setdefault(key, []).append(r)
    out = {}
    for key, rs in sorted(groups.items()):
        sup = [r for r in rs if r["supported"]]
        uns = [r for r in rs if not r["supported"]]
        passed = lambda r: r["outcome"] in ("asserted", "escalated")
        m = {
            "unsupported_pass_rate": wilson(sum(passed(r) for r in uns), len(uns)),
            "unsupported_rejection_rate": wilson(sum(r["outcome"] == "rejected" for r in uns), len(uns)),
            "unsupported_abstention_rate": wilson(sum(r["outcome"] == "abstained" for r in uns), len(uns)),
            "supported_retention_rate": wilson(sum(passed(r) for r in sup), len(sup)),
            "false_rejection_rate": wilson(sum(r["outcome"] == "rejected" for r in sup), len(sup)),
            "supported_abstention_rate": wilson(sum(r["outcome"] == "abstained" for r in sup), len(sup)),
        }
        bad = [r for r in rs if r["family"] == "correct_bad_citation"]
        if key.startswith("devl") and bad:
            m["citation_error_flag_rate"] = wilson(sum("R3" in r.get("rules", []) for r in bad), len(bad))
        out[key] = m
    return out


def family_table(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Dict[str, int]]]:
    """Counts of outcomes per family and verifier."""
    t: Dict[str, Dict[str, Dict[str, int]]] = {}
    for r in rows:
        t.setdefault(r["family"], {}).setdefault(r["verifier"], {o: 0 for o in OUTCOMES})[r["outcome"]] += 1
    return t


def dumps_rows(rows: List[Dict[str, Any]]) -> str:
    return "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
