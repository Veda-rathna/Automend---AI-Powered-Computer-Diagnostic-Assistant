import json

import pytest

from automend_research.schemas import DataSource, TelemetrySnapshot
from automend_research.telemetry_adapter import METRICS, snapshot_from_legacy

LEGACY = {
    "timestamp": "2026-12-10T10:00:00",
    "issue_types_detected": ["performance"],
    "user_description": "my laptop is slow, my password is hunter2",
    "system_info": {"platform": "Windows", "processor": "Intel64", "machine": "AMD64"},
    "cpu": {"total_usage": 95.0, "current_frequency": 2400.0},
    "memory": {"percentage": 91.0, "swap_percentage": 40.0},
    "disk": [{"percentage": 55.0}, {"percentage": 70.5}],
    "network": {"errors_in": 0, "errors_out": 0, "dropin": 3, "dropout": 0},
    "processes": [
        {"name": "chrome.exe", "cpu_percent": 0.0, "memory_percent": 22.5},
        {"name": "System", "cpu_percent": 0.0, "memory_percent": 1.0},
    ],
    "issue_specific": {},
    "advanced_sensors": None,
}


def by_metric(snap):
    return {e.metric: e for e in snap.evidence}


def test_every_metric_is_recorded_with_stable_ids():
    snap = snapshot_from_legacy(LEGACY, "S1")
    assert [e.metric for e in snap.evidence] == [m.name for m in METRICS]
    assert [e.evidence_id for e in snap.evidence] == [f"EV{i:03d}" for i in range(1, len(METRICS) + 1)]
    assert snapshot_from_legacy(LEGACY, "S2").to_dict()["evidence"] == snap.to_dict()["evidence"]


def test_values_are_mapped():
    m = by_metric(snapshot_from_legacy(LEGACY, "S1"))
    assert m["cpu.utilization_percent"].value == 95.0
    assert m["memory.utilization_percent"].value == 91.0
    assert m["storage.max_partition_usage_percent"].value == 70.5
    assert m["network.drop_in"].value == 3
    assert m["process.top_memory_name"].value == "chrome.exe"


def test_missing_sensors_are_explicit_not_dropped():
    m = by_metric(snapshot_from_legacy(LEGACY, "S1"))
    for name in ("cpu.temperature_c", "storage.smart_warning", "disk_io.busy_percent",
                 "network.latency_ms", "gpu.temperature_c"):
        assert m[name].available is False and m[name].value is None and m[name].note
    # per-process CPU from the legacy collector is known to be unusable
    assert m["process.top_cpu_percent"].available is False


def test_invalid_values_become_unavailable():
    bad = json.loads(json.dumps(LEGACY))
    bad["cpu"]["total_usage"] = 250
    bad["memory"]["percentage"] = "lots"
    m = by_metric(snapshot_from_legacy(bad, "S1"))
    assert not m["cpu.utilization_percent"].available
    assert not m["memory.utilization_percent"].available


def test_temperature_from_real_sensors_and_storage_status():
    raw = json.loads(json.dumps(LEGACY))
    raw["advanced_sensors"] = {"thermal_sensors": {
        "Intel Core i5_CPU Package": {"value": 88.0}, "NVMe_Temperature": {"value": 45.0}}}
    raw["issue_specific"] = {"storage_detailed": {"drives": [{"status": "OK"}, {"status": "Pred Fail"}]}}
    m = by_metric(snapshot_from_legacy(raw, "S1"))
    assert m["cpu.temperature_c"].value == 88.0
    assert m["storage.device_status"].value == "Pred Fail"


def test_private_text_is_not_copied():
    dumped = json.dumps(snapshot_from_legacy(LEGACY, "S1").to_dict())
    assert "hunter2" not in dumped and "slow" not in dumped


def test_round_trip_and_provenance():
    snap = snapshot_from_legacy(LEGACY, "S1", DataSource.CONTROLLED, {"stress_tool": "cpu_burn"})
    again = TelemetrySnapshot.from_dict(snap.to_dict())
    assert again.to_dict() == snap.to_dict()
    assert snap.provenance["stress_tool"] == "cpu_burn"
    assert snap.data_source is DataSource.CONTROLLED


@pytest.mark.integration
def test_real_collector_on_this_machine_validates():
    """Runs the unmodified production collector locally (psutil only, no network)."""
    from pc_diagnostic.hardware_monitor import HardwareMonitor
    raw = HardwareMonitor().get_system_health("general")
    snap = snapshot_from_legacy(raw, "LOCAL")
    assert snap.is_available("cpu.utilization_percent")
    assert snap.is_available("memory.utilization_percent")
