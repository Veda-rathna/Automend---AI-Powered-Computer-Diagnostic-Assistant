# AutoMend-PC Diagnostic Benchmark (v0.1.0)

A **proposed** benchmark built for this project. It is not an existing public dataset.

## Current contents (v0.1.0, built 2026-12-10)

| Source | Records | Ground truth |
|---|---|---|
| C. Synthetic (`synthetic_rule`) | 90 | `generator_defined` |
| B. Controlled stress (`controlled_stress`) | 0 | to be captured on a Windows machine (Phase 5) |
| A. Real (`real_collected`) | 0 | to be captured and expert-labelled (Phase 5) |

10 classes x 9 scenarios (3 acquisition groups x 3 variants). Splits are by acquisition
group, stratified by label: train 30 / dev 30 / test 30. See `../validation/dataset_validation.md`.

**Important limitation.** The synthetic ground-truth definitions use the same numeric
cut-offs as the provisional rule thresholds. Rule-based methods (Method A, the DEVL)
therefore agree with synthetic labels by construction. Synthetic data is for testing
behaviour (evidence handling, missing sensors, misleading user reports, pipeline
correctness). Claims about diagnostic accuracy need controlled and real data.

## Files

- `processed/automend_pc_v0.1.0.jsonl`: one scenario per line (format in `DATA_DICTIONARY.md`).
- `splits/automend_pc_v0.1.0_splits.json`: scenario -> train/dev/test.
- `raw/controlled/*.jsonl`, `raw/real/*.jsonl`: append-only capture files (one per session).

## Build / extend

```bash
cd backend
# capture (on the target Windows PC; stress tests are bounded, see automend_research/capture.py)
python manage.py capture_telemetry --source controlled --session pc1-s1 --stress cpu --yes
python manage.py capture_telemetry --source real --session pc1-real --label normal --report "..." --annotator NAME
# rebuild (bump DATASET_VERSION in automend_research/synth.py when content changes)
python manage.py build_benchmark                    # excludes pending_review captures
python manage.py build_benchmark --include-pending  # only for exploratory analysis
```

Records whose ground truth is `pending_review` are excluded from the default build until
an independent expert validates them.
