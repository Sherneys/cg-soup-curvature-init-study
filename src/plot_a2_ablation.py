# src/plot_a2_ablation.py — A2 ablation bar chart (Chamfer vs GT per density variant).
import glob, json, os, collections
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

rows = collections.defaultdict(lambda: collections.defaultdict(list))
for g in glob.glob("output/synth/a2_fandisk/*/geometry.json"):
    tag = os.path.basename(os.path.dirname(g))
    variant, fb, sd = tag.rsplit("_", 2)
    rows[int(fb[1:])][variant].append(json.load(open(g))["chamfer_pct"])

order = ["random", "uniform", "qem_only", "gauss_curv", "mean_curv",
         "curv_only", "a0.3", "a0.5", "a0.7"]
budgets = sorted(rows)
fig, axes = plt.subplots(1, len(budgets), figsize=(6.5 * len(budgets), 4.4))
if len(budgets) == 1:
    axes = [axes]
for ax, b in zip(axes, budgets):
    vs = [v for v in order if v in rows[b]]
    means = [np.mean(rows[b][v]) for v in vs]
    stds = [np.std(rows[b][v]) for v in vs]
    colors = ["tab:gray" if v in ("random", "uniform") else
              ("tab:green" if v == "a0.5" else "tab:blue") for v in vs]
    ax.bar(range(len(vs)), means, yerr=stds, capsize=4, color=colors)
    ax.set_xticks(range(len(vs)))
    ax.set_xticklabels([v + ("\n(default)" if v == "a0.5" else "") for v in vs],
                       rotation=45, ha="right", fontsize=8)
    ax.set_title(f"fandisk budget {b}", fontsize=10)
    ax.set_ylabel("Chamfer vs GT (%, lower=better)")
    lo = min(means) - max(stds) * 1.5
    ax.set_ylim(lo, max(means) + max(stds) * 1.5)
    ax.grid(True, axis="y", alpha=0.3)
fig.suptitle("A2: density-variant ablation on fandisk (3 seeds, ±std) — all variants overlap",
             fontsize=12)
fig.tight_layout()
os.makedirs("output/figures", exist_ok=True)
fig.savefig("output/figures/a2_ablation.png", dpi=130, bbox_inches="tight")
print("[save] output/figures/a2_ablation.png")
