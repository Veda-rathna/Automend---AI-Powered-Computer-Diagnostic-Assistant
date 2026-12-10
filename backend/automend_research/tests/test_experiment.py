import json

from automend_research.dataset import grouped_split, validate_dataset, write_jsonl
from automend_research.experiment import Runner
from automend_research.synth import generate


def test_runner_end_to_end_with_mock_llm(tmp_path):
    recs = generate(groups_per_label=3)
    _, sc = validate_dataset(recs)
    ds, sp = tmp_path / "ds.jsonl", tmp_path / "splits.json"
    write_jsonl(ds, recs)
    sp.write_text(json.dumps({"assignments": grouped_split(sc, 7)}))
    cfg = {"dataset": str(ds), "splits": str(sp), "split": "test", "output_root": str(tmp_path / "results"),
           "methods": ["A_rules", "B_single_llm", "C_multi_agent", "D_automend", "ABL4_D_hybrid"],
           "llm": {"chain": ["mock_fail"], "timeout_s": 5, "max_retries": 0, "backoff_base_s": 0,
                   "temperature": 0, "max_tokens": 100},
           "bootstrap_samples": 50, "experiment_name": "t"}
    out = Runner(cfg, log=lambda s: None).run()
    preds = [json.loads(l) for l in open(f"{out['raw_dir']}/predictions.jsonl")]
    assert len(preds) == 30 * 5                                   # nothing discarded
    by = {m: [p for p in preds if p["method"] == m] for m in cfg["methods"]}
    assert all(p["status"] == "failed" for p in by["B_single_llm"])  # LLM down, no fallback -> failures kept
    assert all(p["status"] == "failed" for p in by["D_automend"])
    assert all(p["status"] == "ok" and p["fallback_used"] for p in by["ABL4_D_hybrid"])  # recorded fallback
    assert not any(p["fallback_used"] for p in by["A_rules"])
    man = json.load(open(f"{out['raw_dir']}/manifest.json"))
    assert man["pipeline_test_only"] and man["seed"] == 20261210 and man["dataset"]["sha256"]
    assert out["metrics"]["B_single_llm"]["performance"]["success_rate"] == 0.0
    # never overwrite: a second run creates a new id
    assert Runner(cfg, log=lambda s: None).run()["experiment_id"] != out["experiment_id"]
