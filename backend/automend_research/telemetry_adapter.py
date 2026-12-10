"""
Adapter: legacy ``HardwareMonitor.get_system_health()`` dict -> ``TelemetrySnapshot``.

The adapter does not collect anything itself and does not modify the production
collector. It (1) normalises units and names, (2) assigns deterministic evidence
IDs, and (3) records every metric in ``METRICS`` explicitly, marking it
``available=False`` with a reason when the legacy collector did not provide it.

Privacy: free-text user descriptions, full process lists, network connection
addresses and hardware serials are deliberately NOT copied into the snapshot.
Only the single top memory-consuming process name is kept, because process-level
diagnosis needs it.
"""

from __future__ import annotations

import math
import platform
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from .schemas import DataSource, DiagnosticCategory, Evidence, Scalar, TelemetrySnapshot

ADAPTER_VERSION = "1.0"


@dataclass(frozen=True)
class MetricSpec:
    name: str
    unit: str
    category: DiagnosticCategory
    description: str


# Order matters: evidence IDs are assigned in this order, so IDs are stable
# across runs for the same metric set.
METRICS: Tuple[MetricSpec, ...] = (
    MetricSpec("cpu.utilization_percent", "%", DiagnosticCategory.CPU, "Total CPU utilisation (psutil, 1 s interval)"),
    MetricSpec("cpu.frequency_mhz", "MHz", DiagnosticCategory.CPU, "Current CPU frequency"),
    MetricSpec("cpu.temperature_c", "°C", DiagnosticCategory.THERMAL, "Max CPU temperature sensor reading"),
    MetricSpec("memory.utilization_percent", "%", DiagnosticCategory.MEMORY, "Physical memory in use"),
    MetricSpec("memory.swap_utilization_percent", "%", DiagnosticCategory.MEMORY, "Swap / page file in use"),
    MetricSpec("storage.max_partition_usage_percent", "%", DiagnosticCategory.STORAGE, "Fullest mounted partition"),
    MetricSpec("storage.device_status", "", DiagnosticCategory.STORAGE, "Worst WMI Win32_DiskDrive.Status (OK = no warning reported)"),
    MetricSpec("storage.smart_warning", "bool", DiagnosticCategory.STORAGE, "SMART predictive-failure flag"),
    MetricSpec("disk_io.busy_percent", "%", DiagnosticCategory.DISK_IO, "Disk active time"),
    MetricSpec("gpu.utilization_percent", "%", DiagnosticCategory.GPU, "Max GPU load"),
    MetricSpec("gpu.temperature_c", "°C", DiagnosticCategory.THERMAL, "Max GPU temperature"),
    MetricSpec("network.errors_in", "count", DiagnosticCategory.NETWORK, "Cumulative inbound NIC errors since boot"),
    MetricSpec("network.errors_out", "count", DiagnosticCategory.NETWORK, "Cumulative outbound NIC errors since boot"),
    MetricSpec("network.drop_in", "count", DiagnosticCategory.NETWORK, "Cumulative inbound drops since boot"),
    MetricSpec("network.drop_out", "count", DiagnosticCategory.NETWORK, "Cumulative outbound drops since boot"),
    MetricSpec("network.latency_ms", "ms", DiagnosticCategory.NETWORK, "Round-trip latency to a reference host"),
    MetricSpec("network.packet_loss_percent", "%", DiagnosticCategory.NETWORK, "Packet loss to a reference host"),
    MetricSpec("network.dns_resolution_ok", "bool", DiagnosticCategory.NETWORK, "Reference DNS lookup succeeded"),
    MetricSpec("process.top_cpu_percent", "%", DiagnosticCategory.SOFTWARE, "CPU share of the busiest process"),
    MetricSpec("process.top_cpu_name", "", DiagnosticCategory.SOFTWARE, "Name of the busiest process"),
    MetricSpec("process.top_memory_percent", "%", DiagnosticCategory.SOFTWARE, "Memory share of the largest process"),
    MetricSpec("process.top_memory_name", "", DiagnosticCategory.SOFTWARE, "Name of the largest process"),
    MetricSpec("os.error_events_24h", "count", DiagnosticCategory.SOFTWARE, "System/Application error events in last 24 h"),
    MetricSpec("os.app_crash_events_24h", "count", DiagnosticCategory.SOFTWARE, "Application crash events in last 24 h"),
)

METRIC_INDEX: Dict[str, MetricSpec] = {m.name: m for m in METRICS}

NOT_COLLECTED = "not collected by the current AutoMend collector"


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return round(float(v), 3)


def _extract(raw: Dict[str, Any]) -> Dict[str, Tuple[Scalar, str, str]]:
    """Return metric -> (value, source, note). Missing metrics are simply absent."""
    out: Dict[str, Tuple[Scalar, str, str]] = {}
    cpu = raw.get("cpu") if isinstance(raw.get("cpu"), dict) else {}
    mem = raw.get("memory") if isinstance(raw.get("memory"), dict) else {}

    v = _num(cpu.get("total_usage"))
    if v is not None and 0 <= v <= 100:
        out["cpu.utilization_percent"] = (v, "psutil.cpu_percent", "")
    v = _num(cpu.get("current_frequency"))
    if v is not None and v > 0:
        out["cpu.frequency_mhz"] = (v, "psutil.cpu_freq", "")

    v = _num(mem.get("percentage"))
    if v is not None and 0 <= v <= 100:
        out["memory.utilization_percent"] = (v, "psutil.virtual_memory", "")
    v = _num(mem.get("swap_percentage"))
    if v is not None and 0 <= v <= 100:
        out["memory.swap_utilization_percent"] = (v, "psutil.swap_memory", "")

    disks = raw.get("disk")
    if isinstance(disks, list):
        pcts = [_num(d.get("percentage")) for d in disks if isinstance(d, dict)]
        pcts = [p for p in pcts if p is not None and 0 <= p <= 100]
        if pcts:
            out["storage.max_partition_usage_percent"] = (max(pcts), "psutil.disk_usage", f"{len(pcts)} partitions")

    issue = raw.get("issue_specific") if isinstance(raw.get("issue_specific"), dict) else {}
    drives = (issue.get("storage_detailed") or {}).get("drives") if isinstance(issue.get("storage_detailed"), dict) else None
    if isinstance(drives, list):
        statuses = [str(d.get("status")) for d in drives if isinstance(d, dict) and d.get("status")]
        if statuses:
            worst = next((s for s in statuses if s.upper() != "OK"), "OK")
            out["storage.device_status"] = (worst, "wmi.Win32_DiskDrive.Status", f"{len(statuses)} drives")

    # Temperatures: only from real sensors (LibreHardwareMonitor thermal map).
    adv = raw.get("advanced_sensors") if isinstance(raw.get("advanced_sensors"), dict) else {}
    thermal = adv.get("thermal_sensors") if isinstance(adv.get("thermal_sensors"), dict) else {}
    cpu_t = [_num(s.get("value")) for k, s in thermal.items()
             if isinstance(s, dict) and ("cpu" in k.lower() or "core" in k.lower() or "package" in k.lower())]
    cpu_t = [t for t in cpu_t if t is not None and -20 < t < 150]
    if cpu_t:
        out["cpu.temperature_c"] = (max(cpu_t), "librehardwaremonitor", "")

    gpus: List[Dict[str, Any]] = []
    disp = issue.get("display") if isinstance(issue.get("display"), dict) else {}
    if isinstance(disp.get("graphics_cards"), list):
        gpus += [g for g in disp["graphics_cards"] if isinstance(g, dict)]
    loads = [_num(g.get("load")) for g in gpus]
    loads = [x for x in loads if x is not None and 0 <= x <= 100]
    if loads:
        out["gpu.utilization_percent"] = (max(loads), "GPUtil", "")
    temps = [_num(g.get("temperature")) for g in gpus]
    temps = [t for t in temps if t is not None and -20 < t < 150]
    if temps:
        out["gpu.temperature_c"] = (max(temps), "GPUtil", "")

    net = raw.get("network") if isinstance(raw.get("network"), dict) else {}
    for src, dst in (("errors_in", "network.errors_in"), ("errors_out", "network.errors_out"),
                     ("dropin", "network.drop_in"), ("dropout", "network.drop_out")):
        v = _num(net.get(src))
        if v is not None and v >= 0:
            out[dst] = (int(v), "psutil.net_io_counters", "cumulative since boot; not a rate")

    procs = raw.get("processes")
    if isinstance(procs, list):
        plist = [p for p in procs if isinstance(p, dict)]
        mem_p = [(p.get("name"), _num(p.get("memory_percent"))) for p in plist]
        mem_p = [(n, v) for n, v in mem_p if v is not None and isinstance(n, str)]
        if mem_p:
            name, v = max(mem_p, key=lambda t: t[1])
            out["process.top_memory_percent"] = (v, "psutil.process_iter", "")
            out["process.top_memory_name"] = (name[:128], "psutil.process_iter", "")
        # The legacy collector reads cpu_percent on the first iteration without an
        # interval, which psutil documents as returning 0.0. Those values are
        # therefore not usable as evidence; record them as unavailable instead.
    return out


_UNAVAILABLE_NOTES = {
    "process.top_cpu_percent": "legacy collector samples per-process cpu_percent without an interval (always 0.0)",
    "process.top_cpu_name": "legacy collector samples per-process cpu_percent without an interval (always 0.0)",
    "storage.smart_warning": NOT_COLLECTED,
    "disk_io.busy_percent": NOT_COLLECTED,
    "network.latency_ms": NOT_COLLECTED,
    "network.packet_loss_percent": NOT_COLLECTED,
    "network.dns_resolution_ok": NOT_COLLECTED,
    "os.error_events_24h": NOT_COLLECTED + " in the diagnosis path",
    "os.app_crash_events_24h": NOT_COLLECTED + " in the diagnosis path",
}


def build_evidence(values: Dict[str, Tuple[Scalar, str, str]],
                   default_missing_note: str = "sensor or data not available on this system") -> List[Evidence]:
    """Create one Evidence per METRICS entry, in fixed order, with IDs EV001..."""
    unknown = set(values) - set(METRIC_INDEX)
    if unknown:
        raise ValueError(f"unknown metrics: {sorted(unknown)}")
    evidence = []
    for i, spec in enumerate(METRICS, start=1):
        eid = f"EV{i:03d}"
        if spec.name in values:
            val, src, note = values[spec.name]
            evidence.append(Evidence(eid, spec.name, val, spec.unit, src, True, note))
        else:
            evidence.append(Evidence(eid, spec.name, None, spec.unit, "", False,
                                     _UNAVAILABLE_NOTES.get(spec.name, default_missing_note)))
    return evidence


def snapshot_from_legacy(raw: Dict[str, Any], snapshot_id: str,
                         data_source: DataSource = DataSource.REAL,
                         provenance: Optional[Dict[str, Any]] = None,
                         extra: Optional[Dict[str, Tuple[Scalar, str, str]]] = None) -> TelemetrySnapshot:
    """``extra``: values from ``collectors.collect_extra`` (research-side collectors).
    They fill metrics the legacy collector lacks and replace the unusable legacy values."""
    if not isinstance(raw, dict):
        raise ValueError("legacy telemetry must be a dict")
    sysinfo = raw.get("system_info") if isinstance(raw.get("system_info"), dict) else {}
    prov = {
        "adapter": "telemetry_adapter.snapshot_from_legacy",
        "adapter_version": ADAPTER_VERSION,
        "collector": "pc_diagnostic.hardware_monitor.HardwareMonitor",
        "issue_types_detected": raw.get("issue_types_detected", []),
        "extra_collectors": sorted(extra) if extra else [],
    }
    prov.update(provenance or {})
    return TelemetrySnapshot(
        snapshot_id=snapshot_id,
        collected_at=str(raw.get("timestamp") or ""),
        data_source=data_source,
        evidence=build_evidence({**_extract(raw), **(extra or {})}),
        os=str(sysinfo.get("platform") or platform.system()),
        hardware={k: sysinfo.get(k) for k in ("processor", "machine") if sysinfo.get(k)},
        provenance=prov,
    ).validate()
