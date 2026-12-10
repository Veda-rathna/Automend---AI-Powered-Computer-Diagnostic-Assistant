"""
Research-side collectors for metrics the production collector does not provide.

Read-only. Nothing here changes system state. Network probes are OFF unless
explicitly enabled, and only contact the configured host (no payload is sent).

Each collector returns {metric: (value, source, note)} for what it could measure
and leaves everything else absent, so ``build_evidence`` records it as unavailable.
"""

from __future__ import annotations

import platform
import socket
import subprocess
import time
from typing import Any, Callable, Dict, Optional, Tuple

import psutil

Value = Tuple[Any, str, str]


def disk_io_busy(interval_s: float = 1.0, _counters: Callable = psutil.disk_io_counters,
                 _sleep: Callable[[float], None] = time.sleep) -> Dict[str, Value]:
    """Approximate disk active time over ``interval_s``.

    Uses ``busy_time`` where psutil provides it (Linux); otherwise the sum of
    read_time + write_time (Windows), which over-counts overlapping I/O, so the
    value is capped at 100 % and labelled as an approximation.
    """
    a = _counters(perdisk=True)
    _sleep(interval_s)
    b = _counters(perdisk=True)
    if not a or not b:
        return {}
    best, method = 0.0, ""
    for disk, end in b.items():
        start = a.get(disk)
        if start is None:
            continue
        if hasattr(end, "busy_time"):
            ms, method = end.busy_time - start.busy_time, "busy_time"
        else:
            ms, method = (end.read_time + end.write_time) - (start.read_time + start.write_time), "read+write time"
        best = max(best, 100.0 * ms / (interval_s * 1000.0))
    note = f"max over disks, {interval_s}s window, from {method}" + ("; approximation, capped" if method != "busy_time" else "")
    return {"disk_io.busy_percent": (round(min(best, 100.0), 2), "psutil.disk_io_counters", note)}


def top_process_cpu(interval_s: float = 1.0, _sleep: Callable[[float], None] = time.sleep) -> Dict[str, Value]:
    """Per-process CPU with a proper sampling interval (fixes the legacy 0.0 values).

    Value is normalised to total machine capacity (0-100 %), not per core.
    """
    procs = []
    for p in psutil.process_iter(["name"]):
        try:
            p.cpu_percent(None)
            procs.append(p)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    _sleep(interval_s)
    ncpu = psutil.cpu_count() or 1
    best: Optional[Tuple[float, str]] = None
    for p in procs:
        try:
            v = p.cpu_percent(None) / ncpu
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        name = p.info.get("name") or ""
        if name.lower() in ("system idle process", "idle"):
            continue
        if best is None or v > best[0]:
            best = (v, name)
    if best is None:
        return {}
    note = f"{interval_s}s window, normalised to {ncpu} logical CPUs"
    return {"process.top_cpu_percent": (round(best[0], 2), "psutil.Process.cpu_percent", note),
            "process.top_cpu_name": (best[1][:128], "psutil.Process.cpu_percent", note)}


def network_probe(host: str, port: int = 443, attempts: int = 4, timeout_s: float = 2.0,
                  _resolve: Callable = socket.getaddrinfo,
                  _connect: Callable = socket.create_connection) -> Dict[str, Value]:
    """DNS resolution + TCP connect latency/loss to ``host``. Only call when enabled."""
    out: Dict[str, Value] = {}
    try:
        addr = _resolve(host, port, type=socket.SOCK_STREAM)[0][4][0]
        out["network.dns_resolution_ok"] = (True, "socket.getaddrinfo", f"host={host}")
    except OSError as e:
        out["network.dns_resolution_ok"] = (False, "socket.getaddrinfo", f"host={host}; {type(e).__name__}")
        return out
    rtts, lost = [], 0
    for _ in range(attempts):
        t0 = time.perf_counter()
        try:
            _connect((addr, port), timeout=timeout_s).close()
            rtts.append((time.perf_counter() - t0) * 1000)
        except OSError:
            lost += 1
    note = f"TCP connect to {host}:{port}, {attempts} attempts (not ICMP ping)"
    out["network.packet_loss_percent"] = (round(100.0 * lost / attempts, 1), "tcp_connect", note)
    if rtts:
        out["network.latency_ms"] = (round(sorted(rtts)[len(rtts) // 2], 1), "tcp_connect", note + "; median")
    return out


def windows_event_counts(hours: int = 24, _run: Callable = subprocess.run) -> Dict[str, Value]:
    """Count System+Application errors and Application crash events (IDs 1000, 1002). Windows only."""
    if platform.system() != "Windows":
        return {}
    ms = hours * 3600 * 1000

    def count(log: str, query: str) -> Optional[int]:
        try:
            r = _run(["wevtutil", "qe", log, f"/q:{query}", "/f:text", "/c:5000"],
                     capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if r.returncode != 0:
            return None
        return r.stdout.count("Event[")

    t = f"TimeCreated[timediff(@SystemTime) <= {ms}]"
    errs = [count(log, f"*[System[(Level=2) and {t}]]") for log in ("System", "Application")]
    crash = count("Application", f"*[System[(EventID=1000 or EventID=1002) and {t}]]")
    out: Dict[str, Value] = {}
    if None not in errs:
        out["os.error_events_24h"] = (sum(errs), "wevtutil", f"Level=2 in System+Application, last {hours}h, cap 5000/log")
    if crash is not None:
        out["os.app_crash_events_24h"] = (crash, "wevtutil", f"Application EventID 1000/1002, last {hours}h")
    return out


def windows_smart_warning(_wmi_factory: Optional[Callable] = None) -> Dict[str, Value]:
    """SMART predict-failure flag via WMI root\\wmi MSStorageDriver_FailurePredictStatus.

    Usually needs administrator rights and a driver that exposes SMART; often absent
    for NVMe drives. When unavailable the metric stays unavailable.
    """
    if platform.system() != "Windows" and _wmi_factory is None:
        return {}
    try:
        if _wmi_factory is None:
            import wmi  # type: ignore
            conn = wmi.WMI(namespace="root\\wmi")
        else:
            conn = _wmi_factory()
        rows = conn.MSStorageDriver_FailurePredictStatus()
    except Exception:  # noqa: BLE001 - absence is recorded as unavailable
        return {}
    if not rows:
        return {}
    flag = any(bool(getattr(r, "PredictFailure", False)) for r in rows)
    return {"storage.smart_warning": (flag, "wmi.MSStorageDriver_FailurePredictStatus", f"{len(rows)} drives")}


def collect_extra(interval_s: float = 1.0, network_host: Optional[str] = None) -> Dict[str, Value]:
    out: Dict[str, Value] = {}
    out.update(disk_io_busy(interval_s))
    out.update(top_process_cpu(interval_s))
    out.update(windows_event_counts())
    out.update(windows_smart_warning())
    if network_host:
        out.update(network_probe(network_host))
    return out
