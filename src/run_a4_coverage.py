# src/run_a4_coverage.py
# A4 (surface coverage): explain WHY curvature-guided init loses / ties at very
# low budget. Hypothesis "coverage collapse": curvature seeds cluster on high-
# curvature regions (creases/rims), starving flat regions -> parts of the GT
# surface are left uncovered, which hurts the ref->soup (coverage) Chamfer term.
#
# Reuses the already-trained synthetic checkpoints (no retraining). For each
# checkpoint it samples the GT surface and measures, per GT sample, the distance
# to the nearest soup point (the ref->soup term). Reports:
#   - coverage(tau) = fraction of GT within tau% of bbox diag of some soup point
#   - coverage split by GT curvature zone (high vs low) -> shows the collapse
# Also renders an "uncovered regions" map (curv vs rand) at the lowest budget.
#
# Usage:
#   .venv\Scripts\python.exe src\run_a4_coverage.py --shapes sphere torus fandisk `
#       --budgets 100 250 500 --seeds 0 1 2

from __future__ import annotations
import argparse, glob, json, os, sys, collections
import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import torch
from eval_geometry import soup_pointcloud, mesh_pointcloud, local_curvature

TAUS = [0.5, 1.0, 2.0, 3.0]          # % of bbox diagonal


def coverage_for(ckpt_path, ref_path, n_samples, rng):
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=False)
    Ps, _ = soup_pointcloud(ckpt, n_samples, rng)
    Pr, _ = mesh_pointcloud(ref_path, n_samples)
    diag = float(np.linalg.norm(Pr.max(0) - Pr.min(0)))
    d_r2s, _ = cKDTree(Ps).query(Pr)           # GT -> nearest soup  (coverage term)
    dn = d_r2s / diag * 100.0                   # % of diag
    cr = local_curvature(Pr)                    # GT surface-variation curvature
    hi = cr >= np.percentile(cr, 67)            # high-curvature zone
    lo = cr <= np.percentile(cr, 33)            # flat zone
    cov = {f"cov_tau{t}": float((dn < t).mean()) for t in TAUS}
    cov.update({f"cov_hi_tau{t}": float((dn[hi] < t).mean()) for t in TAUS})
    cov.update({f"cov_lo_tau{t}": float((dn[lo] < t).mean()) for t in TAUS})
    cov["mean_r2s_pct"] = float(dn.mean())
    return cov, Pr, dn


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--shapes", nargs="+", default=["sphere", "torus", "fandisk"])
    ap.add_argument("--budgets", nargs="+", type=int, default=[100, 250, 500])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument("--samples", type=int, default=60000)
    args = ap.parse_args()

    rows = collections.defaultdict(lambda: collections.defaultdict(list))
    viz = {}                                     # (shape,init)->(Pr,dn) at min budget
    minb = min(args.budgets)
    for shape in args.shapes:
        ref = os.path.join("output", "synth", shape, "gt_mesh.ply")
        for init in ("curvature", "random"):
            for b in args.budgets:
                for s in args.seeds:
                    ck = os.path.join("output", "synth", "runs",
                                      f"{shape}_{init}_f{b}_s{s}", "final_params.pt")
                    if not os.path.exists(ck):
                        continue
                    rng = np.random.default_rng(0)
                    cov, Pr, dn = coverage_for(ck, ref, args.samples, rng)
                    for k, v in cov.items():
                        rows[(shape, init, b)][k].append(v)
                    if b == minb and s == 0:
                        viz[(shape, init)] = (Pr, dn)
        print(f"[done] {shape}")

    # ---- table ----
    out = ["# A4 — surface coverage (reuse synth checkpoints). Coverage = % of GT",
           "surface within tau (% bbox diag) of a soup point. Higher = better coverage.\n"]
    out.append("| shape | budget | init | cov@1% | cov@2% | cov_hi@2% (creases) | cov_lo@2% (flat) | mean r2s% |")
    out.append("|---|---|---|---|---|---|---|---|")
    for shape in args.shapes:
        for b in args.budgets:
            for init in ("curvature", "random"):
                r = rows.get((shape, init, b))
                if not r:
                    continue
                m = {k: np.mean(v) for k, v in r.items()}
                out.append(f"| {shape} | {b} | {init} | {m['cov_tau1.0']*100:.1f}% "
                           f"| {m['cov_tau2.0']*100:.1f}% | {m['cov_hi_tau2.0']*100:.1f}% "
                           f"| {m['cov_lo_tau2.0']*100:.1f}% | {m['mean_r2s_pct']:.3f} |")
    os.makedirs("output/figures", exist_ok=True)
    open("output/figures/a4_coverage.md", "w", encoding="utf-8").write("\n".join(out) + "\n")
    print("\n".join(out))

    # ---- uncovered-region visualization at min budget ----
    _plot_uncovered(viz, args.shapes, minb)
    print("[save] output/figures/a4_coverage.md, a4_uncovered.png")


def _plot_uncovered(viz, shapes, budget, tau=2.0):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    shapes = [s for s in shapes if (s, "curvature") in viz]
    fig, axes = plt.subplots(2, len(shapes), figsize=(4.2 * len(shapes), 8))
    if len(shapes) == 1:
        axes = axes.reshape(2, 1)
    for col, shape in enumerate(shapes):
        for row, init in enumerate(["curvature", "random"]):
            Pr, dn = viz[(shape, init)]
            # project to 2 principal axes for a stable 2D view
            C = Pr - Pr.mean(0)
            _, _, Vt = np.linalg.svd(C, full_matrices=False)
            xy = C @ Vt[:2].T
            covered = dn < tau
            ax = axes[row][col]
            ax.scatter(xy[covered, 0], xy[covered, 1], s=1, c="#1f77b4", label="covered")
            ax.scatter(xy[~covered, 0], xy[~covered, 1], s=2, c="#d62728", label="uncovered")
            ax.set_aspect("equal"); ax.axis("off")
            ax.set_title(f"{shape} {init}\nuncovered={100*(~covered).mean():.1f}%", fontsize=9)
    fig.suptitle(f"A4: GT surface coverage at budget {budget} (red = uncovered, tau={tau}% diag)",
                 fontsize=12)
    fig.tight_layout()
    fig.savefig("output/figures/a4_uncovered.png", dpi=120, bbox_inches="tight")


if __name__ == "__main__":
    main()
