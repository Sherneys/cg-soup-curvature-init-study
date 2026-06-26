# src/plot_synth_a1.py — A1 figure: curv vs rand Chamfer per synthetic shape.
import glob, json, os, collections
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

data = collections.defaultdict(lambda: collections.defaultdict(list))
for g in glob.glob("output/synth/runs/*/geometry.json"):
    shape, init, fb, sd = os.path.basename(os.path.dirname(g)).split("_")
    data[(shape, init)][int(fb[1:])].append(json.load(open(g))["chamfer_pct"])

shapes = ["sphere", "torus", "fandisk"]
titles = ["Sphere (control: constant curvature)",
          "Torus (smooth varying curvature)",
          "Fandisk (sharp creases)"]
fig, axes = plt.subplots(1, 3, figsize=(15, 4.2))
for ax, shape, title in zip(axes, shapes, titles):
    for init, color, mk in [("curvature", "tab:red", "o"), ("random", "tab:blue", "s")]:
        bs = sorted(data[(shape, init)])
        mean = [np.mean(data[(shape, init)][b]) for b in bs]
        std = [np.std(data[(shape, init)][b]) for b in bs]
        ax.errorbar(bs, mean, yerr=std, marker=mk, color=color, capsize=3,
                    label="curvature" if init == "curvature" else "random")
    ax.set_xscale("log"); ax.set_xticks([100, 250, 500, 1000])
    ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax.set_title(title, fontsize=10); ax.set_xlabel("triangle budget")
    ax.grid(True, alpha=0.3)
    if shape == "sphere":
        ax.set_ylabel("Chamfer vs TRUE GT (%, lower better)")
    ax.legend(fontsize=9)
fig.suptitle("A1: Curvature-guided vs Random init against analytic Ground Truth (3 seeds, ±std)",
             fontsize=12)
fig.tight_layout()
out = "output/figures/synth_a1_chamfer.png"
os.makedirs("output/figures", exist_ok=True)
fig.savefig(out, dpi=130, bbox_inches="tight")
print("[save]", out)
