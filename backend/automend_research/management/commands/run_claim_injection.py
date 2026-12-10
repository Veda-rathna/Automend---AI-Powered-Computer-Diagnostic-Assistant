"""Run the claim-injection verifier evaluation (no LLM calls). Never overwrites results."""
import datetime as dt
import gzip
import hashlib
import json
import platform
import subprocess
from pathlib import Path

from django.core.management.base import BaseCommand

from automend_research import claim_injection as ci
from automend_research.dataset import file_sha256, load_jsonl, validate_record
from automend_research.devl import DEVL_VERSION, DeterministicVerifier

REPO = Path(__file__).resolve().parents[4]


class Command(BaseCommand):
    help = "Scripted-claim evaluation of verifiers (none / citation_check / devl) with a sensor-dropout sweep."

    def add_arguments(self, p):
        p.add_argument("--dataset", default="research/dataset/processed/automend_pc_v0.1.0.jsonl")
        p.add_argument("--drop", default="0,0.1,0.2,0.3,0.4,0.5")
        p.add_argument("--seeds", type=int, default=20)
        p.add_argument("--name", default="claim_injection")

    def handle(self, *a, **o):
        ds = REPO / o["dataset"]
        scenarios = [validate_record(r) for r in load_jsonl(ds)]
        ts = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out = REPO / "research" / "results" / f"{o['name']}_{ts}"
        out.mkdir(parents=True, exist_ok=False)
        v = DeterministicVerifier()
        base = ci.evaluate(scenarios, v)
        with gzip.open(out / "claims_p0.jsonl.gz", "wt") as fh:
            fh.write(ci.dumps_rows(base))
        sweep_rows = []
        drops = [float(x) for x in o["drop"].split(",")]
        for p in drops:
            for s in (range(o["seeds"]) if p > 0 else [0]):
                sweep_rows += ci.evaluate(scenarios, v, drop_p=p, seed=s)
        with gzip.open(out / "claims_sweep.jsonl.gz", "wt") as fh:
            fh.write(ci.dumps_rows(sweep_rows))
        try:
            commit = subprocess.check_output(["git", "-C", str(REPO), "rev-parse", "HEAD"], text=True).strip()
        except Exception:
            commit = "unknown"
        sources = sorted({s.source for s in scenarios})
        metrics = {
            "experiment": ci.EXPERIMENT_VERSION, "run_id": out.name, "git_commit": commit,
            "dataset": o["dataset"], "dataset_sha256": file_sha256(ds), "data_sources": sources,
            "n_scenarios": len(scenarios), "verifier_version": f"{DEVL_VERSION}/{v.rules.version}",
            "python": platform.python_version(), "drop_levels": drops, "seeds_per_level": o["seeds"],
            "validity_note": "Scripted claims, not LLM output. Synthetic ground truth shares cut-offs with the DEVL; "
                             "DEVL agreement on complete synthetic snapshots is expected by construction.",
            "metric_definitions": ci.METRIC_DEFINITIONS,
            "overall": ci.summarise(base),
            "by_family": ci.summarise(base, by="family"),
            "by_variant": ci.summarise(base, by="variant"),
            "family_outcome_counts": ci.family_table(base),
            "sweep": {str(p): ci.summarise([r for r in sweep_rows if r["drop_p"] == p]) for p in drops},
        }
        (out / "metrics.json").write_text(json.dumps(metrics, indent=2, sort_keys=True))
        self.stdout.write(f"wrote {out.relative_to(REPO)}  claims(p=0)={len(base)//3}")
