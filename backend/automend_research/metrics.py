"""
Evaluation metrics. Every metric states its numerator and denominator in METRIC_DEFINITIONS.

Input: prediction records written by the experiment runner (one per scenario x method).
Failed predictions are kept and count as incorrect; they are never dropped.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .dataset import GT_LABELS

GT = [lb.value for lb in GT_LABELS]
EXTRA_PRED = ["insufficient_evidence", "FAILED"]
PHYSICAL = {"storage_health_warning", "thermal_anomaly", "gpu_abnormality"}

METRIC_DEFINITIONS = {
    "accuracy": "scenarios whose final label equals the ground-truth label / all scenarios (failed and "
                "abstained predictions count as incorrect)",
    "precision[c]": "scenarios predicted c and labelled c / scenarios predicted c",
    "recall[c]": "scenarios predicted c and labelled c / scenarios labelled c",
    "macro_f1": "unweighted mean of per-class F1 over the 10 ground-truth classes",
    "weighted_f1": "per-class F1 weighted by ground-truth support",
    "false_positive_rate[c]": "scenarios predicted c but not labelled c / scenarios not labelled c",
    "coverage": "scenarios with a non-abstaining, non-failed prediction / all scenarios",
    "evidence_grounding_rate": "output claims whose label is supported by the ground-truth annotation AND that "
                               "cite at least one available evidence item relevant to that label / all output "
                               "claims (output claims = claims not rejected by a verifier)",
    "unsupported_output_rate": "output claims whose label is NOT in the ground-truth supported labels / all "
                               "output claims",
    "unsupported_claim_rejection_rate": "raw claims whose label is not ground-truth-supported and that the "
                                        "verifier rejected / all raw claims whose label is not supported",
    "false_rejection_rate": "raw claims whose label is ground-truth-supported and that the verifier rejected / "
                            "all raw ground-truth-supported claims",
    "verification_coverage": "raw claims that received a verifier status other than INSUFFICIENT_EVIDENCE / all "
                             "raw claims (methods with a verifier only)",
    "human_escalation_rate": "scenarios with at least one escalated finding or human-review flag / all scenarios",
    "severity_accuracy": "scenarios whose final severity equals the ground-truth severity / all scenarios",
    "unnecessary_replacement_rate": "scenarios where a repair/replacement was suggested for a physical fault "
                                    "that is not the ground-truth label / all scenarios",
    "repair_cost_mae": "not computable: the benchmark has no ground-truth repair costs",
    "success_rate": "predictions that completed without failure / all predictions",
    "latency_ms": "wall-clock time per scenario for the whole method (includes LLM calls)",
}


def _safe(n: float, d: float) -> Optional[float]:
    return None if d == 0 else n / d


def classification(preds: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    y = [p["gt_label"] for p in preds]
    yhat = [p["final_label"] if p.get("status") == "ok" else "FAILED" for p in preds]
    cols = GT + EXTRA_PRED
    cm = {g: {c: 0 for c in cols} for g in GT}
    for a, b in zip(y, yhat):
        cm[a][b if b in cols else "FAILED"] += 1
    per = {}
    n = len(y)
    for c in GT:
        tp = cm[c][c]
        fp = sum(cm[g][c] for g in GT if g != c)
        fn = sum(cm[c][k] for k in cols if k != c)
        tn = n - tp - fp - fn
        p, r = _safe(tp, tp + fp), _safe(tp, tp + fn)
        f1 = None if p is None or r is None or (p + r) == 0 else 2 * p * r / (p + r)
        if p is not None and r is not None and p + r == 0:
            f1 = 0.0
        per[c] = {"precision": p, "recall": r, "f1": f1, "support": tp + fn,
                  "false_positive_rate": _safe(fp, fp + tn)}
    f1s = [(per[c]["f1"] or 0.0) for c in GT if per[c]["support"] > 0]
    sup = [per[c]["support"] for c in GT if per[c]["support"] > 0]
    correct = sum(a == b for a, b in zip(y, yhat))
    return {
        "n": n, "accuracy": _safe(correct, n),
        "macro_f1": float(np.mean(f1s)) if f1s else None,
        "weighted_f1": float(np.average(f1s, weights=sup)) if f1s else None,
        "coverage": _safe(sum(b not in EXTRA_PRED for b in yhat), n),
        "per_class": per, "confusion_matrix": {"rows_ground_truth": GT, "columns_predicted": cols, "matrix": cm},
        "note": "precision is None for classes never predicted; F1 counts as 0 in macro averages in that case",
    }


def evidence(preds: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    raw = out_ = grounded = unsup_out = 0
    unsup_raw = unsup_rej = sup_raw = sup_rej = covered = verified_claims = 0
    has_verifier = any(p.get("has_verifier") for p in preds)
    for p in preds:
        supported = set(p.get("gt_supported_labels", []))
        for c in p.get("claims", []):
            if c["label"] == "insufficient_evidence":
                continue  # abstentions are not conclusions
            raw += 1
            ok_label = c["label"] in supported or (c["label"] == "normal" and not supported)
            if ok_label:
                sup_raw += 1
                sup_rej += bool(c.get("rejected"))
            else:
                unsup_raw += 1
                unsup_rej += bool(c.get("rejected"))
            if c.get("verifier_status") is not None:
                verified_claims += 1
                covered += c["verifier_status"] != "INSUFFICIENT_EVIDENCE"
            if not c.get("rejected"):
                out_ += 1
                grounded += ok_label and bool(c.get("cites_available_relevant_evidence"))
                unsup_out += not ok_label
    return {
        "raw_claims": raw, "output_claims": out_,
        "evidence_grounding_rate": _safe(grounded, out_),
        "unsupported_output_rate": _safe(unsup_out, out_),
        "unsupported_claim_rejection_rate": _safe(unsup_rej, unsup_raw) if has_verifier else None,
        "false_rejection_rate": _safe(sup_rej, sup_raw) if has_verifier else None,
        "verification_coverage": _safe(covered, raw) if has_verifier else None,
        "human_escalation_rate": _safe(sum(bool(p.get("escalated")) for p in preds), len(preds)),
        "counts": {"unsupported_raw": unsup_raw, "unsupported_rejected": unsup_rej,
                   "supported_raw": sup_raw, "supported_rejected": sup_rej},
    }


def recommendation(preds: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    sev = sum(p.get("status") == "ok" and p.get("final_severity") == p["gt_severity"] for p in preds)
    unnecessary = 0
    for p in preds:
        if any(r.get("repair_or_replacement_considered") and r.get("fault_label") in PHYSICAL
               and r.get("fault_label") != p["gt_label"] for r in p.get("recommendations", [])):
            unnecessary += 1
    return {"severity_accuracy": _safe(sev, len(preds)),
            "unnecessary_replacement_rate": _safe(unnecessary, len(preds)),
            "repair_cost_mae": None, "repair_cost_mae_reason": METRIC_DEFINITIONS["repair_cost_mae"],
            "expert_usefulness": None, "expert_usefulness_reason": "requires independent expert ratings (Phase 5)"}


def performance(preds: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    lat = np.array([p["latency_ms"] for p in preds], dtype=float) if preds else np.array([])
    cpu = [p.get("cpu_time_ms") for p in preds if p.get("cpu_time_ms") is not None]
    mem = [p.get("peak_python_alloc_kb") for p in preds if p.get("peak_python_alloc_kb") is not None]
    pt = [p["prompt_tokens"] for p in preds if p.get("prompt_tokens") is not None]
    ct = [p["completion_tokens"] for p in preds if p.get("completion_tokens") is not None]
    prov = Counter(x for p in preds for x in p.get("providers", []))
    return {
        "n": len(preds),
        "latency_ms": {"mean": float(lat.mean()) if lat.size else None,
                       "median": float(np.median(lat)) if lat.size else None,
                       "p95": float(np.percentile(lat, 95)) if lat.size else None},
        "llm_latency_ms_mean": _mean([p.get("llm_latency_ms") for p in preds]),
        "local_processing_ms_mean": _mean([p["latency_ms"] - (p.get("llm_latency_ms") or 0) for p in preds]),
        "cpu_time_ms_mean": _mean(cpu), "peak_python_alloc_kb_max": max(mem) if mem else None,
        "prompt_tokens_total": sum(pt) if pt else None, "completion_tokens_total": sum(ct) if ct else None,
        "token_reporting_coverage": _safe(len(pt), len(preds)),
        "llm_calls_total": sum(p.get("llm_calls", 0) for p in preds),
        "success_rate": _safe(sum(p.get("status") == "ok" for p in preds), len(preds)),
        "fallback_rate": _safe(sum(bool(p.get("fallback_used")) for p in preds), len(preds)),
        "provider_counts": dict(prov),
    }


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return float(np.mean(xs)) if xs else None


def compute_all(preds: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    by_method: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for p in preds:
        by_method[p["method"]].append(p)
    return {m: {"classification": classification(ps), "evidence": evidence(ps),
                "recommendation": recommendation(ps), "performance": performance(ps)}
            for m, ps in sorted(by_method.items())}
