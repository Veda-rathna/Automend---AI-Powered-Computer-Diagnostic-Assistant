import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from automend_research.dataset import grouped_split, load_jsonl, validate_dataset, write_jsonl
from automend_research.experiment import REPO_ROOT
from automend_research.synth import DATASET_VERSION, GENERATOR_VERSION, generate


class Command(BaseCommand):
    help = ("Build the AutoMend-PC Diagnostic Benchmark: synthetic records + any captured records in "
            "research/dataset/raw/{controlled,real}/*.jsonl, validated, with grouped splits.")

    def add_arguments(self, p):
        p.add_argument("--seed", type=int, default=20261210, help="generator seed")
        p.add_argument("--split-seed", type=int, default=7)
        p.add_argument("--groups-per-label", type=int, default=3)
        p.add_argument("--no-synthetic", action="store_true")
        p.add_argument("--include-pending", action="store_true",
                       help="include captures whose ground truth is still pending_review")
        p.add_argument("--force", action="store_true", help="allow replacing an existing processed file")

    def handle(self, *a, **o):
        ds = REPO_ROOT / "research" / "dataset"
        out = ds / "processed" / f"automend_pc_v{DATASET_VERSION}.jsonl"
        sp = ds / "splits" / f"automend_pc_v{DATASET_VERSION}_splits.json"
        if (out.exists() or sp.exists()) and not o["force"]:
            raise CommandError(f"{out.name} exists; bump DATASET_VERSION or pass --force (results reference the sha256)")
        records = [] if o["no_synthetic"] else generate(o["seed"], o["groups_per_label"])
        skipped = 0
        for sub in ("controlled", "real"):
            for f in sorted((ds / "raw" / sub).glob("*.jsonl")):
                for r in load_jsonl(f):
                    r["dataset_version"] = DATASET_VERSION
                    if r["ground_truth"]["validation_status"] == "pending_review" and not o["include_pending"]:
                        skipped += 1
                        continue
                    records.append(r)
        rep, scenarios = validate_dataset(records)
        if not rep.ok:
            raise CommandError("validation failed:\n" + "\n".join(rep.errors[:20]))
        assignments = grouped_split(scenarios, o["split_seed"])
        rep, _ = validate_dataset(records, assignments)
        if not rep.ok:
            raise CommandError("split validation failed:\n" + "\n".join(rep.errors[:20]))
        write_jsonl(out, records)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps({"dataset_version": DATASET_VERSION, "split_seed": o["split_seed"],
                                  "unit": "acquisition_group", "stratified_by": "ground_truth.label",
                                  "assignments": assignments}, indent=1, sort_keys=True))
        vdir = REPO_ROOT / "research" / "validation"
        vdir.mkdir(parents=True, exist_ok=True)
        md = rep.to_markdown(f"Dataset validation: AutoMend-PC v{DATASET_VERSION}")
        md += (f"\n## Build\n\n- Generator: {GENERATOR_VERSION}, seed {o['seed']}, groups/label "
               f"{o['groups_per_label']}\n- Split seed {o['split_seed']}; split sizes: "
               + ", ".join(f"{k}={list(assignments.values()).count(k)}" for k in ("train", "dev", "test"))
               + f"\n- Captured records skipped as pending_review: {skipped}\n")
        (vdir / "dataset_validation.md").write_text(md)
        self.stdout.write(self.style.SUCCESS(f"{len(records)} records -> {out.relative_to(REPO_ROOT)}"))
