import copy

import pytest

from automend_research.dataset import grouped_split, validate_dataset, validate_record
from automend_research.schemas import SchemaError
from automend_research.synth import DEFINITIONS, generate


@pytest.fixture(scope="module")
def recs():
    return generate()


def test_generator_is_deterministic_and_valid(recs):
    assert recs == generate()
    rep, sc = validate_dataset(recs)
    assert rep.ok and len(sc) == 90 and set(rep.class_counts.values()) == {9}
    assert rep.source_counts == {"synthetic_rule": 90}


def test_every_synthetic_record_declares_provenance(recs):
    for r in recs:
        assert r["provenance"]["generator"] and r["snapshot"]["data_source"] == "synthetic_rule"
        assert r["ground_truth"]["validation_status"] == "generator_defined"


def test_label_supported_by_definition(recs):
    for r in recs:
        gt = r["ground_truth"]
        if gt["label"] != "normal":
            assert gt["label"] in gt["supported_labels"] and gt["evidence_ids"]
        else:
            assert gt["supported_labels"] == []


def test_missing_sensor_variant_never_removes_key_metric(recs):
    for r in (x for x in recs if x["variant"] == "missing_sensor"):
        avail = {e["evidence_id"] for e in r["snapshot"]["evidence"] if e["available"]}
        assert set(r["ground_truth"]["evidence_ids"]) <= avail and r["provenance"]["removed_sensors"]


def test_grouped_split_has_no_leakage(recs):
    _, sc = validate_dataset(recs)
    sp = grouped_split(sc, 7)
    rep, _ = validate_dataset(recs, sp)
    assert rep.ok and not rep.split_leakage
    assert sorted(set(sp.values())) == ["dev", "test", "train"]
    for label in {s.label for s in sc}:
        assert {sp[s.id] for s in sc if s.label == label} == {"train", "dev", "test"}


def test_leakage_and_duplicates_detected(recs):
    _, sc = validate_dataset(recs)
    sp = grouped_split(sc, 7)
    g = sc[0].group
    other = next(v for k, v in sp.items() if v != sp[sc[0].id])
    sp[next(s.id for s in sc if s.group == g and s.id != sc[0].id)] = other
    assert not validate_dataset(recs, sp)[0].ok
    dup = recs + [copy.deepcopy(recs[0])]
    rep, _ = validate_dataset(dup)
    assert rep.duplicate_ids and rep.duplicate_telemetry and not rep.ok


@pytest.mark.parametrize("mutate", [
    lambda r: r["ground_truth"].update(label="insufficient_evidence"),
    lambda r: r["ground_truth"].update(validation_status="pending_review"),   # not allowed for synthetic
    lambda r: r["ground_truth"].update(evidence_ids=["EV999"]),
    lambda r: r["provenance"].pop("generator"),
    lambda r: r.update(data_source="real_collected"),
])
def test_invalid_records_rejected(recs, mutate):
    r = copy.deepcopy(next(x for x in recs if x["ground_truth"]["label"] == "cpu_saturation"))
    mutate(r)
    with pytest.raises((SchemaError, ValueError)):
        validate_record(r)
