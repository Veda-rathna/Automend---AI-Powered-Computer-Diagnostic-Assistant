import json
from pathlib import Path

import yaml
from django.core.management.base import BaseCommand, CommandError

from automend_research.experiment import DEFAULT_CONFIG, METHODS, PENDING_METHODS, REPO_ROOT, Runner


class Command(BaseCommand):
    help = "Run AutoMend research methods on a versioned benchmark split (never overwrites results)."

    def add_arguments(self, p):
        p.add_argument("--config", help="YAML/JSON config (relative to repo root or absolute)")
        p.add_argument("--method", help=f"'all' (A-D) or comma list of {list(METHODS)}")
        p.add_argument("--dataset", help="dataset JSONL path")
        p.add_argument("--splits", help="splits JSON path")
        p.add_argument("--split", choices=["train", "dev", "test", "all"])
        p.add_argument("--llm-chain", help="comma list: gemini,local (or mock_normal / mock_fail for pipeline tests)")
        p.add_argument("--name", help="experiment name prefix")
        p.add_argument("--seed", type=int)
        p.add_argument("--bootstrap", type=int)

    def handle(self, *a, **o):
        cfg = dict(DEFAULT_CONFIG)
        if o.get("config"):
            path = Path(o["config"])
            path = path if path.is_absolute() else REPO_ROOT / path
            text = path.read_text()
            cfg.update(yaml.safe_load(text) if path.suffix in (".yaml", ".yml") else json.loads(text))
        if o.get("method"):
            cfg["methods"] = (["A_rules", "B_single_llm", "C_multi_agent", "D_automend"]
                              if o["method"] == "all" else o["method"].split(","))
        for key, opt in (("dataset", "dataset"), ("splits", "splits"), ("split", "split"),
                         ("experiment_name", "name"), ("seed", "seed"), ("bootstrap_samples", "bootstrap")):
            if o.get(opt) is not None:
                cfg[key] = o[opt]
        if o.get("llm_chain"):
            cfg["llm"] = {**cfg["llm"], "chain": o["llm_chain"].split(",")}
        try:
            result = Runner(cfg, log=lambda s: self.stdout.write(s)).run()
        except (ValueError, FileExistsError) as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(f"Experiment {result['experiment_id']} written to {result['raw_dir']}"))
        if PENDING_METHODS:  # pragma: no cover
            self.stdout.write(f"Not yet available: {PENDING_METHODS}")
