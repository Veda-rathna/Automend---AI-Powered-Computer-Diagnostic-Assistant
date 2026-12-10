"""
Diagnostic Evidence Verification Layer (DEVL), deterministic implementation.

Design: research/methodology/system_architecture.md §6.

The verifier never trusts an agent's citations. It re-derives support for each
claimed label from the snapshot with the versioned rules in ``rules.py`` and uses
the citations only to report unknown / irrelevant / unavailable references.

Rule IDs recorded in every ClaimVerification:
  R1 unknown evidence id cited          R5 support predicate met
  R2 cited evidence unavailable         R6 normal predicate met (contradiction)
  R3 cited evidence irrelevant to label R7 physical-fault label with utilisation-only citations
  R4 no required metric available       R8 safety escalation (critical condition / data-loss risk)
  R9 'normal' claim contradicted by a supported fault label
  R10 'confirmed' fault not establishable from available telemetry (downgraded)
"""

from __future__ import annotations

import copy
from typing import Dict, List, Optional

from .interfaces import EvidenceVerifier
from .rules import RuleSet
from .schemas import (
    Claim, ClaimVerification, FaultLabel, Finding, FindingType, Severity, TelemetrySnapshot,
    VerificationAction, VerificationResult, VerificationStatus as VS,
)

DEVL_VERSION = "devl-det-1.0"

_SEVERITY_ORDER = [VS.CONTRADICTED, VS.UNSUPPORTED, VS.INSUFFICIENT_EVIDENCE, VS.PARTIALLY_VERIFIED, VS.VERIFIED]
_ACTION = {
    VS.VERIFIED: VerificationAction.ACCEPT,
    VS.PARTIALLY_VERIFIED: VerificationAction.QUALIFY,
    VS.INSUFFICIENT_EVIDENCE: VerificationAction.QUALIFY,
    VS.UNSUPPORTED: VerificationAction.REJECT,
    VS.CONTRADICTED: VerificationAction.REJECT,
    VS.HUMAN_REVIEW_REQUIRED: VerificationAction.ESCALATE,
}
_DATA_LOSS_LABELS = {FaultLabel.STORAGE_HEALTH_WARNING}


class DeterministicVerifier(EvidenceVerifier):
    name = "devl_deterministic"
    version = DEVL_VERSION

    def __init__(self, rules: Optional[RuleSet] = None):
        self.rules = rules or RuleSet()

    # ------------------------------------------------------------------ claims
    def verify_claim(self, claim: Claim, snapshot: TelemetrySnapshot) -> ClaimVerification:
        cv = ClaimVerification(claim_id=claim.claim_id, status=VS.UNSUPPORTED)
        label = claim.fault_label

        if label == FaultLabel.INSUFFICIENT_EVIDENCE:
            cv.status, cv.uncertainty = VS.INSUFFICIENT_EVIDENCE, "high"
            cv.reasons.append("Claim itself abstains (insufficient evidence).")
            return cv

        relevant = set(self.rules.relevant_metrics(label)) if label != FaultLabel.NORMAL else \
            {m for lb in self.rules.labels for m in self.rules.relevant_metrics(lb)}
        cited_metrics = []
        for eid in claim.evidence_ids:
            e = snapshot.by_id(eid)
            if e is None:
                cv.unknown_evidence_ids.append(eid)
                continue
            if not e.available:
                cv.missing_metrics.append(e.metric)
                cv.rule_ids.append("R2")
                continue
            cited_metrics.append(e.metric)
            if e.metric not in relevant:
                cv.irrelevant_evidence_ids.append(eid)
        if cv.unknown_evidence_ids:
            cv.rule_ids.append("R1")
            cv.reasons.append(f"Cited evidence not in snapshot: {', '.join(cv.unknown_evidence_ids)}.")
        if cv.irrelevant_evidence_ids:
            cv.rule_ids.append("R3")
            cv.reasons.append(f"Cited evidence not relevant to {label.value}: {', '.join(cv.irrelevant_evidence_ids)}.")
        citation_problem = bool(cv.unknown_evidence_ids or cv.irrelevant_evidence_ids)

        if label == FaultLabel.NORMAL:
            return self._verify_normal(cv, snapshot, citation_problem)

        ev = self.rules.evaluate(snapshot, label)
        cv.missing_metrics = sorted(set(cv.missing_metrics) | set(ev.missing_metrics))
        if ev.supported is None:
            cv.status, cv.uncertainty = VS.INSUFFICIENT_EVIDENCE, "high"
            cv.rule_ids.append("R4")
            cv.reasons.append(f"None of the metrics needed for {label.value} are available: "
                              f"{', '.join(ev.missing_metrics)}.")
        elif ev.supported:
            cv.supporting_evidence_ids = list(ev.supporting_ids)
            cv.rule_ids.append("R5")
            cv.status = VS.PARTIALLY_VERIFIED if citation_problem else VS.VERIFIED
            cv.uncertainty = "low" if len(ev.supporting_ids) > 1 or not ev.missing_metrics else "medium"
            cv.reasons.append(f"Rule support for {label.value} found in {', '.join(ev.supporting_ids)}.")
        elif ev.normal:
            cv.contradicting_evidence_ids = list(ev.normal_ids)
            cv.status, cv.uncertainty = VS.CONTRADICTED, "low"
            cv.rule_ids.append("R6")
            cv.reasons.append(f"Available evidence indicates normal behaviour for {label.value}: "
                              f"{', '.join(ev.normal_ids)}.")
        else:
            cv.status, cv.uncertainty = VS.UNSUPPORTED, "medium"
            cv.reasons.append(f"Available telemetry does not meet the support rule for {label.value}.")

        if (label in self.rules.physical and cv.status in (VS.UNSUPPORTED, VS.INSUFFICIENT_EVIDENCE)
                and cited_metrics and all(m in self.rules.utilisation_metrics for m in cited_metrics)):
            cv.rule_ids.append("R7")
            cv.reasons.append("Physical fault claimed from utilisation metrics only; utilisation does not "
                              "establish component failure.")
            cv.status = VS.UNSUPPORTED

        if cv.status in (VS.VERIFIED, VS.PARTIALLY_VERIFIED) and (ev.critical or label in _DATA_LOSS_LABELS):
            cv.rule_ids.append("R8")
            cv.reasons.append("Safety-relevant condition (critical reading or possible data loss); "
                              "human review required.")
            cv.status = VS.HUMAN_REVIEW_REQUIRED
        return cv

    def _verify_normal(self, cv: ClaimVerification, snapshot: TelemetrySnapshot,
                       citation_problem: bool) -> ClaimVerification:
        fired = {lb: ev for lb, ev in self.rules.evaluate_all(snapshot).items() if ev.supported}
        if fired:
            cv.status, cv.uncertainty = VS.CONTRADICTED, "low"
            cv.contradicting_evidence_ids = sorted({i for ev in fired.values() for i in ev.supporting_ids})
            cv.rule_ids.append("R9")
            cv.reasons.append(f"'normal' contradicted by supported labels: {', '.join(l.value for l in fired)}.")
            return cv
        normal, missing = self.rules.is_normal(snapshot)
        if normal is None:
            cv.status, cv.uncertainty = VS.INSUFFICIENT_EVIDENCE, "high"
            cv.missing_metrics = sorted(set(cv.missing_metrics) | set(missing))
            cv.rule_ids.append("R4")
            cv.reasons.append(f"Core metrics unavailable: {', '.join(missing)}.")
            return cv
        cv.status = VS.PARTIALLY_VERIFIED if citation_problem else VS.VERIFIED
        cv.uncertainty = "medium"  # unavailable metrics could still hide a fault
        cv.reasons.append("No fault rule supported by available telemetry.")
        return cv

    # ---------------------------------------------------------------- findings
    def verify(self, finding: Finding, snapshot: TelemetrySnapshot) -> VerificationResult:
        original = copy.deepcopy(finding.to_dict())
        claims = list(finding.claims)
        notes: List[str] = []
        if finding.fault_label not in {c.fault_label for c in claims}:
            claims.append(Claim("IMPLICIT", f"Finding label {finding.fault_label.value}",
                                finding.fault_label, [], "implicit claim for the finding's own label", 0.0))
            notes.append("Finding label had no claim; verified as an implicit claim without citations.")

        cvs = [self.verify_claim(c, snapshot) for c in claims]
        statuses = [cv.status for cv in cvs]
        if VS.HUMAN_REVIEW_REQUIRED in statuses or finding.severity == Severity.CRITICAL:
            overall = VS.HUMAN_REVIEW_REQUIRED
        else:
            overall = next(s for s in _SEVERITY_ORDER if s in statuses)
            # Some claims verified, others not: partial, unless the main label itself failed.
            main = next(cv for c, cv in zip(claims, cvs) if c.fault_label == finding.fault_label)
            if main.status in (VS.VERIFIED, VS.PARTIALLY_VERIFIED) and overall in (VS.UNSUPPORTED, VS.CONTRADICTED):
                overall = VS.PARTIALLY_VERIFIED

        revised_severity: Optional[Severity] = None
        if finding.finding_type == FindingType.CONFIRMED_FAULT and finding.fault_label in self.rules.physical:
            notes.append("R10: available telemetry can at most support a suspected fault; "
                         "'confirmed' downgraded to 'suspected'.")
            if overall == VS.VERIFIED:
                overall = VS.PARTIALLY_VERIFIED
        if overall in (VS.UNSUPPORTED, VS.CONTRADICTED):
            revised_severity = Severity.NONE
        elif overall == VS.INSUFFICIENT_EVIDENCE and finding.severity in (Severity.HIGH, Severity.CRITICAL):
            revised_severity = Severity.LOW

        return VerificationResult(
            finding_id=finding.finding_id, scenario_id=finding.scenario_id,
            overall_status=overall, action=_ACTION[overall], claim_verifications=cvs,
            original_finding=original, verifier=self.name, verifier_version=f"{self.version}/{self.rules.version}",
            revised_severity=revised_severity,
            revised_recommendations=self._revised_recommendations(overall, finding, snapshot),
            notes=notes,
        )

    def _revised_recommendations(self, overall: VS, finding: Finding, snapshot: TelemetrySnapshot) -> List[str]:
        if overall not in (VS.UNSUPPORTED, VS.CONTRADICTED, VS.INSUFFICIENT_EVIDENCE):
            return []
        recs = []
        supported = [lb for lb, ev in self.rules.evaluate_all(snapshot).items() if ev.supported]
        if supported:
            recs.append("Investigate the conditions the telemetry does support first: "
                        + ", ".join(lb.value for lb in supported) + ".")
        if finding.fault_label in self.rules.physical:
            recs.append(f"Do not replace hardware for {finding.fault_label.value} on current evidence; "
                        "collect the missing diagnostics first.")
        missing = self.rules.evaluate(snapshot, finding.fault_label).missing_metrics \
            if finding.fault_label in self.rules.labels else []
        if missing:
            recs.append("Collect missing evidence: " + ", ".join(missing) + ".")
        return recs


def summarise(results: List[VerificationResult]) -> Dict[str, int]:
    out: Dict[str, int] = {s.value: 0 for s in VS}
    for r in results:
        out[r.overall_status.value] += 1
    return out
