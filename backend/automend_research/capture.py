"""
Capture real and controlled-stress telemetry for the benchmark (Phase 5 tool).

Safety bounds (all stress tests are reversible and self-terminating):
* cpu:      busy-loop worker processes, max 120 s, terminated in ``finally``.
* memory:   allocates in 64 MB chunks toward a target utilisation, never leaving less
            than 1 GB available and never more than 75 % of total RAM; freed afterwards.
* disk_io:  writes/reads a temporary file (max 1 GB) in the OS temp directory with
            fsync, deleted afterwards.
* idle:     no stress (baseline capture).
No repair command is executed. Nothing outside the temp directory is written except
the dataset JSONL file.

Ground truth:
* controlled_stress: label = intended condition, validation_status = "stress_design"
  only if the intended condition was actually reached in the captured snapshot,
  otherwise "pending_review" (and the shortfall is recorded).
* real_collected: label must be given by a person and is "pending_review" until an
  independent expert validates it.
"""

from __future__ import annotations

import json
import multiprocessing as mp
import os
import platform
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import psutil

from .collectors import collect_extra
from .schemas import DataSource, FaultLabel, Severity
from .synth import DEFINITIONS, FAULTS, supported_labels
from .telemetry_adapter import snapshot_from_legacy

CAPTURE_VERSION = "capture-1.0"
MAX_DURATION_S = 120
MIN_AVAILABLE_BYTES = 1 << 30
MAX_RAM_FRACTION = 0.75
MAX_DISK_BYTES = 1 << 30
CHUNK = 64 << 20

STRESS_LABEL = {"idle": FaultLabel.NORMAL, "cpu": FaultLabel.CPU_SATURATION,
                "memory": FaultLabel.MEMORY_PRESSURE, "disk_io": FaultLabel.DISK_IO_BOTTLENECK}


def _burn(stop_at: float) -> None:
    x = 0
    while time.time() < stop_at:
        x = (x * 1103515245 + 12345) & 0xFFFFFFFF


class Stress:
    """Context manager that starts a bounded stress and always cleans up."""

    def __init__(self, kind: str, duration_s: float, mem_target_percent: float = 92.0, disk_bytes: int = 512 << 20):
        if kind not in STRESS_LABEL:
            raise ValueError(f"unknown stress kind {kind}")
        self.kind, self.duration_s = kind, min(duration_s, MAX_DURATION_S)
        self.mem_target, self.disk_bytes = mem_target_percent, min(disk_bytes, MAX_DISK_BYTES)
        self._procs: List[mp.Process] = []
        self._blocks: List[bytearray] = []
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._tmp: Optional[str] = None
        self.details: Dict[str, Any] = {"kind": kind, "duration_s": self.duration_s}

    def __enter__(self):
        stop_at = time.time() + self.duration_s
        if self.kind == "cpu":
            n = psutil.cpu_count() or 1
            self._procs = [mp.Process(target=_burn, args=(stop_at,), daemon=True) for _ in range(n)]
            for p in self._procs:
                p.start()
            self.details["workers"] = n
        elif self.kind == "memory":
            vm = psutil.virtual_memory()
            cap = int(vm.total * MAX_RAM_FRACTION)
            allocated = 0
            while psutil.virtual_memory().percent < self.mem_target and allocated + CHUNK <= cap \
                    and psutil.virtual_memory().available - CHUNK > MIN_AVAILABLE_BYTES:
                b = bytearray(CHUNK)
                b[::4096] = b"\x01" * len(b[::4096])  # touch pages so they are resident
                self._blocks.append(b)
                allocated += CHUNK
            self.details.update(allocated_mb=allocated >> 20, reached_percent=psutil.virtual_memory().percent)
        elif self.kind == "disk_io":
            fd, self._tmp = tempfile.mkstemp(prefix="automend_io_")
            os.close(fd)
            self._thread = threading.Thread(target=self._disk_loop, args=(stop_at,), daemon=True)
            self._thread.start()
            self.details["file_bytes"] = self.disk_bytes
        return self

    def _disk_loop(self, stop_at: float) -> None:
        buf = os.urandom(4 << 20)
        while not self._stop.is_set() and time.time() < stop_at:
            with open(self._tmp, "wb") as fh:
                written = 0
                while written < self.disk_bytes and not self._stop.is_set():
                    fh.write(buf)
                    written += len(buf)
                fh.flush()
                os.fsync(fh.fileno())
            with open(self._tmp, "rb") as fh:
                while fh.read(4 << 20) and not self._stop.is_set():
                    pass

    def __exit__(self, *exc):
        self._stop.set()
        for p in self._procs:
            p.terminate()
            p.join(timeout=5)
        self._blocks.clear()
        if self._thread:
            self._thread.join(timeout=30)
        if self._tmp and os.path.exists(self._tmp):
            os.remove(self._tmp)
        return False


def capture_snapshot(snapshot_id: str, source: DataSource, provenance: Dict[str, Any],
                     network_host: Optional[str] = None, interval_s: float = 1.0,
                     _legacy: Optional[Callable[[], Dict[str, Any]]] = None):
    if _legacy is None:
        from pc_diagnostic.hardware_monitor import HardwareMonitor
        monitor = HardwareMonitor()
        _legacy = lambda: monitor.get_system_health("performance storage display")  # noqa: E731
    raw = _legacy()
    extra = collect_extra(interval_s=interval_s, network_host=network_host)
    return snapshot_from_legacy(raw, snapshot_id, source, provenance, extra)


def build_record(snapshot, scenario_id: str, session: str, source: DataSource, label: FaultLabel,
                 status: str, user_report: str, provenance: Dict[str, Any], dataset_version: str,
                 notes: List[str]) -> Dict[str, Any]:
    values = {e.metric: e.value for e in snapshot.evidence if e.available}
    sup = supported_labels(values)
    key_ids = [e.evidence_id for e in snapshot.evidence if e.available and label in DEFINITIONS
               and DEFINITIONS[label]({e.metric: e.value})]
    return {
        "scenario_id": scenario_id, "dataset_version": dataset_version, "dataset_schema_version": "1.0",
        "data_source": source.value, "acquisition_group": session, "variant": provenance.get("stress", "none"),
        "os": snapshot.os, "hardware": snapshot.hardware, "user_report": user_report,
        "snapshot": snapshot.to_dict(),
        "ground_truth": {"label": label.value, "severity": (FAULTS[label][2] if label in FAULTS else Severity.NONE).value,
                         "supported_labels": sorted(set(sup) | ({label.value} if label is not FaultLabel.NORMAL else set())),
                         "evidence_ids": key_ids, "explanation": "; ".join(notes),
                         "expected_recommendation": "", "validation_status": status,
                         "annotator": provenance.get("annotator", "")},
        "provenance": provenance,
    }


def run_capture(out_path: Path, session: str, source: DataSource, stress: str = "idle",
                label: Optional[str] = None, duration_s: float = 30, settle_s: float = 5,
                user_report: str = "", annotator: str = "", network_host: Optional[str] = None,
                dataset_version: str = "0.1.0") -> Dict[str, Any]:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    sid = f"{'CTL' if source is DataSource.CONTROLLED else 'REAL'}-{session}-{stress}-{ts}"
    prov = {"capture_version": CAPTURE_VERSION, "session": session, "stress": stress,
            "platform": platform.platform(), "python": platform.python_version(),
            "annotator": annotator, "captured_at": ts}
    notes: List[str] = []
    if source is DataSource.CONTROLLED:
        if label and label != STRESS_LABEL[stress].value:
            raise ValueError("controlled captures take their label from the stress type")
        lb = STRESS_LABEL[stress]
        with Stress(stress, duration_s) as st:
            time.sleep(min(settle_s, st.duration_s / 2))
            snap = capture_snapshot(sid, source, prov, network_host)
            prov["stress_details"] = st.details
        values = {e.metric: e.value for e in snap.evidence if e.available}
        reached = lb is FaultLabel.NORMAL or (lb in DEFINITIONS and DEFINITIONS[lb](values))
        status = "stress_design" if reached and lb is not FaultLabel.NORMAL else "pending_review"
        notes.append(f"Controlled {stress} stress; intended condition {'reached' if reached else 'NOT reached'}.")
        if lb is FaultLabel.NORMAL:
            notes.append("Idle baseline: 'normal' needs expert confirmation.")
    else:
        if not label:
            raise ValueError("real captures need a human-provided label (it stays pending_review)")
        lb = FaultLabel(label)
        snap = capture_snapshot(sid, source, prov, network_host)
        status = "pending_review"
        notes.append("Real capture; label provided by a person, pending independent expert validation.")
    rec = build_record(snap, sid, f"{source.value}-{session}", source, lb, status, user_report, prov,
                       dataset_version, notes)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "a", encoding="utf-8") as fh:  # append-only
        fh.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    return rec
