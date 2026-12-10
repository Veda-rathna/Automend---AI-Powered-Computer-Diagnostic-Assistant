from django.core.management.base import BaseCommand, CommandError

from automend_research.capture import STRESS_LABEL, run_capture
from automend_research.experiment import REPO_ROOT
from automend_research.schemas import DataSource


class Command(BaseCommand):
    help = ("Capture one benchmark record from THIS machine. Controlled stress tests are bounded and "
            "self-cleaning (see automend_research/capture.py). Records are appended, never overwritten.")

    def add_arguments(self, p):
        p.add_argument("--source", choices=["controlled", "real"], required=True)
        p.add_argument("--session", required=True, help="acquisition session id, e.g. laptop1-day1")
        p.add_argument("--stress", choices=list(STRESS_LABEL), default="idle")
        p.add_argument("--label", help="real captures: label given by a person (stays pending_review)")
        p.add_argument("--duration", type=float, default=30)
        p.add_argument("--report", default="", help="user's symptom description")
        p.add_argument("--annotator", default="")
        p.add_argument("--network-host", help="enable the DNS/TCP probe against this host")
        p.add_argument("--yes", action="store_true", help="confirm running a stress test on this machine")

    def handle(self, *a, **o):
        src = DataSource.CONTROLLED if o["source"] == "controlled" else DataSource.REAL
        if src is DataSource.CONTROLLED and o["stress"] != "idle" and not o["yes"]:
            raise CommandError("This runs a bounded stress test on this machine. Re-run with --yes to confirm.")
        out = REPO_ROOT / "research" / "dataset" / "raw" / o["source"] / f"{o['session']}.jsonl"
        try:
            rec = run_capture(out, o["session"], src, o["stress"], o.get("label"), o["duration"],
                              user_report=o["report"], annotator=o["annotator"], network_host=o.get("network_host"))
        except ValueError as e:
            raise CommandError(str(e))
        gt = rec["ground_truth"]
        self.stdout.write(self.style.SUCCESS(f"{rec['scenario_id']}: label={gt['label']} status={gt['validation_status']}"))
        self.stdout.write(gt["explanation"])
