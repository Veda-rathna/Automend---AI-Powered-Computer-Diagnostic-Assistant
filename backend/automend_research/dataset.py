"""
AutoMend-PC Diagnostic Benchmark: record format, loading, validation and splits.

This is a PROPOSED benchmark constructed for this project, not an existing public
dataset. Records are JSON Lines; one scenario per line.

Record (dataset schema 1.0):
{
  "scenario_id": "SYN-CPU-G1-V1",
  "dataset_version": "0.1.0",
  "data_source": "synthetic_rule" | "controlled_stress" | "real_collected",
  "acquisition_group": "SYN-cpu_saturation-G1",   # split unit; variants of one base share it
  "variant": "clean",
  "os": "...", "hardware": {...},
  "user_report": "...",
  "snapshot": {TelemetrySnapshot v1.0},
  "ground_truth": {
     "label": "<FaultLabel, not insufficient_evidence>",
     "severity": "<Severity>",
     "supported_labels": ["..."],           # labels the telemetry supports (for claim metrics)
     "evidence_ids": ["EV001"],             # evidence that establishes the label
     "explanation": "...", "expected_recommendation": "...",
     "validation_status": "generator_defined" | "stress_design" | "expert_validated" | "pending_review",
     "annotator": "..."
  },
  "provenance": {...}
}
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .schemas import DataSource, FaultLabel, SchemaError, Severity, TelemetrySnapshot

DATASET_SCHEMA_VERSION = "1.0"
GT_STATUSES = {"generator_defined", "stress_design", "expert_validated", "pending_review"}
SOURCE_GT_STATUS = {
    DataSource.SYNTHETIC.value: {"generator_defined", "expert_validated"},
    DataSource.CONTROLLED.value: {"stress_design", "expert_validated", "pending_review"},
    DataSource.REAL.value: {"expert_validated", "pending_review"},
}
GT_LABELS = [lb for lb in FaultLabel if lb is not FaultLabel.INSUFFICIENT_EVIDENCE]


@dataclass
class Scenario:
    raw: Dict[str, Any]
    snapshot: TelemetrySnapshot

    @property
    def id(self) -> str:
        return self.raw["scenario_id"]

    @property
    def label(self) -> str:
        return self.raw["ground_truth"]["label"]

    @property
    def group(self) -> str:
        return self.raw["acquisition_group"]

    @property
    def source(self) -> str:
        return self.raw["data_source"]

    @property
    def user_report(self) -> str:
        return self.raw.get("user_report", "") or ""


def validate_record(rec: Dict[str, Any], path: str = "record") -> Scenario:
    for k in ("scenario_id", "dataset_version", "data_source", "acquisition_group", "snapshot", "ground_truth",
              "provenance"):
        if k not in rec:
            raise SchemaError(f"{path}.{k}", "missing required field")
    if rec["data_source"] not in SOURCE_GT_STATUS:
        raise SchemaError(f"{path}.data_source", f"invalid value {rec['data_source']!r}")
    snap = TelemetrySnapshot.from_dict(rec["snapshot"], f"{path}.snapshot")
    if snap.data_source.value != rec["data_source"]:
        raise SchemaError(f"{path}.snapshot.data_source", "must equal record data_source")
    gt = rec["ground_truth"]
    try:
        label = FaultLabel(gt.get("label"))
    except ValueError:
        raise SchemaError(f"{path}.ground_truth.label", f"invalid label {gt.get('label')!r}") from None
    if label is FaultLabel.INSUFFICIENT_EVIDENCE:
        raise SchemaError(f"{path}.ground_truth.label", "insufficient_evidence is not a ground-truth class")
    try:
        Severity(gt.get("severity"))
    except ValueError:
        raise SchemaError(f"{path}.ground_truth.severity", f"invalid severity {gt.get('severity')!r}") from None
    status = gt.get("validation_status")
    if status not in SOURCE_GT_STATUS[rec["data_source"]]:
        raise SchemaError(f"{path}.ground_truth.validation_status",
                          f"{status!r} not allowed for {rec['data_source']}")
    for lb in gt.get("supported_labels", []):
        FaultLabel(lb)
    if label is not FaultLabel.NORMAL and label.value not in gt.get("supported_labels", []):
        raise SchemaError(f"{path}.ground_truth.supported_labels", "must include the ground-truth label")
    for eid in gt.get("evidence_ids", []):
        e = snap.by_id(eid)
        if e is None or not e.available:
            raise SchemaError(f"{path}.ground_truth.evidence_ids", f"{eid} missing or unavailable in snapshot")
    if rec["data_source"] == DataSource.SYNTHETIC.value and not rec["provenance"].get("generator"):
        raise SchemaError(f"{path}.provenance.generator", "synthetic records must name their generator")
    return Scenario(rec, snap)


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    out = []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError as e:
                    raise SchemaError(f"{path}:{n}", f"invalid JSON: {e}") from None
    return out


def write_jsonl(path: Path, records: Iterable[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def telemetry_fingerprint(rec: Dict[str, Any]) -> str:
    """Hash of the observable inputs (telemetry values + user report), used for duplicates/leakage."""
    ev = sorted((e["metric"], json.dumps(e.get("value"))) for e in rec["snapshot"]["evidence"])
    return hashlib.sha256(json.dumps([ev, rec.get("user_report", "")]).encode()).hexdigest()


@dataclass
class ValidationReport:
    n_records: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    class_counts: Dict[str, int] = field(default_factory=dict)
    source_counts: Dict[str, int] = field(default_factory=dict)
    gt_status_counts: Dict[str, int] = field(default_factory=dict)
    missing_metric_counts: Dict[str, int] = field(default_factory=dict)
    duplicate_ids: List[str] = field(default_factory=list)
    duplicate_telemetry: List[List[str]] = field(default_factory=list)
    split_leakage: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_markdown(self, title: str) -> str:
        L = [f"# {title}", "", f"- Records: {self.n_records}", f"- Errors: {len(self.errors)}",
             f"- Warnings: {len(self.warnings)}", "", "## Class distribution", "", "| Label | Count |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in sorted(self.class_counts.items())]
        L += ["", "## Data sources", "", "| Source | Count |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in sorted(self.source_counts.items())]
        L += ["", "## Ground-truth validation status", "", "| Status | Count |", "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in sorted(self.gt_status_counts.items())]
        L += ["", "## Unavailable metrics (records in which each metric is unavailable)", "", "| Metric | Records |",
              "|---|---|"]
        L += [f"| {k} | {v} |" for k, v in sorted(self.missing_metric_counts.items())]
        L += ["", "## Checks", "", f"- Duplicate scenario IDs: {self.duplicate_ids or 'none'}",
              f"- Identical telemetry+report pairs: {self.duplicate_telemetry or 'none'}",
              f"- Split leakage (group or identical telemetry across splits): {self.split_leakage or 'none'}"]
        if self.errors:
            L += ["", "## Errors", ""] + [f"- {e}" for e in self.errors]
        if self.warnings:
            L += ["", "## Warnings", ""] + [f"- {w}" for w in self.warnings]
        return "\n".join(L) + "\n"


def validate_dataset(records: List[Dict[str, Any]], splits: Optional[Dict[str, str]] = None,
                     min_per_class: int = 5) -> Tuple[ValidationReport, List[Scenario]]:
    rep = ValidationReport(n_records=len(records))
    scenarios: List[Scenario] = []
    ids = Counter(r.get("scenario_id") for r in records)
    rep.duplicate_ids = sorted(i for i, c in ids.items() if c > 1)
    if rep.duplicate_ids:
        rep.errors.append(f"duplicate scenario ids: {rep.duplicate_ids}")
    fp: Dict[str, List[str]] = defaultdict(list)
    versions = set()
    for i, r in enumerate(records):
        try:
            s = validate_record(r, f"record[{i}]({r.get('scenario_id')})")
        except (SchemaError, ValueError) as e:
            rep.errors.append(str(e))
            continue
        scenarios.append(s)
        versions.add(r["dataset_version"])
        fp[telemetry_fingerprint(r)].append(s.id)
        for e in s.snapshot.evidence:
            if not e.available:
                rep.missing_metric_counts[e.metric] = rep.missing_metric_counts.get(e.metric, 0) + 1
    rep.duplicate_telemetry = [v for v in fp.values() if len(v) > 1]
    if rep.duplicate_telemetry:
        rep.errors.append(f"identical telemetry+report in {len(rep.duplicate_telemetry)} groups")
    if len(versions) > 1:
        rep.errors.append(f"mixed dataset versions: {sorted(versions)}")
    rep.class_counts = dict(Counter(s.label for s in scenarios))
    rep.source_counts = dict(Counter(s.source for s in scenarios))
    rep.gt_status_counts = dict(Counter(s.raw["ground_truth"]["validation_status"] for s in scenarios))
    for lb in GT_LABELS:
        n = rep.class_counts.get(lb.value, 0)
        if n < min_per_class:
            rep.warnings.append(f"class {lb.value} has {n} records (< {min_per_class})")
    # label consistency: same group must not mix sources
    by_group: Dict[str, set] = defaultdict(set)
    for s in scenarios:
        by_group[s.group].add(s.source)
    for g, srcs in by_group.items():
        if len(srcs) > 1:
            rep.errors.append(f"group {g} mixes data sources {sorted(srcs)}")
    if splits:
        group_split: Dict[str, set] = defaultdict(set)
        for s in scenarios:
            if s.id not in splits:
                rep.errors.append(f"{s.id} has no split assignment")
                continue
            group_split[s.group].add(splits[s.id])
        rep.split_leakage += [f"group {g} in {sorted(v)}" for g, v in group_split.items() if len(v) > 1]
        for ids_ in rep.duplicate_telemetry:
            if len({splits.get(i) for i in ids_}) > 1:
                rep.split_leakage.append(f"identical telemetry across splits: {ids_}")
        if rep.split_leakage:
            rep.errors.append("split leakage detected")
    return rep, scenarios


def grouped_split(scenarios: List[Scenario], seed: int, fractions=(("train", 1), ("dev", 1), ("test", 1))
                  ) -> Dict[str, str]:
    """Assign whole acquisition groups to splits, stratified by ground-truth label.

    Within each label, groups are shuffled with ``seed`` and dealt round-robin in
    proportion to ``fractions`` (integer weights). Groups never straddle splits.
    """
    rng = random.Random(seed)
    groups_by_label: Dict[str, List[str]] = defaultdict(list)
    group_label: Dict[str, str] = {}
    for s in scenarios:
        if s.group not in group_label:
            group_label[s.group] = s.label
            groups_by_label[s.label].append(s.group)
    pattern = [name for name, w in fractions for _ in range(w)]
    group_split: Dict[str, str] = {}
    for label in sorted(groups_by_label):
        gs = sorted(groups_by_label[label])
        rng.shuffle(gs)
        for i, g in enumerate(gs):
            group_split[g] = pattern[i % len(pattern)]
    return {s.id: group_split[s.group] for s in scenarios}
