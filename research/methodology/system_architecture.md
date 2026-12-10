# AutoMend Research Architecture (Phase 2 design)

Status: implemented 2026-12-10 (Phase 3) and unit-tested with mocked LLMs. Module map:
`schemas.py`, `telemetry_adapter.py`, `collectors.py`, `rules.py` + `config/thresholds_v1.json`, `devl.py`,
`providers.py`, `agents.py`, `recommendation.py`, `safety.py`, `orchestrator.py` (all in `backend/automend_research/`).

Decision (researcher, 2026-12-10): **plain-Python agents** over the existing
`pc_diagnostic.llm` provider layer. AutoGen is not used.

## 1. Separation from the production app

All research code lives in `backend/automend_research/`. It imports the production
collector (`HardwareMonitor`) and provider layer (`pc_diagnostic.llm`) read-only and
does not change any existing endpoint, model or migration.

## 2. Data flow

```
HardwareMonitor (unchanged)  ──►  telemetry_adapter  ──►  TelemetrySnapshot (v1.0)
   or benchmark record                                   evidence EV001..EV024,
                                                         each available / unavailable
                                         │
             ┌───────────────────────────┼──────────────────────────────┐
             ▼                           ▼                              ▼
   Method A: rules            Method B: single LLM          Methods C/D: orchestrator
   (deterministic)            (1 call, same snapshot)        ├─ select agents by category
             │                           │                    ├─ Hardware / Software /
             │                           │                    │  Performance / Network agents
             │                           │                    │  (≤1 call each, timeout)
             │                           │                    ├─ aggregate + conflict check
             │                           │                    └─ D only: DEVL ─► Recommendation agent
             ▼                           ▼                              ▼
        Finding[] (v1.0, validated; produced_by records rule/LLM/mock, provider, model, prompt version)
```

All four methods receive the identical `TelemetrySnapshot` (and the same optional
user report text). No method receives extra information.

## 3. Schemas (v1.0)

| Record | Purpose | Key rules |
|---|---|---|
| `Evidence` | one metric value | ID `EV###`; `available=false` ⇒ `value=null` with a reason note; NaN rejected |
| `TelemetrySnapshot` | one observation | `data_source` ∈ {real_collected, controlled_stress, synthetic_rule}; unique IDs; provenance dict |
| `Claim` | one assertion | closed `fault_label` set; cites `evidence_ids`; self-reported confidence |
| `Finding` | one method/agent conclusion | `finding_type` separates observed abnormality / suspected / confirmed / insufficient information; `produced_by` mandatory |
| `ClaimVerification` / `VerificationResult` | DEVL output | status per claim and overall; action; original finding preserved verbatim |

Confidence values from LLMs are stored but are not calibrated probabilities and must
not be reported as such.

Fault labels (shared by methods and ground truth): `normal, cpu_saturation,
memory_pressure, disk_io_bottleneck, storage_health_warning, gpu_abnormality,
thermal_anomaly, application_crash, background_process_overload,
network_connectivity`, plus the abstention label `insufficient_evidence`.

### Telemetry gaps found while building the adapter

The adapter registers 24 metrics. With the current collector, these are always
unavailable and are recorded as such rather than guessed:
`storage.smart_warning`, `disk_io.busy_percent`, `network.latency_ms`,
`network.packet_loss_percent`, `network.dns_resolution_ok`,
`os.error_events_24h`, `os.app_crash_events_24h`, and
`process.top_cpu_percent/name` (the legacy collector reads per-process
`cpu_percent` without a sampling interval, which psutil documents as returning 0.0).
CPU temperature is available only when LibreHardwareMonitor is installed.
Phase 3 adds research-side collectors for the collectable ones (disk I/O rate,
per-process CPU with an interval, latency/DNS to a configurable host, Windows
event counts); the production collector stays unchanged.

## 4. Agents (Phase 3)

| Agent | Categories | Metrics it may cite |
|---|---|---|
| Hardware | storage, gpu, thermal | storage.*, gpu.*, cpu.temperature_c |
| Software | software | process.*, os.* |
| Performance | cpu, memory, disk_io | cpu.utilization/frequency, memory.*, disk_io.*, storage.max_partition_usage_percent |
| Network | network | network.* |
| Recommendation | (post-verification) | verified findings only + reference-price table |

Each agent receives only its relevant metrics plus availability flags, must return
JSON matching `Finding`, and is invoked at most once per scenario. Invalid JSON is
recorded as `INVALID_OUTPUT`, never repaired silently.

## 5. Orchestration protocol (bounded)

1. Validate snapshot.
2. Select agents: an agent is selected if any of its metrics is available, or if the
   user report mentions its category (keyword map, documented). Unselected agents are
   recorded as `SKIPPED`.
3. Run selected agents sequentially (default) with `agent_timeout_s`; global cap
   `max_llm_calls_per_scenario`; `max_rounds = 1` (no agent-to-agent conversation).
4. Record an `AgentRun` for every agent, including timeouts, errors and invalid output.
5. Aggregate: if all agents report normal ⇒ `normal`. Otherwise rank abnormal findings
   by severity, then by number of *available* cited evidence items. Record conflicts
   (e.g., one agent says `normal` for a category another flags) in `conflicts`.
6. Method C stops here. Method D passes every finding to the DEVL, then to the
   Recommendation agent, and recomputes the final label from accepted/qualified findings.
   If every abnormal finding is rejected, the final label is `insufficient_evidence`
   unless the deterministic normal-check passes.

## 6. Diagnostic Evidence Verification Layer (deterministic DEVL)

The DEVL does **not** trust an agent's citations. For each claim it independently
re-derives support from the snapshot using explicit, versioned rules.

Per-claim checks, in order:

1. **Existence**: every cited ID exists in the snapshot (else `unknown_evidence_ids`).
2. **Availability**: cited evidence is `available` (unavailable citations are treated as missing).
3. **Relevance**: cited metric belongs to the claim label's relevant-metric set
   (else `irrelevant_evidence_ids`).
4. **Required evidence**: each label has required metrics; if none is available ⇒
   `INSUFFICIENT_EVIDENCE`.
5. **Support predicates** (configurable thresholds), e.g. `cpu_saturation` needs
   `cpu.utilization_percent ≥ T_cpu`; `storage_health_warning` needs
   `storage.smart_warning = true` or `storage.device_status ≠ OK`.
6. **Contradiction predicates**, e.g. `storage_health_warning` is contradicted by
   `smart_warning = false` and `device_status = OK`; `normal` is contradicted by any
   support predicate of another label being met.
7. **Physical-fault guard**: a hardware-failure label supported only by utilisation
   metrics is `UNSUPPORTED` (utilisation alone never establishes physical failure).

Claim status:

| Condition | Status |
|---|---|
| contradiction predicate met | CONTRADICTED |
| required metrics unavailable | INSUFFICIENT_EVIDENCE |
| support met and all citations valid/relevant | VERIFIED |
| support met but some citations unknown/irrelevant, or only part of a multi-part claim supported | PARTIALLY_VERIFIED |
| support not met | UNSUPPORTED |
| severity critical, or safety-relevant (thermal ≥ critical limit, possible data loss) | HUMAN_REVIEW_REQUIRED (overrides) |

Finding status = worst claim status (order: CONTRADICTED > UNSUPPORTED >
INSUFFICIENT_EVIDENCE > PARTIALLY_VERIFIED > VERIFIED), with HUMAN_REVIEW_REQUIRED
overriding. Action map: VERIFIED → accept; PARTIALLY_VERIFIED → qualify;
INSUFFICIENT_EVIDENCE → qualify (state what to measure); UNSUPPORTED / CONTRADICTED →
reject; HUMAN_REVIEW_REQUIRED → escalate. Uncertainty is an ordinal (low/medium/high)
derived from the number of available supporting metrics and the margin to the
threshold; it is not a probability.

Worked example (from the prompt): CPU 95 %, RAM 91 %, storage status OK, no SMART
warning, claim "storage device is failing" citing the CPU metric ⇒ citation
irrelevant; support predicate false; contradiction predicate true ⇒ **CONTRADICTED**
(if SMART is unavailable: **UNSUPPORTED**), action reject, revised recommendation
"investigate high CPU and memory use before any hardware replacement".

Thresholds are provisional engineering defaults stored in a versioned config. Each
will be documented with its source (vendor documentation or cited literature) in
Phase 3; until then they must be described as provisional in any write-up.

An LLM-only verifier (Ablation 3) implements the same `EvidenceVerifier` interface so
it can be swapped in for a fair comparison.

## 7. Metric definitions that depend on this design

- **Evidence grounding rate** = claims whose status is VERIFIED or PARTIALLY_VERIFIED
  under the deterministic rules ÷ all claims made. Citation counts are not used.
- **Unsupported claim rejection rate** = claims labelled unsupported in the
  ground-truth annotation that the method rejected ÷ all such claims.
- **False rejection rate** = ground-truth-supported claims that were rejected ÷ all
  ground-truth-supported claims.

Ground-truth claim annotations are produced in Phase 4/5 and must be independent of
the DEVL rules (otherwise the metric is circular). This is a known validity risk and
is recorded in the limitations.
