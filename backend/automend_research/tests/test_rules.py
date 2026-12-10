from automend_research.orchestrator import run_method_a
from automend_research.rules import RuleEngine, RuleSet, load_config
from automend_research.schemas import FaultLabel, FindingType, ProducerKind
from .conftest import make_snapshot


def test_config_loads_and_is_marked_provisional():
    cfg = load_config()
    assert cfg["version"] == "thresholds-1.0" and "PROVISIONAL" in cfg["status"]


def test_cpu_and_memory_rules_fire_with_evidence():
    s = make_snapshot(cpu__utilization_percent=95, memory__utilization_percent=91)
    fs = RuleEngine().diagnose(s, "AM1")
    assert {f.fault_label for f in fs} == {FaultLabel.CPU_SATURATION, FaultLabel.MEMORY_PRESSURE}
    assert all(f.produced_by.kind is ProducerKind.RULE for f in fs)
    cpu = next(f for f in fs if f.fault_label is FaultLabel.CPU_SATURATION)
    assert cpu.claims[0].evidence_ids == ["EV001"]


def test_primary_label_uses_documented_priority():
    s = make_snapshot(cpu__utilization_percent=95, memory__utilization_percent=91)
    assert run_method_a(RuleEngine(), s, "AM1").final_label == "memory_pressure"


def test_normal_vs_insufficient():
    assert run_method_a(RuleEngine(), make_snapshot(cpu__utilization_percent=20, memory__utilization_percent=40),
                        "N").final_label == "normal"
    assert run_method_a(RuleEngine(), make_snapshot(cpu__utilization_percent=20), "N").final_label == \
        "insufficient_evidence"


def test_unavailable_metric_never_counts_as_normal_or_fault():
    ev = RuleSet().evaluate(make_snapshot(), FaultLabel.THERMAL_ANOMALY)
    assert ev.supported is None and not ev.normal and "cpu.temperature_c" in ev.missing_metrics


def test_storage_status_rule_and_physical_finding_type():
    s = make_snapshot(storage__device_status="Pred Fail", cpu__utilization_percent=10, memory__utilization_percent=10)
    fs = RuleEngine().diagnose(s, "AM2")
    assert fs[0].fault_label is FaultLabel.STORAGE_HEALTH_WARNING
    assert fs[0].finding_type is FindingType.SUSPECTED_FAULT  # rules never claim 'confirmed'
    assert RuleSet().evaluate(make_snapshot(storage__device_status="OK"),
                              FaultLabel.STORAGE_HEALTH_WARNING).supported is False


def test_critical_temperature_requires_human_review():
    fs = RuleEngine().diagnose(make_snapshot(cpu__temperature_c=101), "T")
    assert fs[0].severity.value == "critical" and fs[0].requires_human_review
