# Data dictionary (dataset schema 1.0, telemetry schema 1.0)

## Record fields

| Field | Type | Description |
|---|---|---|
| scenario_id | string | Unique ID. Synthetic: `SYN-<LABEL>-G<group>-V<variant>`; captures: `CTL-`/`REAL-<session>-<stress>-<UTC time>` |
| dataset_version | string | Benchmark version (semver) |
| data_source | enum | `synthetic_rule`, `controlled_stress`, `real_collected` |
| acquisition_group | string | Split unit. Variants of one synthetic base draw, or one capture session |
| variant | string | Synthetic: `clean`, `missing_sensor`, `misleading_report`, `borderline`; captures: stress type |
| os, hardware | string, object | Operating system and non-identifying hardware info (no serials) |
| user_report | string | Symptom text given to methods as untrusted input |
| snapshot | object | TelemetrySnapshot (below) |
| ground_truth.label | enum | One of the 10 classes below (`insufficient_evidence` is never a ground-truth label) |
| ground_truth.severity | enum | none, low, medium, high, critical |
| ground_truth.supported_labels | list | Labels the telemetry supports under the benchmark definitions; used for claim metrics |
| ground_truth.evidence_ids | list | Evidence items that establish the label |
| ground_truth.explanation / expected_recommendation | string | Reference explanation and action |
| ground_truth.validation_status | enum | `generator_defined` (synthetic), `stress_design` (controlled, condition reached), `expert_validated`, `pending_review` |
| ground_truth.annotator | string | Generator version or annotator name |
| provenance | object | Generator/capture version, seed or session, removed sensors, stress details, platform |

## Classes

`normal`, `cpu_saturation`, `memory_pressure`, `disk_io_bottleneck`, `storage_health_warning`,
`gpu_abnormality`, `thermal_anomaly`, `application_crash`, `background_process_overload`,
`network_connectivity`.

## Telemetry evidence (fixed IDs)

| ID | Metric | Unit | Collector |
|---|---|---|---|
| EV001 | cpu.utilization_percent | % | psutil (1 s) |
| EV002 | cpu.frequency_mhz | MHz | psutil |
| EV003 | cpu.temperature_c | °C | LibreHardwareMonitor (optional) |
| EV004 | memory.utilization_percent | % | psutil |
| EV005 | memory.swap_utilization_percent | % | psutil |
| EV006 | storage.max_partition_usage_percent | % | psutil |
| EV007 | storage.device_status | text | WMI Win32_DiskDrive.Status |
| EV008 | storage.smart_warning | bool | WMI MSStorageDriver_FailurePredictStatus (admin) |
| EV009 | disk_io.busy_percent | % | psutil disk counters (Windows: approximation) |
| EV010 | gpu.utilization_percent | % | GPUtil |
| EV011 | gpu.temperature_c | °C | GPUtil |
| EV012-15 | network.errors_in/out, drop_in/out | count | psutil, cumulative since boot |
| EV016 | network.latency_ms | ms | TCP connect median (opt-in) |
| EV017 | network.packet_loss_percent | % | TCP connect failures (opt-in) |
| EV018 | network.dns_resolution_ok | bool | getaddrinfo (opt-in) |
| EV019-20 | process.top_cpu_percent / name | %, text | psutil with 1 s interval, normalised to all CPUs |
| EV021-22 | process.top_memory_percent / name | %, text | psutil |
| EV023 | os.error_events_24h | count | wevtutil (Windows) |
| EV024 | os.app_crash_events_24h | count | wevtutil, Application IDs 1000/1002 |

Every metric is present in every snapshot. `available: false` with `value: null` and a
note means it was not measured; it must not be read as normal.
