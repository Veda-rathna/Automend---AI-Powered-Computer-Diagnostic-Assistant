from automend_research.devl import DeterministicVerifier
from automend_research.recommendation import RecommendationAgent, load_prices
from automend_research.schemas import Finding
from .conftest import finding_json, make_snapshot

PROD = {"kind": "rule", "method": "x", "provider": "rule_engine"}


def F(label, cat, ev):
    d = finding_json(label, cat, ev)
    d.update(finding_id="F", scenario_id="S", agent_name="a", produced_by=PROD)
    return Finding.from_dict(d)


def test_price_table_rows_are_marked_unverified_with_source():
    prices = load_prices()
    assert prices and all(not p.verified and p.source for p in prices.values())


def test_replacement_only_when_verified():
    s_ok = make_snapshot(storage__smart_warning=True)
    f = F("storage_health_warning", "storage", ["EV008"])
    rec = RecommendationAgent().recommend(f, DeterministicVerifier().verify(f, s_ok))
    assert rec.repair_or_replacement_considered and rec.cost_estimate is not None and rec.requires_human_review
    assert "not a quotation" in rec.cost_estimate.disclaimer
    assert rec.actions[0].startswith("Back up")  # non-destructive first


def test_no_verification_means_no_repair_and_honest_uncertainty():
    rec = RecommendationAgent().recommend(F("storage_health_warning", "storage", ["EV008"]))
    assert not rec.repair_or_replacement_considered and rec.cost_estimate is None
    assert "Not verified" in rec.uncertainty_note
