"""
Statistical analysis for paired method comparisons on the same scenarios.

* 95 % CIs: Wilson score interval for accuracy; paired percentile bootstrap
  (seeded) for accuracy and macro-F1 differences.
* Paired correctness: exact McNemar test (binomial on discordant pairs), with
  odds ratio b/c (Haldane-Anscombe 0.5 correction when a cell is 0).
* Paired latency: Wilcoxon signed-rank test with matched-pairs rank-biserial
  correlation as effect size.
Results are flagged ``exploratory`` when n < 30 or there are < 10 discordant pairs.
No multiple-comparison correction is applied here; report the number of tests.
"""

from __future__ import annotations

import math
from itertools import combinations
from typing import Any, Dict, List, Sequence

import numpy as np
from scipy import stats as st

from .metrics import classification


def wilson(k: int, n: int, z: float = 1.959963984540054):
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, c - h), min(1.0, c + h)]


def mcnemar_exact(a_correct: Sequence[bool], b_correct: Sequence[bool]) -> Dict[str, Any]:
    b = sum(x and not y for x, y in zip(a_correct, b_correct))   # A right, B wrong
    c = sum(y and not x for x, y in zip(a_correct, b_correct))   # B right, A wrong
    n = b + c
    p = 1.0 if n == 0 else float(st.binomtest(b, n, 0.5).pvalue)
    orr = (b + 0.5) / (c + 0.5) if (b == 0 or c == 0) else b / c
    return {"a_only_correct": b, "b_only_correct": c, "discordant": n, "p_value": p, "odds_ratio": orr}


def wilcoxon_paired(x: Sequence[float], y: Sequence[float]) -> Dict[str, Any]:
    d = np.asarray(x, float) - np.asarray(y, float)
    nz = d[d != 0]
    if nz.size == 0:
        return {"n_nonzero": 0, "p_value": None, "rank_biserial": 0.0, "median_difference": 0.0}
    res = st.wilcoxon(nz)
    ranks = st.rankdata(np.abs(nz))
    rpos, rneg = ranks[nz > 0].sum(), ranks[nz < 0].sum()
    return {"n_nonzero": int(nz.size), "statistic": float(res.statistic), "p_value": float(res.pvalue),
            "rank_biserial": float((rpos - rneg) / (rpos + rneg)), "median_difference": float(np.median(d))}


def bootstrap_diff(pa: List[Dict[str, Any]], pb: List[Dict[str, Any]], seed: int, n_boot: int = 2000):
    rng = np.random.default_rng(seed)
    n = len(pa)
    acc_d, f1_d = [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        ca, cb = classification([pa[i] for i in idx]), classification([pb[i] for i in idx])
        acc_d.append(ca["accuracy"] - cb["accuracy"])
        f1_d.append((ca["macro_f1"] or 0) - (cb["macro_f1"] or 0))
    q = lambda v: [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))]  # noqa: E731
    return {"accuracy_diff_ci95": q(acc_d), "macro_f1_diff_ci95": q(f1_d), "n_boot": n_boot}


def compare_methods(preds: List[Dict[str, Any]], seed: int, n_boot: int = 2000) -> Dict[str, Any]:
    by_m: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for p in preds:
        by_m.setdefault(p["method"], {})[p["scenario_id"]] = p
    methods = sorted(by_m)
    per_method = {}
    for m in methods:
        ps = list(by_m[m].values())
        k = sum(p.get("status") == "ok" and p["final_label"] == p["gt_label"] for p in ps)
        per_method[m] = {"n": len(ps), "accuracy_wilson_ci95": wilson(k, len(ps))}
    pairs = {}
    for a, b in combinations(methods, 2):
        common = sorted(set(by_m[a]) & set(by_m[b]))
        pa, pb = [by_m[a][s] for s in common], [by_m[b][s] for s in common]
        corr = lambda p: p.get("status") == "ok" and p["final_label"] == p["gt_label"]  # noqa: E731
        mc = mcnemar_exact([corr(p) for p in pa], [corr(p) for p in pb])
        lat = wilcoxon_paired([p["latency_ms"] for p in pa], [p["latency_ms"] for p in pb])
        pairs[f"{a} vs {b}"] = {
            "n_paired": len(common), "mcnemar": mc, "latency_wilcoxon": lat,
            "bootstrap": bootstrap_diff(pa, pb, seed, n_boot) if common else None,
            "exploratory": len(common) < 30 or mc["discordant"] < 10,
        }
    return {"per_method": per_method, "pairwise": pairs, "n_tests": 2 * len(pairs),
            "note": "Unadjusted p-values. Treat as exploratory when flagged; do not claim significance from "
                    "observed averages alone."}
