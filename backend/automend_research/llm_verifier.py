"""
LLM-only evidence verifier (Ablation 3).

Same ``EvidenceVerifier`` interface and output schema as the deterministic DEVL so
the two can be swapped in Method D for a fair comparison. The LLM receives the full
snapshot and the finding's claims and must return one status per claim. Nothing is
re-derived deterministically: this ablation measures what an LLM verifier does on
its own.

If the verifier call fails or returns invalid output, every claim gets
INSUFFICIENT_EVIDENCE with a ``verifier_failure`` note (action: qualify). This is
recorded, not hidden, and counted in metrics via the notes field.
"""

from __future__ import annotations

import copy
import json
from typing import Dict, List, Optional

from .agents import evidence_view, extract_json
from .interfaces import EvidenceVerifier
from .providers import AllProvidersFailed, ResilientLLM
from .schemas import (
    ClaimVerification, Finding, Severity, TelemetrySnapshot, VerificationAction, VerificationResult,
    VerificationStatus as VS,
)

LLM_VERIFIER_VERSION = "devl-llm-1.0"
VERIFIER_PROMPT_VERSION = "verifier-prompt-1.0"
_ORDER = [VS.CONTRADICTED, VS.UNSUPPORTED, VS.INSUFFICIENT_EVIDENCE, VS.PARTIALLY_VERIFIED, VS.VERIFIED]
_ACTION = {VS.VERIFIED: VerificationAction.ACCEPT, VS.PARTIALLY_VERIFIED: VerificationAction.QUALIFY,
           VS.INSUFFICIENT_EVIDENCE: VerificationAction.QUALIFY, VS.UNSUPPORTED: VerificationAction.REJECT,
           VS.CONTRADICTED: VerificationAction.REJECT, VS.HUMAN_REVIEW_REQUIRED: VerificationAction.ESCALATE}


def build_verifier_prompt(finding: Finding, snapshot: TelemetrySnapshot) -> str:
    claims = [{"claim_id": c.claim_id, "statement": c.statement, "fault_label": c.fault_label.value,
               "evidence_ids": c.evidence_ids} for c in finding.claims] or [
        {"claim_id": "IMPLICIT", "statement": f"The system state is {finding.fault_label.value}",
         "fault_label": finding.fault_label.value, "evidence_ids": []}]
    statuses = ", ".join(s.value for s in VS)
    return f"""SYSTEM CONTEXT:
You verify PC diagnostic claims against measured telemetry. Prompt version: {VERIFIER_PROMPT_VERSION}
For each claim decide whether the EVIDENCE supports it. Rules:
- Only the evidence below counts. Items with "available": false were not measured.
- High utilisation alone does not establish physical hardware failure.
- Use HUMAN_REVIEW_REQUIRED for supported claims with safety or data-loss risk.
Allowed statuses: {statuses}

EVIDENCE (JSON):
{json.dumps(evidence_view(snapshot, [e.metric for e in snapshot.evidence]), ensure_ascii=False)}

CLAIMS (JSON):
{json.dumps(claims, ensure_ascii=False)}

Respond with ONE JSON object and nothing else:
{{"verifications": [{{"claim_id": "C1", "status": "VERIFIED", "supporting_evidence_ids": [],
   "contradicting_evidence_ids": [], "reason": "..."}}]}}
"""


class LLMVerifier(EvidenceVerifier):
    name = "devl_llm_only"
    version = LLM_VERIFIER_VERSION

    def __init__(self, llm: ResilientLLM):
        self.llm = llm
        self.calls: List[Dict[str, object]] = []   # provider/latency per call, for the runner

    def verify(self, finding: Finding, snapshot: TelemetrySnapshot) -> VerificationResult:
        original = copy.deepcopy(finding.to_dict())
        ids = [c.claim_id for c in finding.claims] or ["IMPLICIT"]
        notes: List[str] = []
        parsed: Optional[Dict[str, Dict]] = None
        try:
            call = self.llm.complete(build_verifier_prompt(finding, snapshot))
            self.calls.append({"provider": call.provider, "latency_ms": call.total_latency_ms,
                               "attempts": len(call.attempts)})
            data = extract_json(call.content)
            items = data.get("verifications")
            if not isinstance(items, list):
                raise ValueError("verifications is not a list")
            parsed = {}
            for it in items:
                if isinstance(it, dict) and it.get("claim_id") in ids:
                    parsed[it["claim_id"]] = it
        except AllProvidersFailed as exc:
            self.calls.append({"provider": "", "latency_ms": sum(a.latency_ms for a in exc.attempts),
                               "attempts": len(exc.attempts)})
            notes.append(f"verifier_failure: {exc}"[:300])
        except (ValueError, json.JSONDecodeError) as exc:
            notes.append(f"verifier_failure: invalid output ({exc})"[:300])

        cvs: List[ClaimVerification] = []
        for cid in ids:
            it = (parsed or {}).get(cid)
            if it is None:
                if parsed is not None:
                    notes.append(f"verifier_failure: no verdict for {cid}")
                cvs.append(ClaimVerification(cid, VS.INSUFFICIENT_EVIDENCE, reasons=["no valid verifier verdict"],
                                             rule_ids=["LLM"]))
                continue
            try:
                status = VS(it.get("status"))
            except ValueError:
                notes.append(f"verifier_failure: invalid status for {cid}")
                status = VS.INSUFFICIENT_EVIDENCE
            sup = [i for i in it.get("supporting_evidence_ids", []) if isinstance(i, str)]
            con = [i for i in it.get("contradicting_evidence_ids", []) if isinstance(i, str)]
            unknown = [i for i in sup + con if snapshot.by_id(i) is None]
            cvs.append(ClaimVerification(cid, status, supporting_evidence_ids=sup, contradicting_evidence_ids=con,
                                         unknown_evidence_ids=unknown, rule_ids=["LLM"],
                                         reasons=[str(it.get("reason", ""))[:500]], uncertainty="unknown"))
        statuses = [cv.status for cv in cvs]
        overall = VS.HUMAN_REVIEW_REQUIRED if VS.HUMAN_REVIEW_REQUIRED in statuses else \
            next(s for s in _ORDER if s in statuses)
        return VerificationResult(
            finding_id=finding.finding_id, scenario_id=finding.scenario_id, overall_status=overall,
            action=_ACTION[overall], claim_verifications=cvs, original_finding=original, verifier=self.name,
            verifier_version=self.version,
            revised_severity=Severity.NONE if overall in (VS.UNSUPPORTED, VS.CONTRADICTED) else None,
            revised_recommendations=[], notes=notes)
