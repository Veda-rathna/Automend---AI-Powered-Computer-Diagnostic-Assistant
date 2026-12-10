# Reproducibility

```bash
cd backend
pip install -r requirements.txt -r requirements-research.txt   # on Linux omit wmi
pytest                                                          # unit tests (mocked LLMs)
python manage.py build_benchmark --force                        # regenerates v0.1.0 byte-identically from seed
python manage.py run_research_experiment --config research/experiments/experiment_config.yaml
```

Every run writes a new `research/results/raw/<experiment_id>/` (the runner refuses to reuse a
directory) with `manifest.json` (git commit and dirty flag, dataset and split SHA-256, seed,
methods, provider chain, prompt/threshold/DEVL/schema versions, dependency versions, OS and
hardware) and `config.json`. To repeat a run, pass that `config.json` back with `--config`.
Runs using `mock_*` providers are pipeline tests, are flagged in the manifest and report, and
are git-ignored. Runs using Gemini are nondeterministic.
