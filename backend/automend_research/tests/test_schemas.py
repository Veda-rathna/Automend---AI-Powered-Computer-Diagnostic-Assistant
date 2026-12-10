import copy

import pytest

from automend_research.schemas import (
    SCHEMA_VERSION, DataSource, Evidence, Finding, FaultLabel, SchemaError,
    TelemetrySnapshot,
)

VALID = {
    "schema_version": SCHEMA_VERSION,
    "finding_id": "F1",
    "scenario_id": "AM001",
    "agent_name": "hardware_agent",
    "diagnostic_category": "storage",
    "fault_label": "storage_health_warning",
    "finding_type": "suspected_fault",
    "severity": "high",
    "confidence": 0.72,
    "claims": [{
        "claim_id": "C1",
        "statement": "Storage device may be failing",
        "fault_label": "storage_health_warning",
        "evidence_ids": ["EV007"],
        "supporting_reason": "Observed storage health warning",
        "confidence": 0.72,
    }],
    "produced_by": {"kind": "mock", "method": "C_multi_agent", "provider": "mock"},
}


def test_valid_finding_round_trip():
    f = Finding.from_dict(VALID)
    assert f.fault_label is FaultLabel.STORAGE_HEALTH_WARNING
    again = Finding.from_dict(f.to_dict())
    assert again.to_dict() == f.to_dict()


@pytest.mark.parametrize("mutate,path", [
    (lambda d: d.update(fault_label="disk_on_fire"), "finding.fault_label"),
    (lambda d: d.update(confidence=1.5), "finding.confidence"),
    (lambda d: d.update(confidence="high"), "finding.confidence"),
    (lambda d: d.update(requires_human_review="yes"), "finding.requires_human_review"),
    (lambda d: d.pop("produced_by"), "finding.produced_by"),
    (lambda d: d["claims"][0].pop("statement"), "finding.claims[0].statement"),
    (lambda d: d["claims"][0].update(evidence_ids="EV001"), "finding.claims[0].evidence_ids"),
    (lambda d: d.update(schema_version="0.9"), "finding.schema_version"),
    (lambda d: d.update(claims=[]), "finding.claims"),
])
def test_invalid_findings_are_rejected_with_path(mutate, path):
    d = copy.deepcopy(VALID)
    mutate(d)
    with pytest.raises(SchemaError) as exc:
        Finding.from_dict(d)
    assert exc.value.path == path


def test_duplicate_claim_ids_rejected():
    d = copy.deepcopy(VALID)
    d["claims"].append(copy.deepcopy(d["claims"][0]))
    with pytest.raises(SchemaError):
        Finding.from_dict(d)


def test_normal_finding_may_have_no_claims():
    d = copy.deepcopy(VALID)
    d.update(fault_label="normal", finding_type="normal", diagnostic_category="none",
             severity="none", claims=[])
    assert Finding.from_dict(d).claims == []


def _snap(evidence):
    return {"snapshot_id": "S1", "collected_at": "2026-12-10T00:00:00",
            "data_source": "synthetic_rule", "evidence": evidence}


def test_evidence_availability_consistency():
    with pytest.raises(SchemaError):
        Evidence("EV001", "cpu.utilization_percent", 50, available=False).validate()
    with pytest.raises(SchemaError):
        Evidence("EV001", "cpu.utilization_percent", None, available=True).validate()
    with pytest.raises(SchemaError):
        Evidence("E1", "cpu.utilization_percent", 50).validate()
    with pytest.raises(SchemaError):
        Evidence("EV001", "cpu.utilization_percent", float("nan")).validate()


def test_snapshot_rejects_duplicate_ids_and_bad_source():
    ev = {"evidence_id": "EV001", "metric": "cpu.utilization_percent", "value": 10}
    with pytest.raises(SchemaError):
        TelemetrySnapshot.from_dict(_snap([ev, dict(ev)]))
    bad = _snap([ev])
    bad["data_source"] = "real"
    with pytest.raises(SchemaError):
        TelemetrySnapshot.from_dict(bad)


def test_snapshot_lookups():
    s = TelemetrySnapshot.from_dict(_snap([
        {"evidence_id": "EV001", "metric": "cpu.utilization_percent", "value": 95, "unit": "%"},
        {"evidence_id": "EV002", "metric": "cpu.temperature_c", "value": None, "available": False},
    ]))
    assert s.data_source is DataSource.SYNTHETIC
    assert s.value("cpu.utilization_percent") == 95
    assert s.value("cpu.temperature_c") is None
    assert not s.is_available("cpu.temperature_c")
    assert s.by_id("EV002").metric == "cpu.temperature_c"
    assert s.by_id("EV999") is None
