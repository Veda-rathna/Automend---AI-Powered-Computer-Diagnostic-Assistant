"""Black-and-white (print-safe) figures for the claim-injection run. Reads stored run files only."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, pstdev
from typing import Dict, List

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BW = {"font.family": "serif", "font.serif": ["Times New Roman", "Nimbus Roman", "DejaVu Serif"],
      "font.size": 8, "axes.linewidth": 0.6, "axes.edgecolor": "black", "axes.labelcolor": "black",
      "xtick.color": "black", "ytick.color": "black", "xtick.major.width": 0.6, "ytick.major.width": 0.6,
      "legend.frameon": False, "hatch.linewidth": 0.5, "pdf.fonttype": 42, "ps.fonttype": 42}
VLAB = {"none": "No verification", "citation_check": "Citation check", "devl": "DEVL (ours)"}
FLAB = {"correct": "Correct", "correct_bad_citation": "Correct, wrong citation",
        "hallucinated_fault": "Hallucinated fault", "misattributed_hardware": "Misattributed hardware",
        "false_normal": "False 'normal'"}
OUT_STYLE = {"asserted": ("white", ""), "escalated": ("0.80", ""), "abstained": ("white", "////"),
             "rejected": ("0.25", "")}


def _rows(path: Path):
    import gzip
    if not path.exists() and path.with_suffix(path.suffix + ".gz").exists():
        path = path.with_suffix(path.suffix + ".gz")
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt") as f:
        return [json.loads(l) for l in f]


def _save(fig, out: Path, name: str) -> List[Path]:
    out.mkdir(parents=True, exist_ok=True)
    ps = [out / f"{name}.pdf", out / f"{name}.png"]
    fig.savefig(ps[0], bbox_inches="tight")
    fig.savefig(ps[1], dpi=300, bbox_inches="tight")
    plt.close(fig)
    return ps


def outcome_by_family(run: Path, out: Path) -> List[Path]:
    m = json.loads((run / "metrics.json").read_text())
    counts = m["family_outcome_counts"]
    fams = [f for f in FLAB if f in counts]
    vers = ["none", "citation_check", "devl"]
    with plt.rc_context(BW):
        fig, ax = plt.subplots(figsize=(3.45, 3.9))
        y, ticks, labels = 0.0, [], []
        for f in fams:
            ax.text(0.0, y - 0.55, FLAB[f] + f"  (n = {sum(counts[f]['none'].values())})", ha="left", va="bottom",
                    fontsize=7, fontweight="bold")
            for v in vers:
                c = counts[f][v]
                n = sum(c.values())
                left = 0.0
                for o in ("asserted", "escalated", "abstained", "rejected"):
                    w = c[o] / n
                    if w:
                        fc, h = OUT_STYLE[o]
                        ax.barh(y, w, left=left, height=0.72, color=fc, hatch=h, edgecolor="black", linewidth=0.5)
                    left += w
                ticks.append(y)
                labels.append(VLAB[v])
                y += 1
            y += 1.0
        ax.set_yticks(ticks)
        ax.set_yticklabels(labels, fontsize=6.5)
        ax.invert_yaxis()
        ax.set_xlim(0, 1)
        ax.set_xlabel("Share of claims")
        ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
        handles = [plt.Rectangle((0, 0), 1, 1, fc=OUT_STYLE[o][0], hatch=OUT_STYLE[o][1], ec="black", lw=0.5)
                   for o in OUT_STYLE]
        ax.legend(handles, [o.capitalize() for o in OUT_STYLE], ncol=4, fontsize=6.5, loc="lower center",
                  bbox_to_anchor=(0.5, 1.0), handlelength=1.4, columnspacing=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        return _save(fig, out, "claim_outcomes_by_family")


def per_seed_rates(rows) -> Dict[str, Dict[float, List[float]]]:
    acc = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))  # (verifier, metric) -> (p,seed) -> counts
    for r in rows:
        key = (r["drop_p"], r["seed"])
        c = acc[r["verifier"]][key]
        passed = r["outcome"] in ("asserted", "escalated")
        if r["supported"]:
            c[0] += 1
            c[1] += r["outcome"] == "rejected"
        else:
            c[2] += 1
            c[3] += passed
    res: Dict[str, Dict[str, Dict[float, List[float]]]] = {}
    for v, d in acc.items():
        fr, up = defaultdict(list), defaultdict(list)
        for (p, _s), c in d.items():
            fr[p].append(c[1] / c[0])
            up[p].append(c[3] / c[2])
        res[v] = {"false_rejection": fr, "unsupported_pass": up}
    return res


def dropout_sweep(run: Path, out: Path) -> List[Path]:
    res = per_seed_rates(_rows(run / "claims_sweep.jsonl"))
    style = {"none": dict(ls=":", marker="", color="black"),
             "citation_check": dict(ls="--", marker="s", mfc="white", color="black"),
             "devl": dict(ls="-", marker="o", mfc="black", color="black")}
    with plt.rc_context(BW):
        fig, axes = plt.subplots(1, 2, figsize=(3.45, 2.2), sharex=True)
        for ax, key, title in ((axes[0], "unsupported_pass", "(a) Unsupported passed"),
                               (axes[1], "false_rejection", "(b) Supported rejected")):
            for v in ("none", "citation_check", "devl"):
                d = res[v][key]
                ps = sorted(d)
                mu = [mean(d[p]) for p in ps]
                sd = [pstdev(d[p]) if len(d[p]) > 1 else 0 for p in ps]
                ax.errorbar(ps, mu, yerr=sd, label=VLAB[v], ms=3.2, lw=0.9, capsize=1.5, elinewidth=0.5,
                            **style[v])
            ax.set_title(title, fontsize=7.5)
            ax.set_ylim(-0.03, 1.03)
            ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
            ax.set_xlabel("Dropout probability $p$")
            ax.set_xticks([0, 0.1, 0.2, 0.3, 0.4, 0.5])
            ax.tick_params(axis="x", labelsize=6.5)
            ax.grid(axis="y", lw=0.3, color="0.8")
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
        h, l = axes[0].get_legend_handles_labels()
        fig.legend(h, l, fontsize=6.5, loc="lower center", ncol=3, bbox_to_anchor=(0.5, 0.0))
        fig.subplots_adjust(left=0.13, right=0.98, top=0.88, bottom=0.33, wspace=0.35)
        return _save(fig, out, "sensor_dropout_sweep")


def sweep_table(run: Path) -> Dict[str, Dict[str, Dict[str, float]]]:
    res = per_seed_rates(_rows(run / "claims_sweep.jsonl"))
    return {v: {k: {str(p): [round(mean(x), 4), round(pstdev(x) if len(x) > 1 else 0.0, 4)]
                    for p, x in sorted(d.items())} for k, d in m.items()} for v, m in res.items()}
