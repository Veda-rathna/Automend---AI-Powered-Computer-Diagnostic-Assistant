import time

from automend_research.agents import make_single_llm, make_specialists
from automend_research.devl import DeterministicVerifier
from automend_research.interfaces import AgentRunStatus, OrchestratorConfig
from automend_research.orchestrator import Orchestrator, run_method_b
from automend_research.providers import MockLLMProvider, ProviderSpec, ResilientLLM
from .conftest import finding_json, llm_output, make_snapshot

S = make_snapshot(cpu__utilization_percent=95, memory__utilization_percent=91, storage__device_status="OK")
HW_WRONG = llm_output(finding_json("storage_health_warning", "storage", ["EV001"]))
PERF_OK = llm_output(finding_json("cpu_saturation", "cpu", ["EV001"], "observed_abnormality", "medium"),
                     finding_json("memory_pressure", "memory", ["EV004"], "observed_abnormality", "medium"))
NORMAL = llm_output(finding_json("normal", "none", [], "normal", "none"))


def routed(prompt):
    if "hardware_agent" in prompt:
        return HW_WRONG
    if "performance_agent" in prompt:
        return PERF_OK
    return NORMAL


def make_llm(resp=routed, delay=0.0):
    m = MockLLMProvider([resp], delay_s=delay)
    return ResilientLLM([ProviderSpec("mock", lambda: m, "mock")], max_retries=0, sleep=lambda s: None)


def test_method_c_trusts_unsupported_hardware_claim():
    res = Orchestrator(make_specialists(make_llm(), "C_multi_agent")).run(S, "AM001")
    assert res.method == "C_multi_agent" and res.final_label == "storage_health_warning"
    assert res.conflicts and res.verification == []
    assert {r.agent_name: r.status for r in res.agent_runs}["network_agent"] is AgentRunStatus.SKIPPED


def test_method_d_rejects_it_and_keeps_supported_findings():
    res = Orchestrator(make_specialists(make_llm(), "D_automend"), verifier=DeterministicVerifier()).run(S, "AM001")
    assert res.method == "D_automend" and res.final_label in ("memory_pressure", "cpu_saturation")
    hw = next(v for v in res.verification if v.original_finding["agent_name"] == "hardware_agent")
    assert hw.overall_status.value == "UNSUPPORTED"
    rec = next(r for r in res.recommendations if r["fault_label"] == "storage_health_warning")
    assert rec["repair_or_replacement_considered"] is False and rec["cost_estimate"] is None


def test_agent_timeout_is_recorded_and_others_continue():
    cfg = OrchestratorConfig(agent_timeout_s=0.2)
    slow = make_specialists(make_llm(delay=0.5), "C_multi_agent")
    t0 = time.perf_counter()
    res = Orchestrator(slow, cfg).run(S, "AM1")
    statuses = [r.status for r in res.agent_runs if r.status is not AgentRunStatus.SKIPPED]
    assert statuses and all(s is AgentRunStatus.TIMEOUT for s in statuses)
    assert res.final_label == "insufficient_evidence"
    assert time.perf_counter() - t0 < 0.2 * len(statuses) + 0.5


def test_agent_failure_does_not_crash_orchestration():
    def boom(prompt):
        if "performance_agent" in prompt:
            raise ValueError("unexpected provider bug")
        return NORMAL
    agents = make_specialists(make_llm(boom), "C_multi_agent", fallback_to_rules=False)
    res = Orchestrator(agents).run(S, "AM1")
    perf = next(r for r in res.agent_runs if r.agent_name == "performance_agent")
    assert perf.status is AgentRunStatus.ERROR and res.final_label == "normal"


def test_llm_call_budget_is_enforced():
    res = Orchestrator(make_specialists(make_llm(), "C"), OrchestratorConfig(max_llm_calls_per_scenario=1)).run(S, "AM1")
    assert sum(r.status is AgentRunStatus.SKIPPED for r in res.agent_runs) >= 2


def test_method_b_single_call():
    m = MockLLMProvider([PERF_OK])
    l = ResilientLLM([ProviderSpec("mock", lambda: m, "mock")], max_retries=0)
    res = run_method_b(make_single_llm(l), S, "AM1")
    assert len(m.calls) == 1 and res.method == "B_single_llm" and res.final_label == "memory_pressure"
