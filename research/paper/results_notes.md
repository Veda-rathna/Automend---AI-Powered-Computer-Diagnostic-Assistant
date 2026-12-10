# Results notes: PLACEHOLDER (no results yet)

As of 2026-12-10 no experiment on real or controlled data has run. The only run
(`pipeline_test_mock_all_...`) used a mock LLM to test the pipeline; it is git-ignored
and **must never be reported**.

## What Phase 5 must produce before this file is filled
1. Real and controlled captures from Windows machines (`capture_telemetry`), with consent.
2. Independent expert labels (≥ 2 annotators; record agreement).
3. A working Gemini key (or a documented local model) for Methods B–D and ablations.
4. Runs via `run_research_experiment` on the test split; keep every run directory.

## Tables to fill (each cell must cite a run ID)
| Table | Source files | Metrics |
|---|---|---|
| Main comparison A–D | `research/results/<run>/metrics.json` | accuracy (Wilson CI), macro-F1, coverage, success rate |
| Grounding | same | evidence grounding rate, unsupported output rate, unsupported-claim rejection rate, false rejection rate |
| Verifier ablation | ABL3 run | same as grounding + latency |
| Reliability | ABL4 run | success rate, fallback count, latency (Wilcoxon) |
| Paired tests | `stats.json` | McNemar exact, bootstrap CI of differences |

Report repair-cost MAE as "not computable" (no ground-truth costs).
