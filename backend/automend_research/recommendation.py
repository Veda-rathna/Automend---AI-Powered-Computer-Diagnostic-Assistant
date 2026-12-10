"""
Recommendation agent (deterministic).

Turns findings (and, in Method D, their verification results) into prioritised,
non-destructive recommendations. Replacement / repair is suggested only when the
DEVL verified a physical-fault label; cost ranges come from a reference table whose
rows carry their source and a ``verified`` flag. Ranges are never quotations.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

from .safety import filter_actions
from .schemas import FaultLabel, Finding, VerificationResult, VerificationStatus as VS

PRICE_TABLE = Path(__file__).parent / "data" / "reference_prices_v0.csv"

FIRST_STEPS: Dict[FaultLabel, List[str]] = {
    FaultLabel.CPU_SATURATION: ["Identify the processes using the most CPU in Task Manager and close or update them.",
                                "Check for pending OS updates or scheduled scans running in the background."],
    FaultLabel.MEMORY_PRESSURE: ["Close memory-heavy applications and browser tabs.",
                                 "Check startup programs and disable ones that are not needed."],
    FaultLabel.DISK_IO_BOTTLENECK: ["Identify processes with high disk activity (Resource Monitor) and pause them.",
                                    "Check whether indexing, updates or antivirus scans are running."],
    FaultLabel.STORAGE_HEALTH_WARNING: ["Back up important data immediately.",
                                        "Run the drive manufacturer's read-only diagnostic tool to confirm the warning."],
    FaultLabel.GPU_ABNORMALITY: ["Check which application is using the GPU.", "Update or roll back the graphics driver."],
    FaultLabel.THERMAL_ANOMALY: ["Check that air vents are not blocked and fans spin.",
                                 "Reduce load and re-check temperatures after a few minutes."],
    FaultLabel.APPLICATION_CRASH: ["Review the crashing application's event-log entries.",
                                   "Update or reinstall the affected application."],
    FaultLabel.BACKGROUND_PROCESS_OVERLOAD: ["Identify the dominant background process and check whether it is expected.",
                                             "Run a malware scan if the process is unknown."],
    FaultLabel.NETWORK_CONNECTIVITY: ["Restart the router and the network adapter.",
                                      "Check DNS settings and test with another device on the same network."],
}
REPAIR_STEPS: Dict[FaultLabel, str] = {
    FaultLabel.STORAGE_HEALTH_WARNING: "If the manufacturer test confirms the warning, plan a drive replacement after backup.",
    FaultLabel.THERMAL_ANOMALY: "If temperatures stay high at low load, have the cooling system cleaned or serviced.",
    FaultLabel.GPU_ABNORMALITY: "If the abnormality persists with updated drivers, have the GPU inspected by a technician.",
}


@dataclass
class CostEstimate:
    item: str
    min_inr: int
    max_inr: int
    source: str
    source_date: str
    verified: bool
    disclaimer: str = "Approximate reference range, not a quotation. Actual prices vary by location, brand and parts."


@dataclass
class Recommendation:
    finding_id: str
    fault_label: str
    verification_status: Optional[str]
    actions: List[str]
    repair_or_replacement_considered: bool
    cost_estimate: Optional[CostEstimate]
    requires_human_review: bool
    uncertainty_note: str
    notes: List[str] = field(default_factory=list)

    def to_dict(self):
        return asdict(self)


def load_prices(path: Path = PRICE_TABLE) -> Dict[str, CostEstimate]:
    out: Dict[str, CostEstimate] = {}
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            out[row["fault_label"]] = CostEstimate(row["item"], int(row["min_inr"]), int(row["max_inr"]),
                                                   row["source"], row["source_date"],
                                                   row["verified"].strip().lower() == "true")
    return out


class RecommendationAgent:
    name = "recommendation_agent"

    def __init__(self, prices: Optional[Dict[str, CostEstimate]] = None):
        self.prices = prices if prices is not None else load_prices()

    def recommend(self, finding: Finding, verification: Optional[VerificationResult] = None) -> Recommendation:
        lb = finding.fault_label
        status = verification.overall_status if verification else None
        actions = list(FIRST_STEPS.get(lb, []))
        notes: List[str] = []
        if verification and verification.revised_recommendations:
            actions = list(verification.revised_recommendations) + actions
        # A repair/replacement step only when the DEVL verified a physical label.
        repair = lb in REPAIR_STEPS and status in (VS.VERIFIED, VS.HUMAN_REVIEW_REQUIRED)
        if repair:
            actions.append(REPAIR_STEPS[lb])
        elif lb in REPAIR_STEPS:
            notes.append("Repair/replacement not suggested: the fault is not verified by telemetry.")
        if status in (VS.UNSUPPORTED, VS.CONTRADICTED):
            actions = list(verification.revised_recommendations)  # drop label-specific steps
        actions, flagged = filter_actions(actions)
        cost = self.prices.get(lb.value) if repair else None
        if cost is not None and not cost.verified:
            notes.append("Cost range comes from an unverified reference table; verify before use.")
        human = bool(flagged or finding.requires_human_review or status == VS.HUMAN_REVIEW_REQUIRED)
        unc = {None: "Not verified against telemetry (no verification layer in this method).",
               VS.VERIFIED: "Supported by the available telemetry.",
               VS.PARTIALLY_VERIFIED: "Partly supported; some cited evidence was invalid or irrelevant.",
               VS.INSUFFICIENT_EVIDENCE: "Key measurements are unavailable; treat as a hypothesis.",
               VS.UNSUPPORTED: "Not supported by the available telemetry.",
               VS.CONTRADICTED: "Contradicted by the available telemetry.",
               VS.HUMAN_REVIEW_REQUIRED: "Supported, but safety-relevant; a person should review before acting."}[status]
        return Recommendation(finding.finding_id, lb.value, status.value if status else None, actions, repair,
                              cost, human, unc, notes)
