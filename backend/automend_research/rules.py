"""
Deterministic rule layer.

Used by:
* Method A (rule-based baseline) via ``RuleEngine.diagnose``.
* The deterministic DEVL, via ``evaluate_label`` (support / normal predicates).
* Agents' offline fallback (rules restricted to the agent's categories).

Semantics of the threshold config (``config/thresholds_v1.json``):
* ``support``: label is supported if ANY predicate holds on an AVAILABLE metric.
* ``normal``: evidence actively indicates "not this fault" if ALL predicates on
  available metrics hold and at least one of them is available.
* ``critical``: any predicate holding marks a safety-relevant condition.
Unavailable metrics are never treated as normal.

Note on validity: Method A and the DEVL share these predicates. Comparisons between
them must say so (see research/methodology/system_architecture.md §7).
"""

from __future__ import annotations

import json
import operator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .schemas import (
    LABEL_CATEGORY, Claim, DiagnosticCategory, FaultLabel, Finding, FindingType, ProducedBy,
    ProducerKind, Severity, TelemetrySnapshot,
)

DEFAULT_CONFIG = Path(__file__).parent / "config" / "thresholds_v1.json"

_OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt,
        "==": operator.eq, "!=": operator.ne, "in": None}


def load_config(path: Optional[Path] = None) -> Dict[str, Any]:
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as fh:
        cfg = json.load(fh)
    for label, spec in cfg["labels"].items():
        FaultLabel(label)  # raises on unknown label
        for block in spec.values():
            for metric, (op, _) in block.items():
                if op not in _OPS:
                    raise ValueError(f"{label}: unknown operator {op} for {metric}")
    return cfg


def _holds(value: Any, op: str, ref: Any) -> bool:
    if op == "in":
        return isinstance(value, str) and value.strip().upper() in {str(r).strip().upper() for r in ref}
    if isinstance(ref, bool) or isinstance(value, bool) or isinstance(ref, str) or isinstance(value, str):
        if op not in ("==", "!="):
            return False
        if isinstance(ref, str) and isinstance(value, str):
            return _OPS[op](value.strip().upper(), ref.strip().upper())
        return _OPS[op](value, ref)
    try:
        return _OPS[op](float(value), float(ref))
    except (TypeError, ValueError):
        return False


@dataclass
class LabelEvaluation:
    label: FaultLabel
    supported: Optional[bool]               # None = no support metric available
    normal: bool                            # evidence actively indicates no fault
    critical: bool
    relevant_metrics: List[str]
    supporting_ids: List[str] = field(default_factory=list)
    normal_ids: List[str] = field(default_factory=list)
    missing_metrics: List[str] = field(default_factory=list)


class RuleSet:
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or load_config()
        self.version = self.config["version"]
        self.labels = {FaultLabel(k): v for k, v in self.config["labels"].items()}
        self.priority = [FaultLabel(x) for x in self.config["primary_label_priority"]]
        self.physical = {FaultLabel(x) for x in self.config["physical_fault_labels"]}
        self.utilisation_metrics = set(self.config["utilisation_metrics"])
        self.normal_required = list(self.config["normal_requires_available"])

    def relevant_metrics(self, label: FaultLabel) -> List[str]:
        spec = self.labels.get(label, {})
        out: List[str] = []
        for block in spec.values():
            for m in block:
                if m not in out:
                    out.append(m)
        return out

    def evaluate(self, snapshot: TelemetrySnapshot, label: FaultLabel) -> LabelEvaluation:
        spec = self.labels[label]
        ev = LabelEvaluation(label, None, False, False, self.relevant_metrics(label))
        any_support_avail = False
        for metric, (op, ref) in spec.get("support", {}).items():
            items = [e for e in snapshot.metric(metric) if e.available]
            if not items:
                ev.missing_metrics.append(metric)
                continue
            any_support_avail = True
            for e in items:
                if _holds(e.value, op, ref):
                    ev.supporting_ids.append(e.evidence_id)
        if any_support_avail:
            ev.supported = bool(ev.supporting_ids)
        normal_checked, normal_ok = 0, True
        for metric, (op, ref) in spec.get("normal", {}).items():
            for e in (x for x in snapshot.metric(metric) if x.available):
                normal_checked += 1
                if _holds(e.value, op, ref):
                    ev.normal_ids.append(e.evidence_id)
                else:
                    normal_ok = False
        ev.normal = normal_checked > 0 and normal_ok and not ev.supporting_ids
        for metric, (op, ref) in spec.get("critical", {}).items():
            if any(_holds(e.value, op, ref) for e in snapshot.metric(metric) if e.available):
                ev.critical = True
        return ev

    def evaluate_all(self, snapshot: TelemetrySnapshot,
                     labels: Optional[Iterable[FaultLabel]] = None) -> Dict[FaultLabel, LabelEvaluation]:
        return {lb: self.evaluate(snapshot, lb) for lb in (labels or self.labels)}

    def is_normal(self, snapshot: TelemetrySnapshot) -> Tuple[Optional[bool], List[str]]:
        """True: core metrics available and no label supported. None: not enough evidence."""
        missing = [m for m in self.normal_required if not snapshot.is_available(m)]
        if missing:
            return None, missing
        fired = [lb for lb, ev in self.evaluate_all(snapshot).items() if ev.supported]
        return (not fired), []


_SEVERITY = {
    FaultLabel.STORAGE_HEALTH_WARNING: Severity.HIGH,
    FaultLabel.THERMAL_ANOMALY: Severity.HIGH,
    FaultLabel.APPLICATION_CRASH: Severity.MEDIUM,
    FaultLabel.NETWORK_CONNECTIVITY: Severity.MEDIUM,
    FaultLabel.BACKGROUND_PROCESS_OVERLOAD: Severity.MEDIUM,
    FaultLabel.DISK_IO_BOTTLENECK: Severity.MEDIUM,
    FaultLabel.MEMORY_PRESSURE: Severity.MEDIUM,
    FaultLabel.CPU_SATURATION: Severity.MEDIUM,
    FaultLabel.GPU_ABNORMALITY: Severity.LOW,
}


class RuleEngine:
    """Method A. Deterministic, no LLM. Also used as the offline fallback."""

    method_name = "A_rules"

    def __init__(self, rules: Optional[RuleSet] = None):
        self.rules = rules or RuleSet()

    def diagnose(self, snapshot: TelemetrySnapshot, scenario_id: str,
                 categories: Optional[Sequence[DiagnosticCategory]] = None,
                 agent_name: str = "rule_engine", method: Optional[str] = None,
                 fallback_from: Optional[List[str]] = None) -> List[Finding]:
        produced = ProducedBy(ProducerKind.RULE, method or self.method_name, "rule_engine",
                              self.rules.version, "", list(fallback_from or []))
        labels = [lb for lb in self.rules.priority
                  if categories is None or LABEL_CATEGORY[lb] in categories]
        findings: List[Finding] = []
        for lb in labels:
            ev = self.rules.evaluate(snapshot, lb)
            if not ev.supported:
                continue
            values = ", ".join(f"{snapshot.by_id(i).metric}={snapshot.by_id(i).value}" for i in ev.supporting_ids)
            sev = Severity.CRITICAL if ev.critical else _SEVERITY[lb]
            ftype = FindingType.SUSPECTED_FAULT if lb in self.rules.physical else FindingType.OBSERVED_ABNORMALITY
            findings.append(Finding(
                finding_id=f"{scenario_id}:{agent_name}:{lb.value}",
                scenario_id=scenario_id, agent_name=agent_name,
                diagnostic_category=LABEL_CATEGORY[lb], fault_label=lb, finding_type=ftype,
                severity=sev, confidence=1.0,
                claims=[Claim("C1", f"Rule threshold met for {lb.value}", lb, list(ev.supporting_ids),
                              f"Threshold rule ({self.rules.version}) met: {values}", 1.0)],
                produced_by=produced,
                limitations=["Single-snapshot threshold rule; does not establish physical failure."]
                if lb in self.rules.physical else ["Single-snapshot threshold rule."],
                requires_human_review=ev.critical,
            ).validate())
        if not findings and categories is None:
            normal, missing = self.rules.is_normal(snapshot)
            lb = FaultLabel.NORMAL if normal else FaultLabel.INSUFFICIENT_EVIDENCE
            findings.append(Finding(
                finding_id=f"{scenario_id}:{agent_name}:{lb.value}", scenario_id=scenario_id,
                agent_name=agent_name, diagnostic_category=DiagnosticCategory.NONE, fault_label=lb,
                finding_type=FindingType.NORMAL if normal else FindingType.INSUFFICIENT_INFORMATION,
                severity=Severity.NONE, confidence=1.0, claims=[], produced_by=produced,
                limitations=[f"Unavailable core metrics: {', '.join(missing)}"] if missing else [],
            ).validate())
        return findings

    def primary_label(self, findings: List[Finding]) -> FaultLabel:
        return primary_label(findings, self.rules.priority)


def primary_label(findings: List[Finding], priority: Sequence[FaultLabel]) -> FaultLabel:
    labels = {f.fault_label for f in findings}
    for lb in priority:
        if lb in labels:
            return lb
    if FaultLabel.NORMAL in labels:
        return FaultLabel.NORMAL
    return FaultLabel.INSUFFICIENT_EVIDENCE
