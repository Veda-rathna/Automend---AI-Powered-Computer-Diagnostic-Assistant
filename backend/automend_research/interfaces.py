"""
Interfaces for diagnostic agents, the orchestrator and the evidence verifier.

Design decision (2026-12-10, researcher): agents are plain Python classes that call
the existing ``pc_diagnostic.llm`` provider layer. AutoGen is not used. This keeps
execution bounded (one call per agent per scenario, no free agent-to-agent chat)
and makes runs testable with mocked providers.

Concrete implementations arrive in Phase 3; this module only fixes the contracts.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence

from .schemas import DiagnosticCategory, Finding, TelemetrySnapshot, VerificationResult


class AgentRunStatus(str, Enum):
    OK = "ok"
    TIMEOUT = "timeout"
    ERROR = "error"
    INVALID_OUTPUT = "invalid_output"  # output failed schema validation
    SKIPPED = "skipped"                # not selected by the orchestrator


@dataclass
class AgentContext:
    """Everything an agent may see. All methods get the same information."""

    scenario_id: str
    snapshot: TelemetrySnapshot
    user_report: str = ""             # optional symptom text, treated as untrusted
    deadline_s: float = 30.0


@dataclass
class AgentRun:
    """Execution record kept for every agent invocation, including failures."""

    agent_name: str
    status: AgentRunStatus
    findings: List[Finding] = field(default_factory=list)
    latency_ms: float = 0.0
    llm_latency_ms: Optional[float] = None   # time inside LLM calls incl. retries/backoff
    provider: str = ""
    model: str = ""
    llm_calls: int = 0
    prompt_tokens: Optional[int] = None      # None = provider did not report
    completion_tokens: Optional[int] = None
    error: str = ""
    raw_output: str = ""                     # preserved for audit; may be truncated


class DiagnosticAgent(ABC):
    """A specialist that inspects only the metrics relevant to its categories."""

    name: str = "agent"
    categories: Sequence[DiagnosticCategory] = ()
    relevant_metrics: Sequence[str] = ()     # metric names from telemetry_adapter.METRICS

    @abstractmethod
    def diagnose(self, ctx: AgentContext) -> AgentRun:
        """Return an AgentRun. Must not raise; failures are reported in the run."""


@dataclass
class OrchestratorConfig:
    agent_timeout_s: float = 30.0
    max_llm_calls_per_scenario: int = 6     # hard cap across all agents
    max_rounds: int = 1                     # no iterative agent-to-agent conversation
    run_agents_in_parallel: bool = False    # sequential by default for clean latency numbers
    verification_enabled: bool = True       # False => Method C / Ablation 1


@dataclass
class OrchestrationResult:
    scenario_id: str
    selected_agents: List[str]
    agent_runs: List[AgentRun]
    aggregated_findings: List[Finding]
    verification: List[VerificationResult] = field(default_factory=list)
    final_label: str = ""
    final_severity: str = ""
    conflicts: List[Dict[str, Any]] = field(default_factory=list)
    recommendations: List[Dict[str, Any]] = field(default_factory=list)
    method: str = ""
    latency_ms: float = 0.0
    notes: List[str] = field(default_factory=list)


class EvidenceVerifier(ABC):
    """Diagnostic Evidence Verification Layer (DEVL) contract."""

    name: str = "verifier"
    version: str = "0"

    @abstractmethod
    def verify(self, finding: Finding, snapshot: TelemetrySnapshot) -> VerificationResult:
        """Verify one finding against the snapshot. Must not mutate ``finding``."""
