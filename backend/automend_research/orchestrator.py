"""
Bounded orchestrator and the four comparable methods.

A  rules only                          -> run_method_a
B  one general LLM agent               -> run_method_b
C  specialists + orchestrator, no DEVL -> Orchestrator(verifier=None)
D  specialists + orchestrator + DEVL + evidence-gated recommendations
                                       -> Orchestrator(verifier=DeterministicVerifier())

All methods take the same TelemetrySnapshot and user report and return an
OrchestrationResult with one final label, so they can be scored identically.
"""

from __future__ import annotations

import concurrent.futures as cf
import time
from typing import Dict, List, Optional, Sequence

from .agents import CallBudget, LLMAgent
from .interfaces import (
    AgentContext, AgentRun, AgentRunStatus, EvidenceVerifier, OrchestrationResult, OrchestratorConfig,
)
from .recommendation import RecommendationAgent
from .rules import RuleEngine, RuleSet
from .schemas import (
    FaultLabel, Finding, Severity, TelemetrySnapshot, VerificationAction, VerificationStatus as VS,
)

_SEV_RANK = {Severity.NONE: 0, Severity.LOW: 1, Severity.MEDIUM: 2, Severity.HIGH: 3, Severity.CRITICAL: 4}
_NON_FAULT = {FaultLabel.NORMAL, FaultLabel.INSUFFICIENT_EVIDENCE}

# Category keywords in the user's report that force an agent to run even if none of
# its metrics are available (so it can report "insufficient information").
REPORT_KEYWORDS = {
    "hardware_agent": ("disk", "drive", "ssd", "hdd", "hot", "heat", "temperature", "fan", "gpu", "graphics", "screen"),
    "software_agent": ("crash", "error", "freeze", "app", "program", "process", "blue screen", "bsod"),
    "performance_agent": ("slow", "lag", "hang", "cpu", "memory", "ram", "performance"),
    "network_agent": ("wifi", "wi-fi", "internet", "network", "dns", "connect", "ping", "latency"),
}


def choose_final(findings: List[Finding], snapshot: TelemetrySnapshot, priority: Sequence[FaultLabel],
                 any_success: bool) -> FaultLabel:
    faults = [f for f in findings if f.fault_label not in _NON_FAULT]
    if faults:
        def key(f: Finding):
            avail = sum(1 for c in f.claims for i in c.evidence_ids
                        if snapshot.by_id(i) is not None and snapshot.by_id(i).available)
            prio = -priority.index(f.fault_label) if f.fault_label in priority else -len(priority)
            return (_SEV_RANK[f.severity], avail, prio)
        return max(faults, key=key).fault_label
    if any(f.fault_label == FaultLabel.NORMAL for f in findings) or (any_success and not findings):
        return FaultLabel.NORMAL
    return FaultLabel.INSUFFICIENT_EVIDENCE


class Orchestrator:
    def __init__(self, agents: Sequence[LLMAgent], config: Optional[OrchestratorConfig] = None,
                 verifier: Optional[EvidenceVerifier] = None,
                 recommender: Optional[RecommendationAgent] = None, rules: Optional[RuleSet] = None,
                 method: Optional[str] = None):
        self.agents = list(agents)
        self.config = config or OrchestratorConfig()
        self.config.verification_enabled = verifier is not None
        self.verifier = verifier
        self.recommender = recommender or RecommendationAgent()
        self.rules = rules or RuleSet()
        self.method = method or ("D_automend" if verifier else "C_multi_agent")
        self._pool = cf.ThreadPoolExecutor(max_workers=max(1, len(self.agents)), thread_name_prefix="agent")

    def select(self, ctx: AgentContext) -> List[LLMAgent]:
        report = (ctx.user_report or "").lower()
        chosen = []
        for a in self.agents:
            has_metric = any(ctx.snapshot.is_available(m) for m in a.relevant_metrics)
            mentioned = any(k in report for k in REPORT_KEYWORDS.get(a.name, ()))
            if has_metric or mentioned:
                chosen.append(a)
        return chosen

    def _run_agent(self, agent: LLMAgent, ctx: AgentContext, budget: CallBudget) -> AgentRun:
        t0 = time.perf_counter()
        fut = self._pool.submit(agent.diagnose, ctx, budget)
        try:
            return fut.result(timeout=self.config.agent_timeout_s)
        except cf.TimeoutError:
            # The worker thread cannot be killed; its late result is discarded.
            return AgentRun(agent.name, AgentRunStatus.TIMEOUT,
                            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
                            error=f"agent exceeded {self.config.agent_timeout_s}s")

    def run(self, snapshot: TelemetrySnapshot, scenario_id: str, user_report: str = "") -> OrchestrationResult:
        t0 = time.perf_counter()
        ctx = AgentContext(scenario_id, snapshot, user_report, self.config.agent_timeout_s)
        selected = self.select(ctx)
        budget = CallBudget(self.config.max_llm_calls_per_scenario)
        runs: List[AgentRun] = []
        if self.config.run_agents_in_parallel:
            futs = {a.name: self._pool.submit(self._run_agent, a, ctx, budget) for a in selected}
            runs = [futs[a.name].result() for a in selected]
        else:
            runs = [self._run_agent(a, ctx, budget) for a in selected]
        runs += [AgentRun(a.name, AgentRunStatus.SKIPPED, error="not selected: no relevant evidence or report keyword")
                 for a in self.agents if a not in selected]

        findings = [f for r in runs if r.status == AgentRunStatus.OK for f in r.findings]
        any_success = any(r.status == AgentRunStatus.OK for r in runs)
        fault_labels = sorted({f.fault_label.value for f in findings if f.fault_label not in _NON_FAULT})
        conflicts = [{"type": "multiple_fault_labels", "labels": fault_labels}] if len(fault_labels) > 1 else []

        res = OrchestrationResult(scenario_id, [a.name for a in selected], runs, findings, conflicts=conflicts,
                                  method=self.method)
        if self.verifier is None:
            res.final_label = choose_final(findings, snapshot, self.rules.priority, any_success).value
            res.recommendations = [self.recommender.recommend(f).to_dict() for f in findings
                                   if f.fault_label not in _NON_FAULT]
        else:
            res.verification = [self.verifier.verify(f, snapshot) for f in findings]
            accepted = [f for f, v in zip(findings, res.verification)
                        if v.overall_status in (VS.VERIFIED, VS.PARTIALLY_VERIFIED, VS.HUMAN_REVIEW_REQUIRED)]
            insufficient = [f for f, v in zip(findings, res.verification)
                            if v.overall_status == VS.INSUFFICIENT_EVIDENCE and f.fault_label not in _NON_FAULT]
            if any(f.fault_label not in _NON_FAULT for f in accepted):
                res.final_label = choose_final(accepted, snapshot, self.rules.priority, True).value
            elif insufficient:
                res.final_label = FaultLabel.INSUFFICIENT_EVIDENCE.value
                res.notes.append("Fault hypotheses exist but required evidence is unavailable.")
            else:
                normal, missing = self.rules.is_normal(snapshot)
                res.final_label = (FaultLabel.NORMAL if normal else FaultLabel.INSUFFICIENT_EVIDENCE).value
                rejected = sum(1 for v in res.verification if v.action == VerificationAction.REJECT)
                if rejected:
                    res.notes.append(f"{rejected} finding(s) rejected by the DEVL.")
            res.recommendations = [self.recommender.recommend(f, v).to_dict()
                                   for f, v in zip(findings, res.verification) if f.fault_label not in _NON_FAULT]
        sev = [f.severity for f in findings if f.fault_label.value == res.final_label]
        res.final_severity = max(sev, key=_SEV_RANK.get).value if sev else Severity.NONE.value
        res.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        return res


def run_method_a(engine: RuleEngine, snapshot: TelemetrySnapshot, scenario_id: str,
                 recommender: Optional[RecommendationAgent] = None) -> OrchestrationResult:
    t0 = time.perf_counter()
    findings = engine.diagnose(snapshot, scenario_id)
    rec = recommender or RecommendationAgent()
    run = AgentRun("rule_engine", AgentRunStatus.OK, findings, provider="rule_engine", model=engine.rules.version)
    final = engine.primary_label(findings)
    res = OrchestrationResult(scenario_id, ["rule_engine"], [run], findings, final_label=final.value,
                              method=engine.method_name,
                              recommendations=[rec.recommend(f).to_dict() for f in findings
                                               if f.fault_label not in _NON_FAULT])
    sev = [f.severity for f in findings if f.fault_label == final]
    res.final_severity = max(sev, key=_SEV_RANK.get).value if sev else Severity.NONE.value
    res.latency_ms = run.latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    return res


def run_method_b(agent: LLMAgent, snapshot: TelemetrySnapshot, scenario_id: str, user_report: str = "",
                 rules: Optional[RuleSet] = None, recommender: Optional[RecommendationAgent] = None,
                 timeout_s: float = 120.0) -> OrchestrationResult:
    orch = Orchestrator([agent], OrchestratorConfig(agent_timeout_s=timeout_s, max_llm_calls_per_scenario=1),
                        None, recommender, rules, method="B_single_llm")
    return orch.run(snapshot, scenario_id, user_report)
