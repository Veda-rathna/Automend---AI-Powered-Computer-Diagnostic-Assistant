# Abstract template (authors to rewrite)

> Slots in [brackets] stay empty until Phase 5 results exist. Do not estimate them.

Large language models can explain computer faults in plain language, but they may
state causes that the measured system data do not support. [One sentence on why this
matters for maintenance decisions, in the authors' words.] We present AutoMend, a
framework in which specialist agents for hardware, software, performance and network
analyse only their own telemetry, and a deterministic Diagnostic Evidence Verification
Layer re-checks every claimed fault against 24 explicitly tracked evidence items,
including which sensors were unavailable, before any repair is recommended. The system
may abstain when evidence is insufficient and escalates safety-relevant findings to a
human. We also describe AutoMend-PC, a benchmark format that keeps real, controlled
and synthetic records separate. On [N real/controlled scenarios], AutoMend [result vs
single-LLM baseline, with CI], [result on unsupported claims], and [result vs
LLM-only verifier]. [One honest sentence on the main limitation.]

Keywords (draft): fault diagnosis; large language models; multi-agent systems;
evidence verification; explainable AI; predictive maintenance.
