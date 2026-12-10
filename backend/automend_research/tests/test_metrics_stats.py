import pytest

from automend_research.metrics import classification, evidence, recommendation
from automend_research.stats import mcnemar_exact, wilcoxon_paired, wilson


def P(gt, pred, status="ok", **kw):
    return {"gt_label": gt, "final_label": pred, "status": status, "gt_severity": "medium", "method": "M",
            "scenario_id": f"{gt}-{pred}-{kw.get('i', 0)}", "latency_ms": 1.0, **kw}


def test_classification_hand_computed():
    preds = [P("cpu_saturation", "cpu_saturation"), P("cpu_saturation", "memory_pressure"),
             P("memory_pressure", "memory_pressure"), P("normal", "insufficient_evidence"),
             P("normal", "normal", status="failed")]
    c = classification(preds)
    assert c["accuracy"] == pytest.approx(2 / 5)
    cpu, mem, nor = c["per_class"]["cpu_saturation"], c["per_class"]["memory_pressure"], c["per_class"]["normal"]
    assert cpu["precision"] == 1.0 and cpu["recall"] == 0.5 and cpu["f1"] == pytest.approx(2 / 3)
    assert mem["precision"] == 0.5 and mem["recall"] == 1.0
    assert nor["precision"] is None and nor["recall"] == 0.0     # never predicted
    assert c["macro_f1"] == pytest.approx((2 / 3 + 2 / 3 + 0) / 3)
    assert c["coverage"] == pytest.approx(3 / 5)
    assert c["confusion_matrix"]["matrix"]["normal"]["FAILED"] == 1  # failures are kept
    assert cpu["false_positive_rate"] == 0.0 and mem["false_positive_rate"] == pytest.approx(1 / 4)


def test_evidence_metrics_definitions():
    preds = [{**P("cpu_saturation", "cpu_saturation"), "has_verifier": True,
              "gt_supported_labels": ["cpu_saturation"], "claims": [
                  {"label": "cpu_saturation", "rejected": False, "cites_available_relevant_evidence": True,
                   "verifier_status": "VERIFIED"},
                  {"label": "storage_health_warning", "rejected": True, "cites_available_relevant_evidence": False,
                   "verifier_status": "UNSUPPORTED"},
                  {"label": "thermal_anomaly", "rejected": False, "cites_available_relevant_evidence": False,
                   "verifier_status": "INSUFFICIENT_EVIDENCE"},
                  {"label": "insufficient_evidence", "rejected": False}]}]
    e = evidence(preds)
    assert e["raw_claims"] == 3 and e["output_claims"] == 2
    assert e["evidence_grounding_rate"] == 0.5 and e["unsupported_output_rate"] == 0.5
    assert e["unsupported_claim_rejection_rate"] == 0.5 and e["false_rejection_rate"] == 0.0
    assert e["verification_coverage"] == pytest.approx(2 / 3)


def test_rejection_metrics_not_reported_without_verifier():
    e = evidence([{**P("normal", "normal"), "gt_supported_labels": [], "claims": [{"label": "normal"}]}])
    assert e["unsupported_claim_rejection_rate"] is None


def test_unnecessary_replacement():
    p = {**P("cpu_saturation", "storage_health_warning"),
         "recommendations": [{"fault_label": "storage_health_warning", "repair_or_replacement_considered": True}]}
    assert recommendation([p, P("normal", "normal")])["unnecessary_replacement_rate"] == 0.5


def test_mcnemar_and_wilson():
    a = [True] * 10 + [False] * 2
    b = [False] * 10 + [True] * 2
    m = mcnemar_exact(a, b)
    assert m["a_only_correct"] == 10 and m["b_only_correct"] == 2
    assert m["p_value"] == pytest.approx(0.0385742, rel=1e-4)   # exact binomial, 12 discordant
    lo, hi = wilson(8, 10)
    assert lo == pytest.approx(0.4902, abs=1e-3) and hi == pytest.approx(0.9433, abs=1e-3)


def test_wilcoxon_effect_size_sign():
    r = wilcoxon_paired([10, 12, 15, 11, 13, 14], [5, 6, 7, 5, 6, 8])
    assert r["rank_biserial"] == 1.0 and r["p_value"] < 0.05
    assert wilcoxon_paired([1, 2], [1, 2])["p_value"] is None
