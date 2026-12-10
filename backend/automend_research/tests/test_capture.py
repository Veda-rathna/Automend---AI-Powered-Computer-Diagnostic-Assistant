import json
import os

from automend_research import capture
from automend_research.schemas import DataSource
from .test_telemetry_adapter import LEGACY


def test_cpu_stress_is_bounded_and_cleaned_up():
    with capture.Stress("cpu", duration_s=1) as st:
        assert st._procs and all(p.is_alive() for p in st._procs)
    assert all(not p.is_alive() for p in st._procs)
    assert capture.Stress("cpu", duration_s=10_000).duration_s == capture.MAX_DURATION_S


def test_disk_stress_removes_temp_file(monkeypatch):
    with capture.Stress("disk_io", duration_s=1, disk_bytes=8 << 20) as st:
        path = st._tmp
        assert os.path.exists(path)
    assert not os.path.exists(path)


def test_capture_record_marks_unreached_condition_pending(tmp_path, monkeypatch):
    calm = json.loads(json.dumps(LEGACY))
    calm["cpu"]["total_usage"] = 20.0
    monkeypatch.setattr(capture, "capture_snapshot", lambda sid, src, prov, host=None, **k:
                        capture.snapshot_from_legacy(calm, sid, src, prov, {}))
    monkeypatch.setattr(capture.time, "sleep", lambda s: None)
    out = tmp_path / "c.jsonl"
    rec = capture.run_capture(out, "s1", DataSource.CONTROLLED, "cpu", duration_s=1)
    assert rec["ground_truth"]["label"] == "cpu_saturation"
    assert rec["ground_truth"]["validation_status"] == "pending_review" and "NOT reached" in rec["ground_truth"]["explanation"]
    capture.run_capture(out, "s1", DataSource.CONTROLLED, "idle", duration_s=1)
    assert len(out.read_text().splitlines()) == 2  # append-only


def test_real_capture_requires_label(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        capture.run_capture(tmp_path / "r.jsonl", "s", DataSource.REAL, label=None)
