import pytest

from automend_research import claim_injection as ci
from automend_research.dataset import validate_record
from automend_research.synth import generate


@pytest.fixture(scope="module")
def scenarios():
    return [validate_record(r) for r in generate()]


def test_claim_families_and_truth(scenarios):
    rows = ci.evaluate(scenarios[:12])
    fams = {r["family"] for r in rows}
    assert fams <= set(ci.FAMILIES) and "correct" in fams and "hallucinated_fault" in fams
    for r in rows:
        if r["family"] in ("correct", "correct_bad_citation"):
            assert r["supported"]
        else:
            assert not r["supported"]


def test_passthrough_asserts_everything(scenarios):
    rows = [r for r in ci.evaluate(scenarios[:12]) if r["verifier"] == "none"]
    assert {r["outcome"] for r in rows} == {"asserted"}


def test_devl_rejects_misattributed_hardware(scenarios):
    rows = [r for r in ci.evaluate(scenarios) if r["verifier"] == "devl" and r["family"] == "misattributed_hardware"]
    assert rows and all(r["outcome"] == "rejected" for r in rows)


def test_dropout_is_seeded_and_does_not_mutate_input(scenarios):
    before = scenarios[0].snapshot.to_dict()
    a = ci.evaluate(scenarios[:5], drop_p=0.4, seed=3)
    b = ci.evaluate(scenarios[:5], drop_p=0.4, seed=3)
    assert a == b and scenarios[0].snapshot.to_dict() == before


def test_wilson_bounds():
    w = ci.wilson(0, 10)
    assert w["rate"] == 0 and w["lo"] == 0 and 0 < w["hi"] < 0.35
    assert ci.wilson(0, 0)["rate"] is None
