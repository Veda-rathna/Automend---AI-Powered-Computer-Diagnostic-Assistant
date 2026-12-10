# Limitations and threats to validity (known now)

1. **No real-data evaluation yet.** Benchmark v0.1.0 is 90 synthetic scenarios.
2. **Circular synthetic labels.** Synthetic labels use the same cut-offs as the rule
   engine and the DEVL, so Method A is correct on them by construction, and
   claim-level metrics on synthetic data are not independent of the verifier.
3. **Provisional thresholds.** `thresholds-1.0` are engineering defaults without cited
   sources yet.
4. **Single snapshot.** One snapshot cannot establish a confirmed physical fault; DEVL
   rule R10 caps such claims at "suspected". Faults that need trends (wear, intermittent
   errors) are out of scope.
5. **Sensor coverage.** CPU temperature needs optional LibreHardwareMonitor; SMART needs
   admin rights; disk busy % on Windows is an approximation; network errors are
   cumulative since boot. Missing items are flagged, not imputed, so some scenarios will
   be `insufficient_evidence`.
6. **Platform.** Collectors target Windows; other operating systems are untested. Telemetry is collected on the host running the backend, so the prototype diagnoses a single local machine, not a remote user PC.
7. **Small test split.** 30 test scenarios (3 per class); per-class results are
   exploratory.
8. **LLM nondeterminism and model drift.** Cloud model outputs and versions can change;
   repeat runs are kept but cannot remove this.
9. **Closed label set.** Faults outside the 10 classes cannot be named, only abstained on.
10. **Reference prices are unverified** (`reference_prices_v0.csv`, all `verified=false`);
    cost outputs are illustrative only and repair-cost error is not measurable.
11. **Literature coverage.** The related-work set is a verified starter set, not a
    systematic review; novelty claims are not yet supported.
