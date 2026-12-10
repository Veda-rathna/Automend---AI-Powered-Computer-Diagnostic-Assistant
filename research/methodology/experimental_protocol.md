# Experimental protocol (draft, Phase 4)

1. **Data.** AutoMend-PC v0.1.0 (see `research/dataset/`). Final comparisons use the held-out
   `test` split only. `train`/`dev` may be used to develop prompts and thresholds; record any
   change and its version.
2. **Equal inputs.** All methods receive the same TelemetrySnapshot and user report. Method B and
   the specialists use the same provider chain, temperature 0.0 and token limit.
3. **Methods.** A rules; B single LLM; C specialists without verification (Ablation 1);
   D specialists + deterministic DEVL (Ablation 2); ABL4 hybrid vs cloud-only.
   Ablation 3 (LLM-only verifier) is pending.
4. **Failures** are recorded as failed predictions and count as incorrect. Nothing is discarded.
5. **Metrics.** Definitions with numerators/denominators are stored in every metrics file
   (`automend_research/metrics.py::METRIC_DEFINITIONS`).
6. **Statistics.** Wilson 95 % CI for accuracy; paired bootstrap CIs (2,000 resamples, seeded) for
   accuracy and macro-F1 differences; exact McNemar on paired correctness; Wilcoxon signed-rank on
   paired latency with rank-biserial effect size. Unadjusted p-values; results are labelled
   exploratory when n < 30 or discordant pairs < 10.
7. **Validity threats.** (a) Synthetic labels share cut-offs with Method A and the DEVL, so synthetic
   results cannot show rule validity. (b) Ground-truth `supported_labels` for claims uses the same
   definitions. Independent expert annotation of real and controlled records is required for the
   claim-level metrics to be meaningful. (c) n=30 test scenarios (3 per class) is small; all
   per-class results are exploratory. (d) Cloud LLM outputs are nondeterministic; repeat runs are
   recommended and every run is kept.
8. **Expert evaluation** of recommendation usefulness: independent raters, blinded to method,
   rate each recommendation; template to be prepared in Phase 5.
