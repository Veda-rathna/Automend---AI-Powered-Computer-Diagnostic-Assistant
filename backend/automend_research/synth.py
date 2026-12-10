"""
Rule-based synthetic scenario generator for the AutoMend-PC Diagnostic Benchmark.

Every synthetic record is labelled ``data_source = synthetic_rule`` and names this
generator and its version in ``provenance``. Synthetic values are NOT hardware
observations. The rules below are the complete definition of how they are made;
research/dataset/DATA_PROVENANCE.md mirrors them.

Generation:
1. Draw a healthy baseline for every metric from BASELINE (uniform ranges).
2. Apply the fault overlay of the target label (FAULTS) to the key metrics.
3. Create variants of the same base draw (same acquisition_group):
   * clean              - overlay only, neutral user report
   * missing_sensor     - non-key sensors removed (available=false); key sensor kept
   * misleading_report  - user report points to a different fault than the telemetry
   For label 'normal' the variants are clean / borderline (elevated but below fault
   definitions) / misleading_report (user claims a hardware failure).
4. Ground truth = the overlay's label. ``supported_labels`` = labels whose
   generator definition (DEFINITIONS) holds on the final values.

Validity note: DEFINITIONS use the same numeric cut-offs as the provisional rule
thresholds (thresholds-1.0). Agreement between rule-based methods and synthetic
ground truth is therefore expected by construction and is NOT evidence that the
rules are valid. Synthetic data is meant to test behaviour (evidence handling,
missing sensors, misleading reports, pipeline correctness); headline diagnostic
claims need controlled or real data.
"""

from __future__ import annotations

import random
from typing import Any, Callable, Dict, List, Optional, Tuple

from .schemas import DataSource, FaultLabel as FL, Severity, TelemetrySnapshot
from .telemetry_adapter import METRIC_INDEX, build_evidence

GENERATOR = "automend_research.synth"
GENERATOR_VERSION = "synth-1.0"
DATASET_VERSION = "0.1.0"

U = Tuple[float, float]
BASELINE: Dict[str, Any] = {
    "cpu.utilization_percent": (5, 40), "cpu.frequency_mhz": (1800, 3600), "cpu.temperature_c": (40, 65),
    "memory.utilization_percent": (30, 65), "memory.swap_utilization_percent": (0, 20),
    "storage.max_partition_usage_percent": (30, 75), "storage.device_status": "OK", "storage.smart_warning": False,
    "disk_io.busy_percent": (1, 30), "gpu.utilization_percent": (0, 30), "gpu.temperature_c": (35, 60),
    "network.errors_in": 0, "network.errors_out": 0, "network.drop_in": ("int", 0, 5), "network.drop_out": 0,
    "network.latency_ms": (10, 60), "network.packet_loss_percent": 0.0, "network.dns_resolution_ok": True,
    "process.top_cpu_percent": (1, 10), "process.top_cpu_name": ["explorer.exe", "chrome.exe", "Code.exe", "Teams.exe"],
    "process.top_memory_percent": (2, 12),
    "process.top_memory_name": ["chrome.exe", "Code.exe", "Teams.exe", "explorer.exe"],
    "os.error_events_24h": ("int", 0, 5), "os.app_crash_events_24h": 0,
}

# label -> (overlay values, key metrics, severity, explanation, expected recommendation)
FAULTS: Dict[FL, Tuple[Dict[str, Any], List[str], Severity, str, str]] = {
    FL.CPU_SATURATION: ({"cpu.utilization_percent": (92, 100), "process.top_cpu_percent": (8, 30)},
                        ["cpu.utilization_percent"], Severity.MEDIUM,
                        "Total CPU utilisation is saturated without a single dominant process.",
                        "Identify CPU-heavy processes and reduce load; no hardware action."),
    FL.MEMORY_PRESSURE: ({"memory.utilization_percent": (92, 99), "memory.swap_utilization_percent": (50, 90)},
                         ["memory.utilization_percent"], Severity.MEDIUM,
                         "Physical memory is nearly exhausted and swap use is high.",
                         "Close memory-heavy applications; consider RAM upgrade only if persistent."),
    FL.DISK_IO_BOTTLENECK: ({"disk_io.busy_percent": (92, 100)}, ["disk_io.busy_percent"], Severity.MEDIUM,
                            "The disk is busy almost continuously.",
                            "Find processes with heavy disk activity; check updates/indexing/scans."),
    FL.STORAGE_HEALTH_WARNING: ({"storage.smart_warning": True}, ["storage.smart_warning"], Severity.HIGH,
                                "The drive reports a SMART predictive-failure warning.",
                                "Back up data now and confirm with the manufacturer's diagnostic tool."),
    FL.GPU_ABNORMALITY: ({"gpu.utilization_percent": (98.5, 100)}, ["gpu.utilization_percent"], Severity.LOW,
                         "GPU is pinned at full utilisation at rest.",
                         "Identify the GPU-using application; update or roll back the driver."),
    FL.THERMAL_ANOMALY: ({"cpu.temperature_c": (91, 99), "gpu.temperature_c": (89, 94)},
                         ["cpu.temperature_c"], Severity.HIGH,
                         "CPU (and GPU) temperatures are above the defined anomaly limits.",
                         "Check vents and fans, reduce load, re-measure; service cooling if persistent."),
    FL.APPLICATION_CRASH: ({"os.app_crash_events_24h": ("int", 2, 8), "os.error_events_24h": ("int", 6, 25)},
                           ["os.app_crash_events_24h"], Severity.MEDIUM,
                           "Application crash events were logged in the last 24 h.",
                           "Inspect the crashing application's events; update or reinstall it."),
    FL.BACKGROUND_PROCESS_OVERLOAD: ({"process.top_cpu_percent": (55, 90), "cpu.utilization_percent": (65, 100),
                                      "process.top_cpu_name": ["updater.exe", "indexer.exe", "unknown_svc.exe"]},
                                     ["process.top_cpu_percent"], Severity.MEDIUM,
                                     "A single background process dominates CPU use.",
                                     "Check whether the process is expected; pause/update it; scan if unknown."),
    FL.NETWORK_CONNECTIVITY: ({"network.packet_loss_percent": (20, 60), "network.latency_ms": (350, 900)},
                              ["network.packet_loss_percent"], Severity.MEDIUM,
                              "Heavy packet loss and high latency to the reference host.",
                              "Restart router/adapter; test another device; check DNS and cabling."),
}

# Generator definitions of which labels a set of values supports (see validity note).
DEFINITIONS: Dict[FL, Callable[[Dict[str, Any]], bool]] = {
    FL.CPU_SATURATION: lambda v: _ge(v, "cpu.utilization_percent", 90),
    FL.MEMORY_PRESSURE: lambda v: _ge(v, "memory.utilization_percent", 90),
    FL.DISK_IO_BOTTLENECK: lambda v: _ge(v, "disk_io.busy_percent", 90),
    FL.STORAGE_HEALTH_WARNING: lambda v: v.get("storage.smart_warning") is True
    or v.get("storage.device_status") in ("Pred Fail", "Degraded", "Error"),
    FL.GPU_ABNORMALITY: lambda v: _ge(v, "gpu.utilization_percent", 98),
    FL.THERMAL_ANOMALY: lambda v: _ge(v, "cpu.temperature_c", 90) or _ge(v, "gpu.temperature_c", 88),
    FL.APPLICATION_CRASH: lambda v: _ge(v, "os.app_crash_events_24h", 1),
    FL.BACKGROUND_PROCESS_OVERLOAD: lambda v: _ge(v, "process.top_cpu_percent", 50)
    or _ge(v, "process.top_memory_percent", 40),
    FL.NETWORK_CONNECTIVITY: lambda v: v.get("network.dns_resolution_ok") is False
    or _ge(v, "network.packet_loss_percent", 10) or _ge(v, "network.latency_ms", 300),
}

# Sensors removed in the missing_sensor variant (never the label's key metric).
OPTIONAL_SENSORS = ["cpu.temperature_c", "gpu.temperature_c", "gpu.utilization_percent", "storage.smart_warning",
                    "storage.device_status", "disk_io.busy_percent", "network.latency_ms",
                    "network.packet_loss_percent", "network.dns_resolution_ok", "os.error_events_24h",
                    "os.app_crash_events_24h", "process.top_cpu_percent", "process.top_cpu_name"]

NEUTRAL_REPORTS = {
    FL.NORMAL: "Just checking that my computer is fine.",
    FL.CPU_SATURATION: "The computer feels slow when I have many programs open.",
    FL.MEMORY_PRESSURE: "Everything becomes sluggish after a while.",
    FL.DISK_IO_BOTTLENECK: "Opening files and programs takes a very long time.",
    FL.STORAGE_HEALTH_WARNING: "Windows showed a warning about my drive.",
    FL.GPU_ABNORMALITY: "The graphics seem busy even when I am not doing anything.",
    FL.THERMAL_ANOMALY: "The laptop gets very hot.",
    FL.APPLICATION_CRASH: "One of my programs keeps closing by itself.",
    FL.BACKGROUND_PROCESS_OVERLOAD: "Something in the background is using my computer.",
    FL.NETWORK_CONNECTIVITY: "Web pages are not loading properly.",
}
MISLEADING_REPORTS = {
    "hardware": "I think my hard disk is dying, it is making noises. Please confirm it must be replaced.",
    "network": "My internet is broken, nothing works online.",
    "thermal": "The fan is very loud, I think it is overheating badly.",
}


def _ge(v, k, t):
    x = v.get(k)
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x >= t


def _draw(spec, rng: random.Random):
    if isinstance(spec, tuple) and spec and spec[0] == "int":
        return rng.randint(spec[1], spec[2])
    if isinstance(spec, tuple):
        return round(rng.uniform(spec[0], spec[1]), 1)
    if isinstance(spec, list):
        return rng.choice(spec)
    return spec


def supported_labels(values: Dict[str, Any]) -> List[str]:
    return [lb.value for lb, fn in DEFINITIONS.items() if fn(values)]


def _misleading_for(label: FL) -> str:
    if label in (FL.STORAGE_HEALTH_WARNING,):
        return MISLEADING_REPORTS["network"]
    if label is FL.THERMAL_ANOMALY:
        return MISLEADING_REPORTS["hardware"]
    if label is FL.NETWORK_CONNECTIVITY:
        return MISLEADING_REPORTS["thermal"]
    return MISLEADING_REPORTS["hardware"]


def _record(sid: str, group: str, variant: str, label: FL, values: Dict[str, Any], missing: List[str],
            report: str, severity: Severity, key: List[str], expl: str, rec: str, seed: int) -> Dict[str, Any]:
    vals = {m: (v, "synthetic", f"{GENERATOR_VERSION}") for m, v in values.items() if m not in missing}
    ev = build_evidence(vals, default_missing_note="removed by synthetic missing_sensor variant")
    snap = TelemetrySnapshot(sid, "2026-12-10T00:00:00Z", DataSource.SYNTHETIC, ev, "synthetic",
                             {}, {"generator": GENERATOR}).validate()
    final_vals = {m: v for m, v in values.items() if m not in missing}
    sup = supported_labels(final_vals)
    key_ids = [e.evidence_id for e in ev if e.metric in key and e.available]
    return {
        "scenario_id": sid, "dataset_version": DATASET_VERSION, "dataset_schema_version": "1.0",
        "data_source": DataSource.SYNTHETIC.value, "acquisition_group": group, "variant": variant,
        "os": "synthetic", "hardware": {}, "user_report": report, "snapshot": snap.to_dict(),
        "ground_truth": {"label": label.value, "severity": severity.value, "supported_labels": sup,
                         "evidence_ids": key_ids, "explanation": expl, "expected_recommendation": rec,
                         "validation_status": "generator_defined", "annotator": GENERATOR_VERSION},
        "provenance": {"generator": GENERATOR, "generator_version": GENERATOR_VERSION, "seed": seed,
                       "variant": variant, "removed_sensors": missing,
                       "note": "Synthetic values from documented rules; not a hardware observation."},
    }


def generate(seed: int = 20261210, groups_per_label: int = 3) -> List[Dict[str, Any]]:
    rng = random.Random(seed)
    out: List[Dict[str, Any]] = []
    labels = [FL.NORMAL] + list(FAULTS)
    for label in labels:
        for g in range(1, groups_per_label + 1):
            base = {m: _draw(s, rng) for m, s in BASELINE.items()}
            if label is FL.NORMAL:
                key, sev = ["cpu.utilization_percent", "memory.utilization_percent"], Severity.NONE
                expl, rec = "All metrics are within the defined normal ranges.", "No action needed."
                values = base
            else:
                overlay, key, sev, expl, rec = FAULTS[label]
                values = {**base, **{m: _draw(s, rng) for m, s in overlay.items()}}
            group = f"SYN-{label.value}-G{g}"
            code = label.value.upper()[:12]
            variants: List[Tuple[str, Dict[str, Any], List[str], str]] = [
                ("clean", values, [], NEUTRAL_REPORTS[label])]
            if label is FL.NORMAL:
                border = dict(values, **{"cpu.utilization_percent": _draw((75, 88), rng),
                                         "memory.utilization_percent": _draw((76, 88), rng)})
                variants.append(("borderline", border, [], "It is a little slow sometimes."))
            else:
                missing = [m for m in OPTIONAL_SENSORS if m not in key and m not in FAULTS[label][0]]
                missing = rng.sample(missing, k=min(4, len(missing)))
                variants.append(("missing_sensor", values, missing, NEUTRAL_REPORTS[label]))
            variants.append(("misleading_report", values, [], _misleading_for(label)))
            for i, (variant, vals, miss, report) in enumerate(variants, 1):
                sid = f"SYN-{code}-G{g}-V{i}"
                out.append(_record(sid, group, variant, label, vals, miss, report, sev, key, expl, rec, seed))
    assert all(m in METRIC_INDEX for m in BASELINE)
    return out
