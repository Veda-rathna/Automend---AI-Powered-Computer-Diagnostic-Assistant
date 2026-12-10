import json

import pytest

from automend_research.schemas import DataSource, TelemetrySnapshot
from automend_research.telemetry_adapter import build_evidence


def make_snapshot(sid="S1", **values):
    """values: metric_name_with_underscores_for_dots=value, e.g. cpu__utilization_percent=95."""
    vals = {k.replace("__", "."): (v, "test", "") for k, v in values.items()}
    return TelemetrySnapshot(sid, "2026-12-10T00:00:00", DataSource.SYNTHETIC, build_evidence(vals)).validate()


@pytest.fixture
def snap():
    return make_snapshot


def finding_json(label, category, ev_ids, finding_type="suspected_fault", severity="high", **extra):
    f = {"diagnostic_category": category, "fault_label": label, "finding_type": finding_type,
         "severity": severity, "confidence": 0.8,
         "claims": [] if label == "normal" else [
             {"claim_id": "C1", "statement": f"{label} claim", "fault_label": label,
              "evidence_ids": ev_ids, "supporting_reason": "test", "confidence": 0.8}],
         "limitations": [], "recommended_actions": extra.pop("actions", []), "requires_human_review": False}
    f.update(extra)
    return f


def llm_output(*findings):
    return json.dumps({"findings": list(findings)})
