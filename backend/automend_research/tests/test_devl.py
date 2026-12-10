from automend_research.devl import DeterministicVerifier
from automend_research.schemas import Finding, VerificationAction, VerificationStatus as VS
from .conftest import finding_json, make_snapshot

V = DeterministicVerifier()
PROD = {"kind": "mock", "method": "D_automend", "provider": "mock"}


def F(label, category, ev, **kw):
    d = finding_json(label, category, ev, **kw)
    d.update(finding_id="F", scenario_id="AM001", agent_name="hardware_agent", produced_by=PROD)
    return Finding.from_dict(d)


def test_prompt_example_storage_failure_is_unsupported():
    """Section 5 example: CPU 95 %, RAM 91 %, disk health normal, claim 'storage failing'."""
    s = make_snapshot(cpu__utilization_percent=95, memory__utilization_percent=91, storage__device_status="OK")
    r = V.verify(F("storage_health_warning", "storage", ["EV001"]), s)
    cv = r.claim_verifications[0]
    assert r.overall_status is VS.UNSUPPORTED and r.action is VerificationAction.REJECT
    assert "EV001" in cv.irrelevant_evidence_ids and "R7" in cv.rule_ids
    assert any("cpu_saturation" in x and "memory_pressure" in x for x in r.revised_recommendations)
    assert any("Do not replace hardware" in x for x in r.revised_recommendations)
    assert r.original_finding["fault_label"] == "storage_health_warning"  # preserved


def test_contradicted_when_smart_reports_healthy():
    s = make_snapshot(storage__smart_warning=False, storage__device_status="OK")
    assert V.verify(F("storage_health_warning", "storage", ["EV008"]), s).overall_status is VS.CONTRADICTED


def test_verified_cpu_saturation():
    s = make_snapshot(cpu__utilization_percent=97, memory__utilization_percent=50)
    r = V.verify(F("cpu_saturation", "cpu", ["EV001"], finding_type="observed_abnormality", severity="medium"), s)
    assert r.overall_status is VS.VERIFIED and r.action is VerificationAction.ACCEPT


def test_unknown_citation_gives_partial():
    s = make_snapshot(cpu__utilization_percent=97)
    r = V.verify(F("cpu_saturation", "cpu", ["EV001", "EV999"], finding_type="observed_abnormality",
                   severity="medium"), s)
    assert r.overall_status is VS.PARTIALLY_VERIFIED
    assert r.claim_verifications[0].unknown_evidence_ids == ["EV999"]


def test_missing_sensor_gives_insufficient_evidence():
    r = V.verify(F("thermal_anomaly", "thermal", ["EV003"]), make_snapshot(cpu__utilization_percent=50))
    assert r.overall_status is VS.INSUFFICIENT_EVIDENCE and r.revised_severity.value == "low"
    assert "cpu.temperature_c" in r.claim_verifications[0].missing_metrics


def test_safety_escalation_for_verified_storage_warning():
    s = make_snapshot(storage__smart_warning=True)
    r = V.verify(F("storage_health_warning", "storage", ["EV008"]), s)
    assert r.overall_status is VS.HUMAN_REVIEW_REQUIRED and r.action is VerificationAction.ESCALATE


def test_normal_claim_contradicted_by_fault_evidence():
    s = make_snapshot(cpu__utilization_percent=96, memory__utilization_percent=40)
    r = V.verify(F("normal", "none", [], finding_type="normal", severity="none"), s)
    assert r.overall_status is VS.CONTRADICTED


def test_confirmed_physical_fault_is_downgraded():
    s = make_snapshot(gpu__temperature_c=92)
    r = V.verify(F("thermal_anomaly", "thermal", ["EV011"], finding_type="confirmed_fault"), s)
    assert r.overall_status is VS.PARTIALLY_VERIFIED and any("R10" in n for n in r.notes)


def test_finding_label_without_matching_claim_is_checked():
    s = make_snapshot(cpu__utilization_percent=30, memory__utilization_percent=30)
    d = finding_json("cpu_saturation", "cpu", ["EV001"], finding_type="observed_abnormality", severity="medium")
    d["claims"][0]["fault_label"] = "memory_pressure"
    d.update(finding_id="F", scenario_id="S", agent_name="a", produced_by=PROD)
    r = V.verify(Finding.from_dict(d), s)
    assert r.overall_status is VS.CONTRADICTED and r.notes
