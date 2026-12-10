# Methodology notes (facts from code, with pointers)

All statements below were checked against the branch `research/phase1-audit` on
2026-12-10. Re-check if the code changes.

- Package: `backend/automend_research/`, separate from the production app.
- Schema v1.0 (`schemas.py`): 10 ground-truth labels + `insufficient_evidence`;
  finding types (normal, observed abnormality, suspected, confirmed, insufficient info);
  six verification statuses.
- Evidence items EV001–EV024 (`research/dataset/DATA_DICTIONARY.md`), each with
  availability. Gaps in the original app: per-process CPU was always 0.0 and CPU
  temperature was never collected (`REPOSITORY_AUDIT.md`).
- Rules: `rules.py` + `config/thresholds_v1.json` (version `thresholds-1.0`,
  provisional).
- DEVL: `devl.py`, `DEVL_VERSION = "devl-det-1.0"`; LLM-only verifier
  `llm_verifier.py`, `devl-llm-1.0`.
- Agents: `agents.py`, `PROMPT_VERSION = "agent-prompt-1.0"`; orchestrator
  `orchestrator.py` (one round, call budget, per-agent timeout).
- Providers: `providers.py` (`ResilientLLM`: fallback at call time, timeout, bounded
  retry, redaction, mock provider for tests only).
- Safety: `safety.py` (no automatic execution of risky commands).
- Dataset: `synth.py` (`synth-1.0`, seed 20261210), v0.1.0 = 90 synthetic, 9 per class;
  split seed 7, 30/30/30; rebuild is byte-identical.
- Metrics: `metrics.py::METRIC_DEFINITIONS`; statistics: `stats.py`.
- Tests: 97 pytest tests passed on 2026-12-10 (`cd backend && pytest`).
- Agent framework: plain Python on the provider layer; AutoGen is not used (author
  decision).
