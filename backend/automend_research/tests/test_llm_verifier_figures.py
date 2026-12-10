import json

from automend_research.dataset import grouped_split, validate_dataset, write_jsonl
from automend_research.experiment import Runner
from automend_research.figures import experiment_figures, static_figures
from automend_research.llm_verifier import LLMVerifier
from automend_research.providers import MockLLMProvider, ProviderSpec, ResilientLLM
from automend_research.schemas import Finding, VerificationAction, VerificationStatus as VS
from automend_research.synth import generate
from .conftest import finding_json, make_snapshot

PROD = {"kind": "mock", "method": "ABL3", "provider": "mock"}


def F():
    d = finding_json("storage_health_warning", "storage", ["EV001"])
    d.update(finding_id="F", scenario_id="S", agent_name="hardware_agent", produced_by=PROD)
    return Finding.from_dict(d)


def verifier(*responses):
    m = MockLLMProvider(list(responses))
    return LLMVerifier(ResilientLLM([ProviderSpec("mock", lambda: m, "mock")], max_retries=0)), m


S = make_snapshot(cpu__utilization_percent=95, memory__utilization_percent=91)


def test_llm_verifier_uses_llm_verdict_only():
    v, m = verifier(json.dumps({"verifications": [{"claim_id": "C1", "status": "VERIFIED",
                                                    "supporting_evidence_ids": ["EV001"], "reason": "looks fine"}]}))
    r = v.verify(F(), S)
    # The LLM verifier accepts what the deterministic DEVL rejects: that is what Ablation 3 measures.
    assert r.overall_status is VS.VERIFIED and r.verifier == "devl_llm_only" and "EV001" in m.calls[0]
    assert r.original_finding["fault_label"] == "storage_health_warning"


def test_llm_verifier_failure_is_recorded_not_hidden():
    v, _ = verifier("not json at all")
    r = v.verify(F(), S)
    assert r.overall_status is VS.INSUFFICIENT_EVIDENCE and r.action is VerificationAction.QUALIFY
    assert any("verifier_failure" in n for n in r.notes)
    v2, _ = verifier(ConnectionError("down"))
    assert any("verifier_failure" in n for n in v2.verify(F(), S).notes)


def test_unknown_status_and_missing_claim():
    v, _ = verifier(json.dumps({"verifications": [{"claim_id": "C1", "status": "PROBABLY"}]}))
    r = v.verify(F(), S)
    assert r.overall_status is VS.INSUFFICIENT_EVIDENCE and any("invalid status" in n for n in r.notes)


def test_figures_generated_from_recorded_run(tmp_path):
    recs = generate()
    _, sc = validate_dataset(recs)
    ds, sp = tmp_path / "ds.jsonl", tmp_path / "sp.json"
    write_jsonl(ds, recs)
    sp.write_text(json.dumps({"assignments": grouped_split(sc, 7)}))
    cfg = {"dataset": str(ds), "splits": str(sp), "output_root": str(tmp_path / "res"), "bootstrap_samples": 20,
           "methods": ["A_rules", "D_automend", "ABL3_D_llm_verifier", "ABL4_D_hybrid"], "experiment_name": "fig",
           "llm": {"chain": ["mock_normal"], "timeout_s": 5, "max_retries": 0, "backoff_base_s": 0,
                   "temperature": 0, "max_tokens": 100}}
    out = Runner(cfg, log=lambda s: None).run()
    preds = [json.loads(l) for l in open(f"{out['raw_dir']}/predictions.jsonl")]
    abl3 = [p for p in preds if p["method"] == "ABL3_D_llm_verifier"]
    assert all(p["verifier_llm_calls"] >= 0 for p in abl3) and any(p["verifier_failures"] for p in abl3)
    figs = experiment_figures(tmp_path / "res", tmp_path / "figs", out["experiment_id"])
    assert len(figs) == 2 * (4 + 5) and all(f.stat().st_size > 1000 for f in figs)
    assert len(static_figures(tmp_path / "figs", recs, "0.1.0")) == 8
