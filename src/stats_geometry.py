# src/stats_geometry.py
# B1: Statistical re-analysis of the existing geometry matrix.
#
# Reads output/geo/{dataset}_{init}_f{budget}_s{seed}/geometry.json for
# dataset in {face,buddha}, init in {curv,rand}, budget in {100,250,500,1000},
# seed in {0,1,2}, and for each (dataset, budget, metric) reports:
#   - mean +/- std for curv and rand
#   - relative delta (curv vs rand), signed so that "improvement" is positive
#   - paired Wilcoxon signed-rank p (curv vs rand, by seed)
#   - paired t-test p
#   - Cohen's d (paired)
# It also pools curv-vs-rand differences across budgets/datasets to get a
# higher-n significance test, because n=3 seeds alone cannot reach p<0.05 on
# a Wilcoxon signed-rank test (min two-sided p with n=3 is 0.25).
#
# Lower-is-better for every metric here, so "curv improvement" = rand - curv.
#
# Usage:
#   .venv\Scripts\python.exe src\stats_geometry.py
#   (writes output/figures/geo_stats.md and prints a summary)

from __future__ import annotations

import json
import os
from itertools import product

import numpy as np
from scipy import stats

GEO_DIR = os.path.join("output", "geo")
DATASETS = ["face", "buddha"]
BUDGETS = [100, 250, 500, 1000]
SEEDS = [0, 1, 2]
METRICS = [
    ("chamfer_pct", "Chamfer (%)"),
    ("hausdorff95_pct", "Hausdorff-95 (%)"),
    ("normal_err_deg", "Normal err (deg)"),
    ("curv_pres_err", "Curv-pres err"),
]


def load(dataset, init, budget, seed):
    p = os.path.join(GEO_DIR, f"{dataset}_{init}_f{budget}_s{seed}", "geometry.json")
    if not os.path.exists(p):
        return None
    with open(p) as f:
        return json.load(f)


def collect(dataset, init, budget, key):
    """Per-seed values for one cell (None entries dropped)."""
    out = []
    for s in SEEDS:
        d = load(dataset, init, budget, s)
        out.append(None if d is None else float(d[key]))
    return out


def cohen_d_paired(diff):
    diff = np.asarray(diff, float)
    sd = diff.std(ddof=1)
    return float(diff.mean() / sd) if sd > 0 else float("nan")


def fmt_p(p):
    if p != p:
        return "  n/a"
    if p < 0.001:
        return "<.001"
    return f"{p:.3f}"


def cell_stats(dataset, budget, key):
    """Return dict of stats for one (dataset, budget, metric)."""
    curv = collect(dataset, "curv", budget, key)
    rand = collect(dataset, "rand", budget, key)
    pairs = [(c, r) for c, r in zip(curv, rand) if c is not None and r is not None]
    if len(pairs) < 2:
        return None
    c = np.array([p[0] for p in pairs])
    r = np.array([p[1] for p in pairs])
    # lower is better -> improvement of curv over rand = rand - curv
    diff = r - c
    rel = 100.0 * diff.mean() / r.mean() if r.mean() != 0 else float("nan")

    # Wilcoxon needs n>=1 non-zero diff; with n=3 it cannot reach p<0.05.
    try:
        w_p = stats.wilcoxon(c, r, zero_method="wilcox", alternative="two-sided").pvalue
    except ValueError:
        w_p = float("nan")
    try:
        t_p = stats.ttest_rel(c, r).pvalue
    except Exception:
        t_p = float("nan")

    return {
        "n": len(pairs),
        "curv_mean": c.mean(), "curv_std": c.std(ddof=1),
        "rand_mean": r.mean(), "rand_std": r.std(ddof=1),
        "abs_delta": diff.mean(),
        "rel_pct": rel,                 # +ve = curv better
        "wilcoxon_p": w_p,
        "ttest_p": t_p,
        "cohen_d": cohen_d_paired(diff),
        "diffs": diff.tolist(),
    }


def main():
    lines = []
    lines.append("# B1 — Statistical analysis of the geometry matrix\n")
    lines.append("Lower is better for every metric. **Δ% > 0 means curvature is better.**")
    lines.append("Pairing is by seed (s0/s1/s2). n=3 per cell.\n")
    lines.append("> Note: a Wilcoxon signed-rank test on n=3 paired samples has a")
    lines.append("> minimum two-sided p-value of 0.25 — it *cannot* reach p<0.05.")
    lines.append("> Per-cell Wilcoxon is therefore reported for completeness only; the")
    lines.append("> pooled tests at the bottom are where significance can actually appear.\n")

    pooled = {k: [] for k, _ in METRICS}          # all paired diffs, per metric
    pooled_mid = {k: [] for k, _ in METRICS}       # budgets 250-1000 only

    for key, label in METRICS:
        lines.append(f"\n## {label}\n")
        lines.append("| dataset | budget | curv (mean±sd) | rand (mean±sd) | Δ% (curv better) | Cohen d | Wilcoxon p | t-test p |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for dataset, budget in product(DATASETS, BUDGETS):
            st = cell_stats(dataset, budget, key)
            if st is None:
                continue
            lines.append(
                f"| {dataset} | {budget} | {st['curv_mean']:.3f}±{st['curv_std']:.3f} "
                f"| {st['rand_mean']:.3f}±{st['rand_std']:.3f} "
                f"| {st['rel_pct']:+.1f}% | {st['cohen_d']:+.2f} "
                f"| {fmt_p(st['wilcoxon_p'])} | {fmt_p(st['ttest_p'])} |"
            )
            pooled[key].extend(st["diffs"])
            if budget >= 250:
                pooled_mid[key].extend(st["diffs"])

    # ---- pooled significance (higher n) -------------------------------
    lines.append("\n\n## Pooled paired tests (all datasets × budgets × seeds)\n")
    lines.append("Sign of diff = (rand − curv); positive = curvature better. The Wilcoxon")
    lines.append("here pools every paired observation, so n is large enough to be meaningful.\n")
    lines.append("| metric | scope | n pairs | mean Δ | % pairs curv-better | Wilcoxon p | sign-test p |")
    lines.append("|---|---|---|---|---|---|---|")

    def pooled_row(key, label, scope, diffs):
        d = np.asarray(diffs, float)
        if len(d) < 3:
            return None
        n_pos = int((d > 0).sum())
        try:
            w_p = stats.wilcoxon(d, alternative="two-sided").pvalue
        except ValueError:
            w_p = float("nan")
        # two-sided sign test via binomial
        s_p = stats.binomtest(n_pos, len(d), 0.5).pvalue
        return (f"| {label} | {scope} | {len(d)} | {d.mean():+.4f} "
                f"| {100*n_pos/len(d):.0f}% | {fmt_p(w_p)} | {fmt_p(s_p)} |")

    for key, label in METRICS:
        for scope, diffs in (("all budgets", pooled[key]), ("budget≥250", pooled_mid[key])):
            row = pooled_row(key, label, scope, diffs)
            if row:
                lines.append(row)

    os.makedirs("output/figures", exist_ok=True)
    out = os.path.join("output", "figures", "geo_stats.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    text = "\n".join(lines)
    print(text)
    print(f"\n[save] {out}")


if __name__ == "__main__":
    main()
