# Dataset validation: AutoMend-PC v0.1.0

- Records: 90
- Errors: 0
- Warnings: 0

## Class distribution

| Label | Count |
|---|---|
| application_crash | 9 |
| background_process_overload | 9 |
| cpu_saturation | 9 |
| disk_io_bottleneck | 9 |
| gpu_abnormality | 9 |
| memory_pressure | 9 |
| network_connectivity | 9 |
| normal | 9 |
| storage_health_warning | 9 |
| thermal_anomaly | 9 |

## Data sources

| Source | Count |
|---|---|
| synthetic_rule | 90 |

## Ground-truth validation status

| Status | Count |
|---|---|
| generator_defined | 90 |

## Unavailable metrics (records in which each metric is unavailable)

| Metric | Records |
|---|---|
| cpu.temperature_c | 5 |
| disk_io.busy_percent | 10 |
| gpu.temperature_c | 9 |
| gpu.utilization_percent | 11 |
| network.dns_resolution_ok | 11 |
| network.latency_ms | 7 |
| network.packet_loss_percent | 5 |
| os.app_crash_events_24h | 7 |
| os.error_events_24h | 7 |
| process.top_cpu_name | 11 |
| process.top_cpu_percent | 9 |
| storage.device_status | 9 |
| storage.smart_warning | 7 |

## Checks

- Duplicate scenario IDs: none
- Identical telemetry+report pairs: none
- Split leakage (group or identical telemetry across splits): none

## Build

- Generator: synth-1.0, seed 20261210, groups/label 3
- Split seed 7; split sizes: train=30, dev=30, test=30
- Captured records skipped as pending_review: 0
