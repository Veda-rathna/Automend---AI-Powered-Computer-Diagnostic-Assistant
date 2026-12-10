# AutoMend Research Implementation Progress

| Phase | Status | Date | Notes |
|---|---|---|---|
| 1. Repository audit | Done | 2026-12-10 | See `REPOSITORY_AUDIT.md`. No source code changed. |
| 2. Research architecture | Not started | | Awaiting decision on AutoGen vs plain-Python agents |
| 3. Core implementation | Not started | | |
| 4. Experimental infrastructure | Not started | | |
| 5. Experimental validation | Not started | | Needs Windows machine for real telemetry; Gemini key for cloud runs |
| 6. Research documentation | Not started | | |
| 7. Quality assurance | Not started | | |

## Phase 1 summary

- Files created: `research/REPOSITORY_AUDIT.md`, `research/IMPLEMENTATION_PROGRESS.md`.
- Files modified: none.
- Tests run: `manage.py check` (pass), `makemigrations --check` (no changes), `manage.py test` (fails: import error in `backend/test_gemini_direct.py`, a manual script), `test_autogen_integration.py` (script reports 4/4, but one of three tasks failed on Linux and the script still passes; it is not a reliable test).
- Key findings: diagnosis is a single LLM call; multi-agent path is not functional; no evidence verification, dataset, baselines, evaluation or automated tests exist; a Google API key is exposed in public git history.

## Open issues / decisions needed

1. Rotate the Google API key exposed in commit `de10323` (owner action).
2. Agent framework: plain-Python agents over the existing provider interface (recommended) vs. re-introducing AutoGen (0.2 / AG2 / 0.4 are incompatible).
3. Pushing from the research session to GitHub is currently refused; the Claude GitHub App needs to be installed on the repository.

## Estimated effort (working sessions, rough)

| Phase | Estimate | Main dependency |
|---|---|---|
| 2 Architecture (schemas, interfaces, DEVL design) | 1–2 | none |
| 3 Core (agents, orchestrator, DEVL, providers, tests) | 3–5 | none (mocked LLM) |
| 4 Experiment infrastructure (runner, metrics, stats, synthetic data) | 2–4 | none |
| 5 Validation (real/stress telemetry, labelling, real LLM runs, ablations) | 3–6 + researcher time | Windows machine, Gemini key/quota, optional local LLM, expert labellers |
| 6 Documentation and figures | 1–2 | Phase 5 results |
| 7 QA | 1 | all |

## Next task

Phase 2: create `backend/automend_research/` with versioned telemetry, evidence, finding and verification schemas, plus a pytest harness, without touching production views.
