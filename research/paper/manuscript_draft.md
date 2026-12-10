# AutoMend: An Explainable Multi-Agent AI Framework for Evidence-Grounded Computer Fault Diagnosis and Intelligent Maintenance Decision Support

> **AUTHORSHIP AND AI-USE NOTICE (remove only when the authors have rewritten the text).**
> This file is a *working scaffold* produced with an AI assistant (Claude) from the
> project's code and research documents. It is **not** a manuscript and must not be
> submitted as human-authored writing. The researcher and the faculty guide must
> write, check and approve the final manuscript themselves, following the target
> conference's author guidelines and its AI-use disclosure policy.
>
> **Evidence status (2026-12-10):** no experiment on real or controlled data has been
> run. The only benchmark is 90 synthetic scenarios whose labels share thresholds with
> the rule engine, so any score on it is not evidence of diagnostic accuracy. Every
> place that needs experimental evidence is marked **[NEEDS EVIDENCE: Phase 5]**.
> Do not fill those places with estimates.
>
> Citations use keys from `research/literature/references.bib`. Only verified entries
> are there. Where a statement needs a source that is not yet in the .bib it is marked
> **[CITATION NEEDED]**.

Target length: 12 pages (conference format to be confirmed by the authors).
Authors: *to be added by the researcher and guide.*

---

## Abstract (draft, ~200 words; see `abstract_draft.md`)

*Kept in a separate file so results can be inserted only after Phase 5.*

---

## 1. Introduction  (~1.25 pages)

**1.1 Problem.** End users and small repair shops diagnose PC faults from symptoms and
a few readings (CPU, memory, disk, temperature, network). Large language models (LLMs)
can turn such readings into readable explanations, but they can state causes that the
measurements do not support [ji2023hallucination]. In maintenance this matters: an
unsupported "your SSD is failing" can lead to an unnecessary part replacement.

**1.2 Gap (to be written after the literature review is complete).** LLM-based root
cause analysis has been studied for cloud incidents [ahmed2023rca; chen2024rcacopilot],
and LLM self-verification and hallucination detection are active topics
[manakul2023selfcheckgpt; dhuliawala2024cove]. Whether these ideas carry over to
single-machine PC diagnosis with incomplete sensor data is **[to be argued from a
systematic search, see `literature_review.md`]**. Do **not** claim AutoMend is the
first such framework.

**1.3 Approach.** AutoMend splits diagnosis across specialist agents (hardware,
software, performance, network), each limited to its own telemetry, and passes every
finding through a deterministic Diagnostic Evidence Verification Layer (DEVL) that
re-checks each claim against the measured values before any recommendation is made.
Missing sensors are recorded explicitly; the system may abstain
(`insufficient_evidence`) rather than guess.

**1.4 Research questions** (proposed by the scaffold to match the planned methods; authors to confirm or rewrite):
- RQ1: Does multi-agent decomposition change diagnostic accuracy versus a single LLM?
- RQ2: Does deterministic evidence verification reduce unsupported claims, and at what
  cost in false rejections and coverage?
- RQ3: How does a deterministic verifier compare with an LLM-only verifier?
- RQ4: What do a local-LLM fallback and missing sensors do to reliability and latency?

**1.5 Contributions** (state only what the code and tests show; results-based
contributions wait for Phase 5):
1. An evidence schema (24 evidence items, EV001–EV024, each with an availability
   flag) and a closed label set of 10 fault classes plus an abstention label.
2. A deterministic, versioned DEVL with ten rules (R1–R10) and six verification
   statuses.
3. A bounded multi-agent protocol (one round, call budget, per-agent timeout, all
   failures logged) with provider fallback.
4. The AutoMend-PC benchmark format, with real, controlled and synthetic data kept
   separate and provenance recorded per record.
5. An open, tested experiment harness for four methods and four ablations.
   **[NEEDS EVIDENCE: Phase 5]** for any contribution about measured benefit.

---

## 2. Related Work  (~1.25 pages)

*Write each paragraph only after reading the papers. The citations below are verified
to exist; what each paper found must come from the authors' own reading.*

**2.1 LLM agents and multi-agent systems.** Reasoning-and-acting agents
[yao2023react]; multi-agent conversation frameworks [wu2023autogen, preprint]; agent
surveys [xi2023agentsurvey, preprint]; multi-agent debate for factuality
[du2024debate]. Point to make: AutoMend uses a fixed, bounded protocol without
agent-to-agent debate, for reproducibility and cost control.

**2.2 Hallucination and verification of LLM output.** Survey [ji2023hallucination];
sampling-based detection [manakul2023selfcheckgpt]; self-verification
[dhuliawala2024cove]. Point to make: these check text against the model itself; the
DEVL checks claims against measured telemetry with explicit rules. [CITATION NEEDED:
rule-based / evidence-attribution verifiers.]

**2.3 LLMs for IT operations and root-cause analysis.** [ahmed2023rca;
chen2024rcacopilot]. [CITATION NEEDED: AIOps survey; end-user troubleshooting.]

**2.4 Hardware failure prediction and predictive maintenance.** SMART-based disk
replacement prediction [botezatu2016disk]; ML for predictive maintenance review
[carvalho2019pdm]. Point to make: these predict failure from long histories;
AutoMend works from a single snapshot and therefore may only claim *suspected* faults
(rule R10).

**2.5 Explainability.** [doshivelez2017interpretable, preprint]. [CITATION NEEDED:
decision-support and abstention literature.]

---

## 3. System Architecture  (~1.5 pages)

**Figure 1:** `research/figures/architecture/system_architecture.pdf`.

1. **Telemetry collection.** Collectors read psutil, GPUtil, WMI and optional
   LibreHardwareMonitor sensors, then a telemetry adapter maps them to the
   `TelemetrySnapshot` schema v1.0. Each of EV001–EV024 carries a value, a unit, a
   source and `available: true/false`. Missing values are never filled in.
2. **Specialist agents.** Four agents, each given only its own metrics (Table 1 in
   `system_architecture.md` §4). Each returns a JSON `Finding` (label, severity,
   finding type, cited evidence IDs, explanation). Invalid JSON is logged as
   `INVALID_OUTPUT`, not repaired.
3. **Orchestrator** (Figure 2: `agent_coordination_workflow.pdf`). Selects agents by
   available metrics and user-report keywords, runs them once each, ranks abnormal
   findings by severity then by number of available cited items, and records conflicts.
4. **DEVL** (Figure 3: `devl_workflow.pdf`). See §4.
5. **Recommendation agent.** Uses only accepted or qualified findings; dangerous
   commands are never auto-executed (`safety.py`); price data is flagged unverified.
6. **Providers.** Gemini (cloud) with fallback to a local llama.cpp server at call time;
   timeouts, bounded retries, secret redaction.

Implementation note for the paper: plain-Python agents, not AutoGen (author decision,
2026-12-10).

---

## 4. Diagnostic Evidence Verification Layer  (~1.5 pages)

Write from `research/methodology/system_architecture.md` §6. Content to include:
- Per-claim checks: existence, availability, relevance, required evidence, support
  predicates, contradiction predicates, physical-fault guard (utilisation alone never
  establishes physical failure), single-snapshot limit (R10: at most a *suspected*
  fault).
- Status table: VERIFIED, PARTIALLY_VERIFIED, UNSUPPORTED, CONTRADICTED,
  INSUFFICIENT_EVIDENCE, HUMAN_REVIEW_REQUIRED, and the action map (accept, qualify,
  reject, escalate).
- The worked example (CPU 95 %, RAM 91 %, SMART OK, claim "storage failing" →
  CONTRADICTED).
- Thresholds `thresholds-1.0` are **provisional engineering defaults**; say so in the
  paper and list the source of each once found. [CITATION NEEDED per threshold]
- Uncertainty is ordinal (low/medium/high), not a probability.

---

## 5. Benchmark: AutoMend-PC  (~1 page)

- Three strictly separated sources: **real** (user machines, consented),
  **controlled** (bounded stress tests via `capture_telemetry`), **synthetic**
  (`synth-1.0`, seed 20261210).
- Current version v0.1.0: **90 synthetic records only**, 9 per class over 10 classes
  (checked against the JSONL file on 2026-12-10), grouped stratified split 30/30/30 (seed 7).
  Figure 4: `research/figures/dataset/class_distribution_v0.1.0.pdf`.
- **Validity threat that must be stated:** synthetic labels use the same cut-offs as
  the rule engine, so Method A is correct on them by construction.
- Real and controlled records and expert labels: **[NEEDS EVIDENCE: Phase 5]**.
  Report inter-annotator agreement once labels exist.

---

## 6. Experimental Setup  (~1 page)

- **Methods.** A: rule engine. B: single LLM over all metrics. C: specialist agents
  without verification (Ablation 1). D: AutoMend (agents + deterministic DEVL;
  Ablation 2 = D vs C).
- **Ablations.** ABL3: D with an LLM-only verifier (`devl-llm-1.0`). ABL4: hybrid
  cloud + local fallback vs cloud only. Sensor-removal ablation: **[describe once
  run]**.
- **Metrics.** From `backend/automend_research/metrics.py` `METRIC_DEFINITIONS`:
  accuracy, per-class precision/recall, macro and weighted F1, coverage, evidence
  grounding rate, unsupported output rate, unsupported-claim rejection rate, false
  rejection rate, verification coverage, human escalation rate, severity accuracy,
  unnecessary replacement rate, success rate, latency. Repair-cost MAE is **not
  computable** (no ground-truth costs) and must be reported as such.
- **Statistics.** Wilson 95 % CI for accuracy; paired bootstrap CIs (2,000 seeded
  resamples) for accuracy and macro-F1 differences; exact McNemar on paired correctness;
  Wilcoxon signed-rank on paired latency with rank-biserial effect size; unadjusted
  p-values, labelled exploratory when n < 30 or discordant pairs < 10. Final comparisons
  use the held-out test split only. [CITATION
  NEEDED for each test.]
- **Models and hardware.** Model names, versions, temperatures, dates of API calls,
  machine specs: **[NEEDS EVIDENCE: Phase 5 run logs]**.

---

## 7. Results  (~2 pages)

> **PLACEHOLDER. NO RESULTS EXIST YET.** Fill only from files in `research/results/`
> produced by `run_research_experiment` on real/controlled data. Each number must
> quote its run ID. Mock-provider runs (`pipeline_test_*`) must never be reported.

- 7.1 Overall diagnostic performance (Table 2: A–D, accuracy, macro-F1, coverage,
  with 95 % CIs). **[NEEDS EVIDENCE: Phase 5]**
- 7.2 Evidence grounding and unsupported claims (RQ2). **[NEEDS EVIDENCE: Phase 5]**
- 7.3 Deterministic vs LLM verifier (RQ3, ABL3). **[NEEDS EVIDENCE: Phase 5]**
- 7.4 Reliability, fallback and latency (RQ4, ABL4). **[NEEDS EVIDENCE: Phase 5]**
- 7.5 Per-class analysis and confusion matrices. **[NEEDS EVIDENCE: Phase 5]**
- 7.6 Synthetic-only sanity results, clearly labelled as such, if included at all.

---

## 8. Discussion  (~1 page)

> **PLACEHOLDER.** Write only after §7 exists. Discuss what the measured results do
> and do not show, including any case where verification hurt coverage or accuracy.

---

## 9. Limitations and Threats to Validity  (~0.75 page)

See `limitations.md`; it is written from facts already established in the code and
audit and can be adapted now.

---

## 10. Ethics, Safety and Privacy  (~0.25 page)

- No repair command is auto-executed; risky actions need human confirmation.
- Telemetry from real users requires consent; record what is collected
  (`DATA_PROVENANCE.md`). Process names may be personal data; anonymise before release.
- The original repository had an exposed API key in its public history; it has been
  reported for revocation. The paper should not mention key values.

---

## 11. Conclusion and Future Work  (~0.5 page)

> **PLACEHOLDER** for conclusions. Future-work items that do not depend on results:
> multi-snapshot (temporal) evidence to move beyond suspected faults; sourced
> thresholds; larger real benchmark with multiple annotators; user study of explanation
> usefulness.

---

## References

Generate from `research/literature/references.bib`. Resolve all `TODO-verify` fields
first. Do not add a reference that has not been checked against its source.
