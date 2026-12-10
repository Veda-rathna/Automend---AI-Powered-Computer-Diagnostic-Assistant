"""
Reproducible research figures (PNG 300 dpi + PDF).

    python manage.py make_research_figures --experiment <experiment_id>
    python manage.py make_research_figures --static      # architecture / workflow diagrams + dataset figure

Data figures read only the recorded files of one experiment (predictions.jsonl,
manifest.json, metrics JSON). Each states n and the experiment id. Figures from
pipeline-test runs (mock LLMs) carry a visible "PIPELINE TEST - NOT RESULTS" mark.

Colours: fixed categorical order per method (validated for CVD separation; light
slots are below 3:1 contrast, so every bar carries a direct value label).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from .metrics import EXTRA_PRED, GT  # noqa: E402

METHOD_ORDER = ["A_rules", "B_single_llm", "C_multi_agent", "D_automend", "ABL3_D_llm_verifier", "ABL4_D_hybrid"]
METHOD_COLOR = dict(zip(METHOD_ORDER, ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]))
SOURCE_COLOR = {"synthetic_rule": "#257de0", "controlled_stress": "#f47230", "real_collected": "#00b894"}
TEXT, GRID = "#1f1f1f", "#d9d9d9"
SEQ = ["#ffffff", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

plt.rcParams.update({"font.size": 9, "axes.edgecolor": "#8a8a8a", "axes.labelcolor": TEXT, "xtick.color": TEXT,
                     "ytick.color": TEXT, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "pdf.fonttype": 42, "ps.fonttype": 42})


def _save(fig, out: Path, name: str, pipeline_test: bool = False) -> List[Path]:
    if pipeline_test:
        fig.text(0.5, 0.5, "PIPELINE TEST - NOT RESULTS", ha="center", va="center", fontsize=22,
                 color="#c0392b", alpha=0.25, rotation=20, transform=fig.transFigure)
    out.mkdir(parents=True, exist_ok=True)
    paths = [out / f"{name}.png", out / f"{name}.pdf"]
    fig.savefig(paths[0], dpi=300, bbox_inches="tight")
    fig.savefig(paths[1], bbox_inches="tight")
    plt.close(fig)
    return paths


def _methods(present) -> List[str]:
    return [m for m in METHOD_ORDER if m in present] + sorted(set(present) - set(METHOD_ORDER))


def _bar_labels(ax, bars, fmt="{:.2f}"):
    for b in bars:
        h = b.get_height()
        if h == h:  # not NaN
            ax.annotate(fmt.format(h), (b.get_x() + b.get_width() / 2, h), xytext=(0, 2),
                        textcoords="offset points", ha="center", va="bottom", fontsize=7, color=TEXT)


# --------------------------------------------------------------------------- static diagrams

def _box(ax, x, y, w, h, text, fc="#eef5fd", ec="#2370cd", fs=8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.01,rounding_size=0.015", fc=fc, ec=ec, lw=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=TEXT, wrap=True)


def _arrow(ax, a, b):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=9, lw=0.9, color="#5a5a5a"))


def _canvas(w=7.0, h=3.6):
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")
    return fig, ax


def architecture(out: Path) -> List[Path]:
    fig, ax = _canvas(9.0, 4.4)
    _box(ax, 0.01, 0.40, 0.13, 0.20, "Telemetry\ncollectors\n(psutil, WMI,\nLHM, research)", fs=7)
    _box(ax, 0.18, 0.40, 0.12, 0.20, "Telemetry\nadapter\nEV001-EV024\n+ availability", fs=7)
    _box(ax, 0.35, 0.74, 0.15, 0.12, "A: rule engine\n(thresholds-1.0)", fc="#f4f4f4", ec="#8a8a8a", fs=7)
    _box(ax, 0.35, 0.56, 0.15, 0.12, "B: single LLM\n(1 call)", fc="#f4f4f4", ec="#8a8a8a", fs=7)
    _box(ax, 0.35, 0.10, 0.15, 0.36, "C/D: orchestrator\n+ Hardware,\nSoftware,\nPerformance,\nNetwork agents\n(1 call each,\ntimeout, budget)", fs=7)
    _box(ax, 0.55, 0.10, 0.15, 0.36, "DEVL\n(D only)\ndeterministic\nrules, or\nLLM-only\n(Ablation 3)", fc="#fff4e5", ec="#d28e05", fs=7)
    _box(ax, 0.75, 0.10, 0.15, 0.36, "Recommendation\nagent\n+ safety filter\n(evidence-gated)", fs=7)
    _box(ax, 0.55, 0.60, 0.35, 0.22, "Provider layer\ncloud (Gemini) -> local LLM\ntimeout, bounded retry, provenance\nagents may fall back to rules (Ablation 4)",
         fc="#f4f4f4", ec="#8a8a8a", fs=7)
    _arrow(ax, (0.14, 0.50), (0.18, 0.50))
    for y in (0.80, 0.62, 0.28):
        _arrow(ax, (0.30, 0.50), (0.35, y))
    _arrow(ax, (0.50, 0.28), (0.55, 0.28))
    _arrow(ax, (0.70, 0.28), (0.75, 0.28))
    _arrow(ax, (0.50, 0.62), (0.55, 0.68))
    _arrow(ax, (0.46, 0.46), (0.58, 0.60))
    ax.text(0.01, 0.02, "All methods receive the same snapshot and user report; outputs are validated Findings (schema 1.0).",
            fontsize=7, color="#5a5a5a")
    ax.set_title("AutoMend research architecture", fontsize=10, color=TEXT, loc="left")
    return _save(fig, out, "system_architecture")


def agent_workflow(out: Path) -> List[Path]:
    fig, ax = _canvas(9.0, 2.6)
    steps = ["Validate\nsnapshot", "Select agents\n(available\nmetrics or\nreport keywords)",
             "Run agents\nsequentially,\ntimeout +\ncall budget", "Record\nAgentRun\n(ok, timeout,\nerror, invalid,\nskipped)",
             "Aggregate,\nrecord\nconflicts", "C: final label\nD: send to\nDEVL"]
    w, gap = 0.13, 0.035
    for i, s in enumerate(steps):
        x = 0.01 + i * (w + gap)
        _box(ax, x, 0.30, w, 0.46, s, fs=7)
        if i:
            _arrow(ax, (x - gap, 0.53), (x, 0.53))
    ax.text(0.01, 0.10, "One round only (no agent-to-agent conversation). Invalid JSON is recorded, never repaired.",
            fontsize=7, color="#5a5a5a")
    ax.set_title("Agent coordination workflow (Methods C and D)", fontsize=10, color=TEXT, loc="left")
    return _save(fig, out, "agent_coordination_workflow")


def devl_workflow(out: Path) -> List[Path]:
    fig, ax = _canvas(9.0, 3.4)
    checks = ["R1\ncited IDs exist", "R2\ncited evidence\navailable", "R3\ncited evidence\nrelevant",
              "R4\nrequired metrics\navailable?", "R5\nsupport rule met?", "R6\nnormal rule met?\n(contradiction)",
              "R7\nphysical fault from\nutilisation only?", "R8\nsafety or\ndata-loss risk?"]
    w, gap = 0.20, 0.045
    for i, c in enumerate(checks):
        x, y = 0.01 + (i % 4) * (w + gap), 0.58 - (i // 4) * 0.30
        _box(ax, x, y, w, 0.22, c, fs=7)
        if i % 4:
            _arrow(ax, (x - gap, y + 0.11), (x, y + 0.11))
    ax.text(0.01, 0.06, "Checks run R1 to R8 for every claim. Claim status: CONTRADICTED > UNSUPPORTED > INSUFFICIENT_EVIDENCE > PARTIALLY_VERIFIED > VERIFIED;\n"
            "HUMAN_REVIEW_REQUIRED overrides. Action: accept / qualify / reject / escalate. Original finding kept verbatim.",
            fontsize=7, color="#5a5a5a")
    ax.set_title("Diagnostic Evidence Verification Layer (deterministic, devl-det-1.0)", fontsize=10, color=TEXT,
                 loc="left")
    return _save(fig, out, "devl_workflow")


def dataset_distribution(records: List[Dict[str, Any]], out: Path, version: str) -> List[Path]:
    counts = Counter((r["ground_truth"]["label"], r["data_source"]) for r in records)
    sources = [s for s in SOURCE_COLOR if any(k[1] == s for k in counts)]
    fig, ax = plt.subplots(figsize=(7.0, 3.4))
    left = [0] * len(GT)
    for s in sources:
        vals = [counts.get((lb, s), 0) for lb in GT]
        bars = ax.barh(GT, vals, left=left, color=SOURCE_COLOR[s], label=s, height=0.6, edgecolor="white", linewidth=1)
        for b, v, l0 in zip(bars, vals, left):
            if v:
                ax.text(l0 + v / 2, b.get_y() + b.get_height() / 2, str(v), ha="center", va="center", fontsize=7,
                        color="white")
        left = [a + b for a, b in zip(left, vals)]
    ax.invert_yaxis()
    ax.set_xlabel("Scenarios (count)")
    ax.grid(axis="y", visible=False)
    if len(sources) > 1:
        ax.legend(frameon=False, fontsize=7.5, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    else:
        ax.text(1.0, -0.16, f"all records: {sources[0]}", transform=ax.transAxes, ha="right", fontsize=7.5)
    ax.set_title(f"AutoMend-PC v{version}: scenarios per class and data source (n={len(records)})",
                 fontsize=10, loc="left", color=TEXT)
    return _save(fig, out, f"class_distribution_v{version}")


# --------------------------------------------------------------------------- experiment figures

def load_experiment(results_root: Path, exp_id: str):
    raw = results_root / "raw" / exp_id
    preds = [json.loads(l) for l in open(raw / "predictions.jsonl", encoding="utf-8") if l.strip()]
    manifest = json.loads((raw / "manifest.json").read_text())
    metrics = json.loads((results_root / "metrics" / f"{exp_id}.json").read_text())["by_method"]
    stats_p = results_root / "statistical_analysis" / f"{exp_id}.json"
    stats = json.loads(stats_p.read_text()) if stats_p.exists() else {}
    return preds, manifest, metrics, stats


def confusion(metrics: Dict, method: str, exp_id: str, out: Path, test: bool) -> List[Path]:
    cm = metrics[method]["classification"]["confusion_matrix"]
    rows, cols = cm["rows_ground_truth"], cm["columns_predicted"]
    mat = [[cm["matrix"][r][c] for c in cols] for r in rows]
    n = sum(map(sum, mat))
    vmax = max(1, max(map(max, mat)))
    fig, ax = plt.subplots(figsize=(6.4, 5.0))
    from matplotlib.colors import ListedColormap
    im = ax.imshow(mat, cmap=ListedColormap(SEQ), vmin=0, vmax=vmax)
    for i, r in enumerate(mat):
        for j, v in enumerate(r):
            if v:
                ax.text(j, i, str(v), ha="center", va="center", fontsize=7,
                        color="white" if v > vmax * 0.55 else TEXT)
    ax.set_xticks(range(len(cols)), cols, rotation=60, ha="right", fontsize=7)
    ax.set_yticks(range(len(rows)), rows, fontsize=7)
    ax.set_xlabel("Predicted label")
    ax.set_ylabel("Ground-truth label")
    ax.grid(False)
    fig.colorbar(im, ax=ax, fraction=0.04, label="Scenarios (count)")
    ax.set_title(f"Confusion matrix: {method} (n={n})\n{exp_id}", fontsize=9, loc="left", color=TEXT)
    return _save(fig, out, f"{exp_id}_{method}", test)


def accuracy_f1(metrics, stats, ms, exp_id, out, test) -> List[Path]:
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2), sharey=True)
    n = metrics[ms[0]]["classification"]["n"]
    for ax, key, title in ((axes[0], "accuracy", "Accuracy (95% Wilson CI)"), (axes[1], "macro_f1", "Macro F1")):
        vals = [metrics[m]["classification"][key] or 0 for m in ms]
        bars = ax.bar(range(len(ms)), vals, color=[METHOD_COLOR.get(m, "#8a8a8a") for m in ms], width=0.6)
        if key == "accuracy" and stats.get("per_method"):
            for i, m in enumerate(ms):
                ci = stats["per_method"].get(m, {}).get("accuracy_wilson_ci95")
                if ci:
                    ax.plot([i, i], ci, color=TEXT, lw=1)
        _bar_labels(ax, bars)
        ax.set_xticks(range(len(ms)), ms, rotation=30, ha="right", fontsize=7)
        ax.set_ylim(0, 1.08)
        ax.set_title(title, fontsize=9, loc="left")
    axes[0].set_ylabel("Score (0-1)")
    fig.suptitle(f"Classification performance, test split (n={n} scenarios per method)\n{exp_id}", fontsize=9,
                 x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.84))
    return _save(fig, out, f"{exp_id}_accuracy_macro_f1", test)


def unsupported_claims(metrics, ms, exp_id, out, test) -> List[Path]:
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2), sharey=True)
    for ax, key, title in ((axes[0], "unsupported_output_rate", "Unsupported claims in output"),
                           (axes[1], "unsupported_claim_rejection_rate", "Unsupported claims rejected")):
        vals = [metrics[m]["evidence"][key] for m in ms]
        bars = ax.bar(range(len(ms)), [v if v is not None else float("nan") for v in vals],
                      color=[METHOD_COLOR.get(m, "#8a8a8a") for m in ms], width=0.6)
        _bar_labels(ax, bars)
        for i, v in enumerate(vals):
            if v is None:
                ax.text(i, 0.02, "n/a", ha="center", fontsize=7, color="#5a5a5a")
        ax.set_xticks(range(len(ms)), ms, rotation=30, ha="right", fontsize=7)
        ax.set_ylim(0, 1.08)
        ax.set_title(title, fontsize=9, loc="left")
    axes[0].set_ylabel("Proportion of claims")
    raw = {m: metrics[m]["evidence"]["raw_claims"] for m in ms}
    counts = ", ".join(f"{m.split('_')[0]}={n}" for m, n in raw.items())
    fig.suptitle(f"Claim-level evidence checks (raw claims: {counts}; n/a = no verifier)\n{exp_id}",
                 fontsize=8, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.84))
    return _save(fig, out, f"{exp_id}_unsupported_claims", test)


def latency(preds, ms, exp_id, out, test) -> List[Path]:
    data = [[p["latency_ms"] for p in preds if p["method"] == m] for m in ms]
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    bp = ax.boxplot(data, patch_artist=True, widths=0.5, showfliers=True,
                    medianprops={"color": TEXT, "lw": 1.2}, flierprops={"markersize": 3})
    for patch, m in zip(bp["boxes"], ms):
        patch.set_facecolor(METHOD_COLOR.get(m, "#8a8a8a"))
        patch.set_edgecolor("#5a5a5a")
    ax.set_yscale("log")
    ax.set_xticks(range(1, len(ms) + 1), ms, rotation=30, ha="right", fontsize=7)
    ax.set_ylabel("End-to-end latency per scenario (ms, log scale)")
    ax.set_title(f"Latency by method (n={len(data[0])} scenarios each)\n{exp_id}", fontsize=9, loc="left")
    return _save(fig, out, f"{exp_id}_latency", test)


def overhead(metrics, ms, exp_id, out, test) -> List[Path]:
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2))
    for ax, key, title, unit in ((axes[0], "cpu_time_ms_mean", "Process CPU time per scenario", "ms (mean)"),
                                 (axes[1], "peak_python_alloc_kb_max", "Peak Python allocation per scenario",
                                  "KiB (max)")):
        vals = [metrics[m]["performance"][key] or 0 for m in ms]
        bars = ax.bar(range(len(ms)), vals, color=[METHOD_COLOR.get(m, "#8a8a8a") for m in ms], width=0.6)
        _bar_labels(ax, bars, "{:.1f}")
        ax.set_xticks(range(len(ms)), ms, rotation=30, ha="right", fontsize=7)
        ax.set_ylabel(unit)
        ax.set_title(title, fontsize=9, loc="left")
    n = metrics[ms[0]]["performance"]["n"]
    fig.suptitle(f"Local computational overhead (n={n}; excludes remote LLM compute)\n{exp_id}", fontsize=9,
                 x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.84))
    return _save(fig, out, f"{exp_id}_cpu_memory_overhead", test)


def fallback(metrics, exp_id, out, test) -> Optional[List[Path]]:
    ms = [m for m in ("D_automend", "ABL4_D_hybrid") if m in metrics]
    if len(ms) < 2:
        return None
    labels = ["Success rate", "Accuracy", "Fallback rate"]
    vals = {m: [metrics[m]["performance"]["success_rate"] or 0, metrics[m]["classification"]["accuracy"] or 0,
                metrics[m]["performance"]["fallback_rate"] or 0] for m in ms}
    fig, ax = plt.subplots(figsize=(6.4, 3.2))
    w = 0.36
    for k, m in enumerate(ms):
        bars = ax.bar([i + (k - 0.5) * w for i in range(3)], vals[m], w * 0.94, color=METHOD_COLOR[m],
                      label="cloud-only (D)" if m == "D_automend" else "hybrid with rule fallback")
        _bar_labels(ax, bars)
    ax.set_xticks(range(3), labels)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("Proportion of scenarios")
    ax.legend(frameon=False, fontsize=7.5)
    n = metrics[ms[0]]["classification"]["n"]
    ax.set_title(f"Cloud-only vs hybrid fallback (n={n} each)\n{exp_id}", fontsize=9, loc="left")
    return _save(fig, out, f"{exp_id}_fallback_comparison", test)


def experiment_figures(results_root: Path, figures_root: Path, exp_id: str) -> List[Path]:
    preds, man, metrics, stats = load_experiment(results_root, exp_id)
    test = bool(man.get("pipeline_test_only"))
    ms = _methods(metrics.keys())
    out: List[Path] = []
    for m in ms:
        out += confusion(metrics, m, exp_id, figures_root / "confusion_matrices", test)
    out += accuracy_f1(metrics, stats, ms, exp_id, figures_root / "comparison_charts", test)
    out += unsupported_claims(metrics, ms, exp_id, figures_root / "comparison_charts", test)
    out += latency(preds, ms, exp_id, figures_root / "performance_charts", test)
    out += overhead(metrics, ms, exp_id, figures_root / "performance_charts", test)
    out += fallback(metrics, exp_id, figures_root / "performance_charts", test) or []
    return out


def static_figures(figures_root: Path, dataset_records: List[Dict[str, Any]], version: str) -> List[Path]:
    arch = figures_root / "architecture"
    return architecture(arch) + agent_workflow(arch) + devl_workflow(arch) + \
        dataset_distribution(dataset_records, figures_root / "dataset", version)
