# src/analyze_a3.py
# A3 (triangle-distribution-over-steps): turn the H3 assumption into evidence.
# For curvature- and random-init trajectories (dumped by diffsoup_train --traj_dir),
# at each captured step we build the distribution of soup triangles over GT
# *curvature* (each triangle -> curvature of its nearest GT point), then compute:
#   - KL(curv || rand)  and  1-D EMD(curv, rand) over the curvature axis
#   - curv-zone triangle %  (fraction of triangle mass in the top-33% curvature zone)
# H3 predicts curv starts curvature-heavy and both converge (KL/EMD -> small,
# zone% -> equal) within a few resampling events (~250 steps).
#
# Usage:
#   .venv\Scripts\python.exe src\analyze_a3.py --shape fandisk --seeds 0 1 2

from __future__ import annotations
import argparse, glob, os, sys, collections, json
import numpy as np
from scipy.spatial import cKDTree
from scipy.stats import wasserstein_distance

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import torch
from eval_geometry import mesh_pointcloud, local_curvature

A3DIR = os.path.join("output", "synth", "a3")
NBINS = 24


def gt_curv_field(shape, n=80000):
    """Dense GT samples + per-sample curvature (cached per shape)."""
    cache = os.path.join(A3DIR, f"_gtcurv_{shape}.npz")
    if os.path.exists(cache):
        z = np.load(cache); return z["P"], z["c"]
    ref = os.path.join("output", "synth", shape, "gt_mesh.ply")
    P, _ = mesh_pointcloud(ref, n)
    c = local_curvature(P)
    os.makedirs(A3DIR, exist_ok=True)
    np.savez(cache, P=P, c=c)
    return P, c


def tri_curv_dist(step_pt, tree, cgt, bins, thr):
    """Distribution of triangle mass over GT-curvature bins for one soup state.
    Returns (mass-weighted histogram, area-mass zone frac, COUNT zone frac)."""
    d = torch.load(step_pt, map_location="cpu", weights_only=False)
    V = d["V"].numpy().astype(np.float64); F = d["F"].numpy().astype(np.int64)
    tri = V[F]
    cen = tri.mean(1)
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    area = 0.5 * np.linalg.norm(np.cross(e1, e2), axis=1)
    w = np.clip(d["alpha"].numpy(), 0, 1) * area
    if w.sum() <= 0:
        w = area
    w = w / (w.sum() + 1e-12)
    _, idx = tree.query(cen)
    cv = cgt[idx]
    hist, _ = np.histogram(cv, bins=bins, weights=w)
    hist = hist / (hist.sum() + 1e-12)
    zone = float(w[cv >= thr].sum())               # area/alpha-weighted mass
    zone_cnt = float((cv >= thr).mean())            # raw triangle count
    return hist, zone, zone_cnt


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--shape", required=True)
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    args = ap.parse_args()

    P, cgt = gt_curv_field(args.shape)
    tree = cKDTree(P)
    bins = np.linspace(cgt.min(), cgt.max(), NBINS + 1)
    centers = 0.5 * (bins[:-1] + bins[1:])
    thr = np.percentile(cgt, 67)

    per_step = collections.defaultdict(lambda: collections.defaultdict(list))
    for s in args.seeds:
        cdir = os.path.join(A3DIR, f"{args.shape}_curvature_s{s}")
        rdir = os.path.join(A3DIR, f"{args.shape}_random_s{s}")
        steps = sorted(int(os.path.basename(p)[5:10])
                       for p in glob.glob(os.path.join(cdir, "step_*.pt")))
        for st in steps:
            cf = os.path.join(cdir, f"step_{st:05d}.pt")
            rf = os.path.join(rdir, f"step_{st:05d}.pt")
            if not (os.path.exists(cf) and os.path.exists(rf)):
                continue
            pc, zc, zcc = tri_curv_dist(cf, tree, cgt, bins, thr)
            pr, zr, zrc = tri_curv_dist(rf, tree, cgt, bins, thr)
            kl = float(np.sum(pc * np.log((pc + 1e-9) / (pr + 1e-9))))
            emd = float(wasserstein_distance(centers, centers, pc, pr))
            per_step[st]["kl"].append(kl)
            per_step[st]["emd"].append(emd)
            per_step[st]["zc"].append(zc)
            per_step[st]["zr"].append(zr)
            per_step[st]["zcc"].append(zcc)
            per_step[st]["zrc"].append(zrc)

    steps = sorted(per_step)
    rows = [{"step": st,
             "kl": float(np.mean(per_step[st]["kl"])), "kl_sd": float(np.std(per_step[st]["kl"])),
             "emd": float(np.mean(per_step[st]["emd"])), "emd_sd": float(np.std(per_step[st]["emd"])),
             "zone_curv": float(np.mean(per_step[st]["zc"])),
             "zone_rand": float(np.mean(per_step[st]["zr"])),
             "zone_curv_cnt": float(np.mean(per_step[st]["zcc"])),
             "zone_rand_cnt": float(np.mean(per_step[st]["zrc"]))} for st in steps]
    json.dump(rows, open(os.path.join(A3DIR, f"a3_{args.shape}.json"), "w"), indent=2)

    print(f"\nA3 {args.shape}: KL(curv||rand) & curv-zone% over steps (n={len(args.seeds)} seeds)")
    print(f"{'step':>6}{'KL':>10}{'EMD':>10}{'zone_curv%':>12}{'zone_rand%':>12}")
    for r in rows:
        print(f"{r['step']:6}{r['kl']:10.4f}{r['emd']:10.4f}"
              f"{r['zone_curv']*100:11.1f}%{r['zone_rand']*100:11.1f}%")

    _plot(args.shape, rows)


def _plot(shape, rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    st = [r["step"] for r in rows]
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.4))
    ax[0].plot(st, [r["kl"] for r in rows], "o-", label="KL(curv‖rand)")
    ax[0].plot(st, [r["emd"] for r in rows], "s--", label="EMD")
    ax[0].axvline(250, color="gray", ls=":", label="~250 steps (H3)")
    ax[0].set_xscale("symlog"); ax[0].set_xlabel("step")
    ax[0].set_ylabel("divergence between curv & rand triangle dist.")
    ax[0].set_title(f"{shape}: distribution divergence over training"); ax[0].legend(); ax[0].grid(alpha=0.3)
    ax[1].plot(st, [r["zone_curv_cnt"]*100 for r in rows], "o-", color="tab:red",
               label="curvature init (by count)")
    ax[1].plot(st, [r["zone_rand_cnt"]*100 for r in rows], "s-", color="tab:blue",
               label="random init (by count)")
    ax[1].plot(st, [r["zone_curv"]*100 for r in rows], "o--", color="tab:orange", alpha=0.7,
               label="curvature init (by area)")
    ax[1].axvline(250, color="gray", ls=":")
    ax[1].set_xscale("symlog"); ax[1].set_xlabel("step")
    ax[1].set_ylabel("% triangles in top-33% curvature zone")
    ax[1].set_title(f"{shape}: curv-zone triangle % (count concentration washes out)")
    ax[1].legend(fontsize=8); ax[1].grid(alpha=0.3)
    fig.tight_layout()
    out = f"output/figures/a3_{shape}.png"
    os.makedirs("output/figures", exist_ok=True)
    fig.savefig(out, dpi=130, bbox_inches="tight")
    print("[save]", out)


if __name__ == "__main__":
    main()
