from django.core.management.base import BaseCommand, CommandError

from automend_research.dataset import load_jsonl
from automend_research.experiment import REPO_ROOT
from automend_research.figures import experiment_figures, static_figures
from automend_research.synth import DATASET_VERSION


class Command(BaseCommand):
    help = "Generate research figures (PNG 300 dpi + PDF) from recorded experiment outputs."

    def add_arguments(self, p):
        p.add_argument("--experiment", help="experiment_id under research/results/raw/")
        p.add_argument("--static", action="store_true", help="architecture/workflow diagrams and dataset figure")
        p.add_argument("--results-root", default="research/results")
        p.add_argument("--figures-root", default="research/figures")

    def handle(self, *a, **o):
        figs = REPO_ROOT / o["figures_root"]
        made = []
        if o["static"]:
            ds = REPO_ROOT / "research" / "dataset" / "processed" / f"automend_pc_v{DATASET_VERSION}.jsonl"
            made += static_figures(figs, load_jsonl(ds), DATASET_VERSION)
        if o.get("experiment"):
            try:
                made += experiment_figures(REPO_ROOT / o["results_root"], figs, o["experiment"])
            except FileNotFoundError as e:
                raise CommandError(f"experiment files not found: {e}")
        if not made:
            raise CommandError("nothing to do: pass --static and/or --experiment ID")
        for m in made:
            self.stdout.write(str(m.relative_to(REPO_ROOT)))
