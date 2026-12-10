# AutoMend Research Implementation Progress

| Phase | Status | Date | Notes |
|---|---|---|---|
| 1. Repository audit | Done | 2026-12-10 | See `REPOSITORY_AUDIT.md`. No source code changed. |
| 2. Research architecture | Done | 2026-12-10 | Schemas, adapter, interfaces, DEVL design; 23 tests pass |
| 3. Core implementation | Done (mocked LLM only) | 2026-12-10 | Rules, DEVL, providers, agents, orchestrator, collectors; 71 tests pass |
| 4. Experimental infrastructure | Done | 2026-12-10 | Benchmark v0.1.0 (90 synthetic), runner, metrics, stats, capture tool; 93 tests pass |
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

## Phase 2 summary

- Files created: `backend/automend_research/{__init__,schemas,telemetry_adapter,interfaces}.py`,
  `backend/automend_research/tests/{test_schemas,test_telemetry_adapter}.py`, `backend/pytest.ini`,
  `backend/requirements-research.txt`, `research/methodology/system_architecture.md`.
- Files modified: none outside `research/` (production code untouched).
- Architecture decisions: stdlib-only schemas (no new runtime dependency); closed fault-label set shared by
  methods and ground truth; every metric recorded with explicit availability; DEVL re-derives support from
  the snapshot instead of trusting citations; bounded one-round orchestration.
- Tests: `cd backend && pytest` -> 23 passed (Linux, Python 3.13.18, pytest 8.3.4), including one
  integration test that runs the unmodified production collector locally. No network or cloud calls.
- New finding: legacy per-process CPU values are always 0.0 (psutil first-call behaviour); recorded as unavailable.
- Unresolved: 9 of 24 metrics cannot be collected yet; DEVL thresholds still need documented sources;
  `manage.py test` still fails on the legacy manual script (pytest is the supported runner).

## Phase 3 summary

- Files created (all under `backend/automend_research/`): `rules.py`, `config/thresholds_v1.json`, `devl.py`,
  `providers.py`, `agents.py`, `recommendation.py`, `data/reference_prices_v0.csv`, `safety.py`, `orchestrator.py`,
  `collectors.py`, tests `test_rules/test_devl/test_providers/test_agents/test_orchestrator/test_recommendation/test_collectors.py`.
- Files modified: `interfaces.py` (added `recommendations`, `method` to OrchestrationResult), `telemetry_adapter.py`
  (optional `extra` values from research collectors). Production app code still untouched.
- Methods now runnable in code: A `run_method_a`, B `run_method_b`, C `Orchestrator(verifier=None)`,
  D `Orchestrator(verifier=DeterministicVerifier())`.
- Tests: `cd backend && pytest` -> 71 passed (Linux, Python 3.13.18). All LLM behaviour is MOCKED; these tests prove
  control flow, validation and safety behaviour only, not diagnostic performance.
- Behaviour shown by tests on the prompt's example (CPU 95 %, RAM 91 %, storage OK, agent claims storage failure):
  Method C outputs `storage_health_warning`; Method D rejects it (UNSUPPORTED, rules R3+R7) and outputs a
  CPU/memory label with no replacement suggestion. This is a unit-test scenario, not an experimental result.

### Known limitations introduced or confirmed in Phase 3

- Thresholds (`thresholds-1.0`) are provisional engineering defaults with no documented source yet.
- Method A and the deterministic DEVL share the same predicates; A-vs-D comparisons must state this.
- Timeouts stop waiting but cannot kill a running provider thread (Python limitation); late results are discarded.
- Reference prices are the legacy unsourced table, every row flagged `verified=false`.
- Windows collectors (event counts, SMART) are implemented but only tested with fakes; need a Windows run.
- Disk busy % on Windows is an approximation from read+write time (capped at 100 %).
- Network probe uses TCP connect, not ICMP; it is off unless a host is configured.
- The legacy Gemini provider reports 0 tokens; the wrapper records tokens as unknown (None) for it.
- Rules are single-snapshot; 'sustained' conditions need multi-sample telemetry.

## Phase 4 summary

- Created in `backend/automend_research/`: `dataset.py`, `synth.py`, `capture.py`, `metrics.py`, `stats.py`,
  `experiment.py`, `apps.py`, management commands `build_benchmark`, `capture_telemetry`,
  `run_research_experiment`, tests `test_dataset/test_metrics_stats/test_experiment/test_capture.py`.
- Created in `research/`: `dataset/{README,DATA_DICTIONARY,DATA_PROVENANCE}.md`, `dataset/processed/automend_pc_v0.1.0.jsonl`,
  `dataset/splits/...json`, `validation/dataset_validation.md`, `experiments/{experiment_config,ablations_config}.yaml`,
  `methodology/{experimental_protocol,reproducibility}.md`.
- Modified: `backend/pc_diagnostic/settings.py` (added `automend_research` to INSTALLED_APPS: no models, no
  migrations, commands only); `backend/requirements-research.txt` (numpy, scipy, PyYAML); `.gitignore`
  (mock pipeline-test results); `experiment.py` records rule fallback.
- Tests: `cd backend && pytest` -> 93 passed (Linux, Python 3.13.18). Benchmark rebuild from seed is byte-identical.
- Pipeline dry run: `run_research_experiment --method all --llm-chain mock_normal` completed on the 30 test
  scenarios and produced predictions, metrics, statistics and a report. Mock runs are flagged PIPELINE TEST ONLY
  and git-ignored; their numbers are not results.
- Not done yet: real/controlled captures (need the Windows PC), expert validation, real LLM runs, Ablation 3
  (LLM-only verifier), expert usefulness ratings, repair-cost MAE (no ground-truth costs exist).

## Ablation 3 and figures (2026-12-10)

- Added `backend/automend_research/llm_verifier.py` (LLM-only verifier, same interface/schema as the DEVL;
  failures recorded as `verifier_failure` notes, claims set to INSUFFICIENT_EVIDENCE) and method
  `ABL3_D_llm_verifier` in the runner (verifier LLM calls and latency added to the prediction record).
- Added `figures.py` + `manage.py make_research_figures` (`--static` for architecture, agent workflow, DEVL
  workflow and dataset distribution; `--experiment ID` for confusion matrices, accuracy/macro-F1 with Wilson CIs,
  unsupported-claim charts, latency, CPU/memory overhead, cloud-only vs hybrid fallback). PNG 300 dpi + PDF.
  Figures from mock runs carry a "PIPELINE TEST - NOT RESULTS" watermark and are git-ignored.
- Static figures committed under `research/figures/architecture/` and `research/figures/dataset/`.
- Tests: 97 passed. `requirements-research.txt` now includes matplotlib.
- All four required ablations are now runnable (`research/experiments/ablations_config.yaml`).

## Next task

Phase 5 (needs the researcher): capture controlled and real telemetry on the Windows PC, expert-review
labels, provide a Gemini key (and optionally a local LLM), then run the main comparison and ablations.
Ablation 3 and figure scripts are done.

## Old Phase 3 plan (done)

Phase 3: research-side collectors for missing metrics, rule engine (Method A), deterministic DEVL with
threshold config, hardened provider wrapper (call-time fallback, timeout, retry, provenance, mock provider),
then the four specialist agents and the bounded orchestrator.

## Paper scaffold (2026-12-10)
- Added `research/paper/` (README, outline, manuscript_draft, abstract_draft, methodology_notes, results_notes placeholder, limitations) and `research/literature/` (literature_review.md, literature_matrix.csv, references.bib).
- 12 references, each checked online on 2026-12-10; 9 peer-reviewed, 3 preprints. Some DOIs/pages marked TODO-verify. Papers were located and verified, not read in full: their findings are not summarised.
- Results, Discussion and Conclusion are placeholders awaiting Phase 5. No numbers were written.
- The scaffold is not a manuscript: the researcher and guide must write and approve the final text per the conference AI-use policy.

## Claim-injection verifier evaluation + IEEE B/W paper (2026-12-10)
- New: `claim_injection.py`, `claim_injection_figures.py`, command `run_claim_injection`, 5 tests (102 total pass).
- Run `research/results/claim_injection_20261210T092751Z` (raw claims gzipped): 1,143 scripted claims on 90 synthetic scenarios; verifiers none / citation_check / DEVL; sensor-dropout sweep p=0.1..0.5 x 20 seeds. No LLM calls.
- Key results: unsupported pass rate 100% / 92.0% / 0.0% (DEVL CI 0-0.4%); at p=0.5 DEVL passes 0.8% unsupported and rejects 9.1% supported (citation check 31.8% / 52.0%). Weakness found: false "normal" verified when the fault sensor is dropped (690 sweep cases).
- Validity: scripted claims, synthetic GT shares thresholds with DEVL -> component behaviour only.
- Paper `research/paper/ieee/` rewritten: black and white, TikZ diagrams, results section with the above; end-to-end section still pending.
