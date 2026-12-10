# AutoMend Repository Audit (Phase 1)

- Audit date: 2026-12-10
- Audited commit: `0065bab` (main, "Merge pull request #2 from Veda-rathna/PC-Compatibility-Checker", 2026-07-13)
- Auditor environment: Linux container, Python 3.13, dependencies from `backend/requirements.txt` (excluding the Windows-only `wmi` package)
- Scope: whole repository (103 files, ~8,000 lines of backend Python, React frontend). No source code was changed during this audit.

Status vocabulary used in this document:

- **Verified working**: executed during this audit and behaved as described.
- **Present, unverified**: code exists but could not be executed here (Windows-only, needs API key, needs local LLM server, or frontend not built).
- **Stub / misleading**: code exists but does not do what its name or the README says.
- **Missing**: no implementation found.

---

## 1. Existing implementation overview

AutoMend is a Django 4.2 + DRF backend with a React 19 (Create React App) frontend. The user describes a PC problem in a chat UI; the backend collects telemetry from the machine *the Django server runs on* (psutil, optional WMI, optional LibreHardwareMonitor/NVML), builds one large prompt, sends it to a single LLM (Gemini, else a local llama.cpp server), and returns free-text Markdown. If no LLM is reachable it returns a template-based "Offline Mock" analysis. A keyword-based repair-cost range (INR) is appended to the answer.

Side features: conversation history (SQLite), hardware fingerprint ("hardware hash") generation/comparison, nearby service centres (49-row CSV, Chennai-focused), and a PC upgrade compatibility checker.

There is an `autogen_integration` package, but in the current code path it is **not used for diagnosis**: MCP task execution is hard-disabled in `/api/predict/` (`execute_mcp = False`), AutoGen itself is not installed (commented out in `requirements.txt`), and the "AutoGen" execution branch returns placeholder success records without parsing any agent output.

## 2. Current architecture

```
React chat UI (frontend/src/components/DiagnosticChat.js)
        │  POST /api/predict/ {input_text, telemetry_data?}
        ▼
pc_diagnostic/views.py::predict
   ├── HardwareMonitor.get_system_health(input_text)   # telemetry of the SERVER host
   │      keyword → issue type → extra collectors
   ├── one prompt = big system prompt + telemetry JSON (summarised if >20 KB)
   ├── llm.factory.get_llm_provider()  → GeminiProvider | LocalLlamaProvider
   │      (fallback happens at *initialisation*, not on call failure)
   ├── on any provider exception → generate_mock_analysis()  (template text)
   ├── parse <MCP_TASKS> JSON from LLM text → is_hardware_issue
   └── estimate_repair_cost() keyword table → appended to text
        ▼
Free-text Markdown response (+ telemetry_summary, provider name)

autogen_integration/ (only reachable via /api/mcp/execute/, not from predict)
   MCPTaskParser (regex) → categorize by keywords → SystemDiagnostics /
   EventLogAnalyzer / SystemFileChecker run directly
   DiagnosticAgentFactory: UserProxy, Coordinator, SystemAgent, SecurityAgent
   (requires pyautogen; not installed)
```

Database: SQLite (`backend/db.sqlite3`, committed to git). PostgreSQL is **not** configured. Models: `Conversation`, `Message`, `ConversationMetadata`.

## 3. Working features (verified in this audit)

| Feature | Evidence |
|---|---|
| Django project boots, system check passes, no pending migrations | `manage.py check` → 0 issues; `makemigrations --check` → no changes |
| `/api/predict/` end-to-end with offline fallback | Django test client, LLM unreachable → HTTP 200, `ai_provider: "Offline Mock Engine"`, ~0.24 s |
| Local LLaMA → offline fallback on connection failure | Same probe; connection-refused error caught and mock used |
| psutil telemetry (CPU %, per-core %, frequency, RAM, swap, partitions, net I/O counters, top processes) | Executed on Linux via `test_autogen_integration.py` and the probe |
| MCP task parser + keyword categorisation | `test_autogen_integration.py` parser test |
| Direct (non-agent) tool execution for memory checks | Same script; memory check returned an analysis |
| `/api/mcp/status/` endpoint responds | HTTP 200 |

## 4. Partially implemented / misleading features

| Feature | Finding |
|---|---|
| **Multi-agent diagnosis** | README lists Hardware/OS/Network/Software specialists. Code defines only Coordinator, SystemAgent, SecurityAgent, UserProxy. AutoGen is not installed. `_execute_with_autogen` marks every task `success: True, "Executed via AutoGen agents"` without reading agent output. Diagnosis itself is a **single LLM call**. |
| `/api/mcp/status/` | Advertises `execution_modes: ["direct", "autogen"]` even when AutoGen is unavailable. |
| Provider fallback chain | Fallback from Gemini to local happens only when Gemini *fails to initialise* (e.g., missing key). A Gemini *runtime* error (quota, timeout) goes straight to the offline mock, skipping the local LLM. No retry, no backoff, no rate-limit handling, no structured output. |
| Gemini provider | Uses deprecated `google-generativeai` (library prints a deprecation warning; Google recommends `google-genai`). Token usage hard-coded to 0, so cost/token metrics cannot currently be measured. No request timeout. |
| Local LLaMA provider | 600 s timeout, `verify=False` (TLS verification disabled). |
| Temperature telemetry | Base telemetry never records CPU temperature. The offline path checks `cpu.temperature > 85`, which is therefore always false. Temperature only exists via WMI `MSAcpi_ThermalZoneTemperature` (direct tools, Windows, often unavailable) or LibreHardwareMonitor (optional DLL, not installed). |
| Advanced telemetry init message | Prints "✅ Advanced telemetry initialized" even when both pythonnet and pynvml are missing (observed). |
| Per-process CPU | `get_top_processes` reads `cpu_percent` on the first `process_iter` pass with no interval; psutil documents this as returning 0.0, so the "top CPU processes" sent to the LLM are not meaningful (found in Phase 2). |
| Storage health | Only WMI `Win32_DiskDrive.Status`. No SMART attributes, no disk I/O counters/latency. |
| Network diagnosis | Byte/packet/error counters and a connection list only. No latency, packet-loss, DNS or connectivity tests. |
| Hardware vs software classification | Parsed from an `<MCP_TASKS>` JSON block inside free text; silently defaults to "software" if parsing fails. Offline path uses user-text keywords only (e.g., "clicking" ⇒ hardware). |
| Repair-cost estimation | First-match keyword table in `views.py` with hard-coded INR ranges, no source or date for prices, and `confidence: "medium"` is a constant. |
| `/api/diagnose/` | Returns one of five random canned sentences. Not a diagnosis. |
| Event logs / SFC / DISM tools | Windows-only (`shell=True` PowerShell/`wevtutil`). Unverified here; on Linux, event-log task reported as failed. Commands are read-only (`sfc /verifyonly`, `DISM /CheckHealth`). |

**Observed example of the core research problem.** With injected telemetry CPU 95 %, RAM 91 %, no disk-health evidence, and the user text "storage failing, disk clicking", the offline path returned `is_hardware_issue: true` and a storage replacement estimate of 4,000–18,000 INR. The conclusion came from user keywords, not telemetry. This is exactly the unsupported-conclusion case the proposed Diagnostic Evidence Verification Layer (DEVL) must catch, and it is a useful motivating example (it is a single probe, not an experimental result).

## 5. Missing features (relative to the research plan)

- Structured, versioned telemetry schema and evidence IDs.
- Structured finding schema (claims → evidence references) and output validation.
- Specialised Hardware / Software / Performance / Network diagnostic agents with defined interfaces.
- Bounded orchestrator (timeouts, failure handling, contradiction resolution).
- Diagnostic Evidence Verification Layer (none exists).
- Recommendation agent with documented, dated reference-price dataset.
- Rule-based baseline as a first-class method (only the offline template exists).
- Experiment runner, four comparable methods (A–D), ablations.
- Benchmark dataset, provenance tracking, splits.
- Metrics, statistical analysis, figure generation.
- Real automated tests: there is **no** pytest/Django test suite. The `backend/test_*.py` files are manual scripts that call `localhost:8000` or real APIs; `manage.py test` currently **fails** with an import error because `test_gemini_direct.py` runs network code at import time. `frontend/src/App.test.js` is the CRA default.
- Reproducibility metadata (commit hash, seeds, prompt versions) on any output.
- Structured logging (code uses `print` with emoji throughout).

## 6. Technical debt

- `pc_diagnostic/views.py` is 1,313 lines mixing prompt text, cost tables, service-centre search, compatibility checking and fallback logic.
- Duplicate response-building code for LLM and offline paths.
- Unused/legacy constants (`LLM_API_BASE`, `LLM_MODEL_ID` in views.py), empty `streaming_views.py`, `App_with_predict.js` alongside `App.js`.
- `ai_diagnostic` app has models and conversation views, while the main diagnostic views live in the project package `pc_diagnostic`.
- Telemetry is collected on the backend host. For a deployed server this diagnoses the server, not the user's PC. For research this is acceptable (single-machine prototype) but must be stated as a limitation.
- `db.sqlite3` is tracked in git despite `.gitignore` (contains 1 conversation, 2 messages).
- `autogen_integration/config/llm_config.json` contains a stale ngrok URL and a placeholder OpenAI config unrelated to the Gemini/local providers actually used.
- `test_llm_connection.py` hard-codes a trycloudflare URL.

## 7. Dependency and compatibility risks

| Item | Risk |
|---|---|
| `google-generativeai` (resolved 0.8.6) | Deprecated by Google. Migrating to `google-genai` changes the API; should be done behind the provider interface only. |
| `pyautogen==0.2.18` (commented out) | AutoGen has since split into AG2 (`autogen`/`ag2`) and Microsoft AutoGen 0.4+ (`autogen-agentchat`) with incompatible APIs. Re-enabling 0.2.18 pins an old line. Decision needed (see §10). |
| `wmi`, `pythonnet`, PowerShell, `wevtutil`, `sfc`, `DISM` | Windows-only. Experiments that need real hardware telemetry must run on Windows; unit tests must mock these. |
| Django 4.2.7 | LTS line, but 4.2.7 is an old patch release with published security fixes since. Patch upgrade within 4.2.x is low risk. |
| `requests==2.31.0`, `cryptography==41.0.7` | Old pins with later security releases. |
| Python 3.13 | Installs and runs in this audit; README recommends 3.11. |
| React 19 + react-scripts 5 (CRA) | CRA is unmaintained; frontend not built in this audit. Research work does not need frontend changes. |

## 8. Security concerns

1. **Exposed API key in public git history (high).** A string matching a Google API key format was added in commit `de10323` (2026-01-05) in four Markdown files (`FALLBACK_ORDER_VISUAL.md`, `GEMINI_INTEGRATION_GUIDE.md`, `INTEGRATION_COMPLETE.md`, `backend/FALLBACK_ORDER_FIX.md`) and removed in `3f6d226` (2026-01-07). The repository is public, so the key must be treated as compromised and **revoked/rotated in Google AI Studio**. Deleting files does not remove it from history. (The key value is intentionally not reproduced here.)
2. Hard-coded Django `SECRET_KEY`, `DEBUG = True`.
3. All endpoints `AllowAny`, no authentication; conversation delete/update endpoints are open.
4. `upload_file` writes to `media/uploads/<client-supplied filename>` without sanitising the name (path-traversal risk) and without size/type limits.
5. Telemetry sent to the cloud LLM includes user text, process names, and (for network issues) local/remote connection addresses. No minimisation or redaction.
6. No prompt-injection defence: user text and process names are concatenated into the prompt.
7. `test_gemini_direct.py` prints the first 20 characters of the API key.
8. TLS verification disabled for local LLM calls.
9. If AutoGen were installed, `UserProxyAgent` is configured with `code_execution_config` (`use_docker: False`), which would let LLM-generated code run on the host. Must be disabled before any agent work.
10. Positive: diagnostic tools only run read-only checks; no automatic repair commands were found.

## 9. Reusable components

- `pc_diagnostic/llm/` provider interface (`LLMProvider.complete`, factory) — keep, extend with timeouts, retries, call-time fallback, provenance.
- `HardwareMonitor` collectors (psutil, WMI, display, storage, USB) — wrap into a structured telemetry schema rather than rewrite.
- `AdvancedTelemetry` (LibreHardwareMonitor/NVML) — keep as optional source; record availability explicitly.
- `autogen_integration/tools/*` read-only diagnostic tools and their thresholds — reusable as evidence collectors and as the starting point of the rule-based baseline.
- `MCPTaskParser` — reusable for legacy compatibility only; new agents should use a validated JSON schema.
- `estimate_repair_cost` table — reusable as a *starting* reference-price dataset once each range is sourced and dated.
- Existing system prompt hardware/software indicator rules — useful input for Method B prompt and for rule thresholds.
- Conversation models — unchanged; research code should not depend on them.

## 10. Recommended implementation order

1. **Security first (small):** rotate the leaked key (owner action); stop printing key prefixes; add the research directory and `.gitignore` entries for experiment outputs that may contain telemetry.
2. **Test harness:** add pytest + pytest-django config so `pytest` runs only real unit tests; make the existing manual scripts non-collectable. Without this, nothing later can be "verified".
3. **Phase 2 schemas** in a new, separate package (proposed `backend/automend_research/`), so production views are untouched:
   telemetry snapshot schema with evidence IDs and per-metric availability; finding/claim schema (versioned); verification result schema.
4. **Rule-based baseline (Method A)** on that schema — deterministic, testable, needs no API.
5. **DEVL (deterministic)** with full unit tests on hand-built cases (including the "storage failing with CPU/RAM saturation" case).
6. **Provider layer hardening:** call-time fallback, timeout, bounded retry, recorded provider per result, token usage where the API exposes it, mock provider for tests.
7. **Agents + bounded orchestrator** (Methods B, C, D). Recommendation: implement agents as plain Python classes calling the provider interface with structured JSON output, and keep AutoGen optional. This avoids the AutoGen 0.2 vs AG2 vs 0.4 split, keeps runs deterministic and bounded, and keeps the multi-agent comparison fair. If the paper must say "AutoGen", a thin AutoGen adapter can be added later. **This is a decision for the researcher.**
8. Dataset (synthetic rules first, then controlled stress tests and real captures on the Windows machine), experiment runner, metrics, statistics, figures.

## Implementation matrix

| Component | Current Status | Evidence | Required Action |
|---|---|---|---|
| Telemetry collection | Partially working | psutil collectors ran on Linux; WMI/LHM/NVML unverified (Windows/optional) | Wrap in versioned schema with evidence IDs, availability flags, provenance; add disk I/O, network latency/DNS where collectable |
| Hardware diagnosis | Stub / prompt-only | Single LLM prompt rules; offline path keyword-only; no temperature in base telemetry | Implement Hardware agent + deterministic rules; never infer failure from utilisation |
| Software diagnosis | Prompt-only | Same single prompt; event-log tool Windows-only, unverified | Implement Software agent using processes/event-log evidence |
| Multi-agent coordination | Not functional | AutoGen not installed; agent branch returns placeholder successes; diagnosis is one LLM call | Implement bounded orchestrator + 4 specialist agents + recommendation agent |
| Evidence verification | Missing | No code | Implement DEVL (deterministic first) |
| Local LLM fallback | Partially working | Init-time fallback only; runtime Gemini errors skip local; verified local→offline on connection refusal | Call-time fallback chain with logging, timeouts, retries, provenance |
| Diagnostic dataset | Missing | No dataset files | Build AutoMend-PC Diagnostic Benchmark with provenance |
| Baseline models | Missing | Only offline template text | Implement Methods A, B, C |
| Evaluation pipeline | Missing | No code | Implement experiment runner + result storage |
| Statistical analysis | Missing | No code | Implement metrics, CIs, McNemar, Wilcoxon, effect sizes |
| Automated tests | Missing (broken) | `manage.py test` fails on import; scripts need live server/APIs | Add pytest suite with mocked providers |
| Recommendation / cost | Partially working | Keyword table, undocumented prices | Sourced, dated reference-price dataset; evidence-gated replacement advice |

## Commands used in this audit

```bash
python -m venv venv && pip install -r backend/requirements.txt   # minus wmi on Linux
cd backend && python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test                 # fails: ImportError in test_gemini_direct
cd .. && python test_autogen_integration.py
# plus a Django test-client probe of /api/predict/, /api/diagnose/, /api/mcp/status/
# with LLAMA_API_BASE pointed at a closed port (no cloud calls were made)
```

No Gemini or other cloud API calls were made during this audit.
