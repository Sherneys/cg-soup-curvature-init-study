# src/stats_synth.py
# A1 analysis: curvature vs random against TRUE analytic GT (synthetic shapes).
# Mirrors src/stats_geometry.py (Wilcoxon, Cohen's d, paired t, std) but on
# output/synth/runs/<shape>_<init>_f<budget>_s<seed>/geometry.json.
#
# Sphere is the CONTROL (constant curvature -> curv≈uniform≈random expected).
# Torus + Fandisk are DISCRIMINATIVE (curvature varies; fandisk has sharp creases).
#
# Usage: .venv\Scripts\python.exe src\stats_synth.py

from __future__ import annotations
import glob, json, os, collections
import numpy as np
from scipy import stats

METRICS = [("chamfer_pct", "Chamfer (%)"),
           ("hausdorff95_pct", "Hausdorff-95 (%)"),
           ("normal_err_deg", "Normal err (deg)"),
           ("curv_pres_err", "Curv-pres err")]
SHAPES = ["sphere", "torus", "fandisk"]
DISCRIM = ["torus", "fandisk"]


def load():
    data = collections.defaultdict(lambda: collections.defaultdict(dict))
    for g in glob.glob("output/synth/runs/*/geometry.json"):
        shape, init, fb, sd = os.path.basename(os.path.dirname(g)).split("_")
        d = json.load(open(g))
        data[(shape, int(fb[1:]))].setdefault(init, []).append((int(sd[1:]), d))
    return data


def paired(cell):
    """Return per-metric paired (curv, rand) arrays ordered by seed."""
    out = {}
    cur = {s: d for s, d in cell.get("curvature", [])}
    ran = {s: d for s, d in cell.get("random", [])}
    seeds = sorted(set(cur) & set(ran))
    for key, _ in METRICS:
        out[key] = (np.array([cur[s][key] for s in seeds]),
                    np.array([ran[s][key] for s in seeds]))
    return out, seeds


def fmt_p(p):
    return "  n/a" if p != p else ("<.001" if p < 0.001 else f"{p:.3f}")


def main():
    data = load()
    budgets = sorted({b for (_, b) in data})
    lines = ["# A1 — Synthetic Ground-Truth results (curv vs random, TRUE GT)\n",
             "Lower is better. Δ%>0 = curvature better. Pairing by seed, n=3.",
             "Sphere = control (curv≈random expected). Torus/Fandisk = discriminative.\n"]

    pooled = {k: collections.defaultdict(list) for k, _ in METRICS}  # scope->diffs

    for key, label in METRICS:
        lines.append(f"\n## {label}\n")
        lines.append("| shape | budget | curv (mean±sd) | rand (mean±sd) | Δ% | Cohen d | t-test p |")
        lines.append("|---|---|---|---|---|---|---|")
        for shape in SHAPES:
            for b in budgets:
                cell = data.get((shape, b))
                if not cell:
                    continue
                pr, seeds = paired(cell)
                c, r = pr[key]
                if len(c) < 2:
                    continue
                diff = r - c                       # +ve = curv better
                rel = 100 * diff.mean() / r.mean() if r.mean() else float("nan")
                d = diff.mean() / diff.std(ddof=1) if diff.std(ddof=1) > 0 else float("nan")
                tp = stats.ttest_rel(c, r).pvalue
                lines.append(f"| {shape} | {b} | {c.mean():.3f}±{c.std(ddof=1):.3f} "
                             f"| {r.mean():.3f}±{r.std(ddof=1):.3f} | {rel:+.1f}% | {d:+.2f} | {fmt_p(tp)} |")
                pooled[key]["all"].extend(diff)
                if shape in DISCRIM:
                    pooled[key]["discrim"].extend(diff)
                    if b >= 250:
                        pooled[key]["discrim_mid"].extend(diff)

    lines.append("\n\n## Pooled paired tests\n")
    lines.append("'discrim' = torus+fandisk; 'discrim_mid' = those at budget≥250.\n")
    lines.append("| metric | scope | n | mean Δ | %curv-better | Wilcoxon p | sign p |")
    lines.append("|---|---|---|---|---|---|---|")
    for key, label in METRICS:
        for scope in ("all", "discrim", "discrim_mid"):
            d = np.array(pooled[key][scope], float)
            if len(d) < 3:
                continue
            npos = int((d > 0).sum())
            try:
                wp = stats.wilcoxon(d, alternative="two-sided").pvalue
            except ValueError:
                wp = float("nan")
            sp = stats.binomtest(npos, len(d), 0.5).pvalue
            lines.append(f"| {label} | {scope} | {len(d)} | {d.mean():+.4f} "
                         f"| {100*npos/len(d):.0f}% | {fmt_p(wp)} | {fmt_p(sp)} |")

    os.makedirs("output/figures", exist_ok=True)
    out = "output/figures/synth_stats.md"
    open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    print(f"\n[save] {out}")


if __name__ == "__main__":
    main()
