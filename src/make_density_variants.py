# src/make_density_variants.py
# A2 ablation: build a curvature-init .npz for each density variant from a mesh,
# so we can justify (or refute) the design choice rho = 0.5*C + 0.5*Q.
#
# Variants (all sample seeds ~ area*(floor + density), then per-point scales):
#   curv_only    : density = norm(curvedness)            (alpha=1)
#   qem_only     : density = norm(qem)                   (alpha=0)
#   a0.3/a0.5/a0.7: alpha*norm(curvedness)+(1-alpha)*norm(qem)
#   mean_curv    : density = norm(|H|),  H=(k1+k2)/2
#   gauss_curv   : density = norm(|K|),  K=k1*k2
#   uniform      : density = 0 everywhere (area-uniform seeds; a "random-on-surface"
#                  control that still uses the soup init path, not points3D)
# (the pure 'random' init is handled by diffsoup_train --init random.)
#
# Usage:
#   .venv\Scripts\python.exe src\make_density_variants.py `
#       --mesh output\synth\fandisk\gt_mesh.ply --out_dir output\synth\fandisk\variants
#   (gt_mesh.ply is already centered/normalized by make_synthetic_scene.py)

from __future__ import annotations
import argparse, os, sys
import numpy as np
import trimesh

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from curvature_density import (principal_curvatures, qem_vertex_cost,
                               smooth_scalar, normalize)
from curvature_init import sample_points_by_density, local_scales

VARIANTS = ["uniform", "qem_only", "curv_only", "a0.3", "a0.5", "a0.7",
            "mean_curv", "gauss_curv"]


def density_for(mesh, variant, n_rings=2, smooth_iters=10):
    k1, k2 = principal_curvatures(mesh, n_rings)
    if variant in ("curv_only", "a0.3", "a0.5", "a0.7"):
        curvedness = np.sqrt((k1 ** 2 + k2 ** 2) / 2)
        c = normalize(smooth_scalar(mesh, curvedness, smooth_iters))
    if variant in ("qem_only", "a0.3", "a0.5", "a0.7"):
        q = normalize(smooth_scalar(mesh, qem_vertex_cost(mesh), smooth_iters))

    if variant == "uniform":
        return np.zeros(len(mesh.vertices))
    if variant == "curv_only":
        return c
    if variant == "qem_only":
        return q
    if variant.startswith("a"):
        a = float(variant[1:])
        return a * c + (1 - a) * q
    if variant == "mean_curv":
        H = np.abs((k1 + k2) / 2.0)
        return normalize(smooth_scalar(mesh, H, smooth_iters))
    if variant == "gauss_curv":
        K = np.abs(k1 * k2)
        return normalize(smooth_scalar(mesh, K, smooth_iters))
    raise ValueError(variant)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mesh", required=True)
    ap.add_argument("--out_dir", required=True)
    ap.add_argument("--n_points", type=int, default=20000)
    ap.add_argument("--floor", type=float, default=0.05)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--variants", nargs="+", default=VARIANTS)
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    mesh = trimesh.load(args.mesh, process=True, force="mesh")
    print(f"[mesh] {args.mesh}: {len(mesh.vertices)} v, {len(mesh.faces)} f")

    for v in args.variants:
        dens = density_for(mesh, v)
        pts, dpt = sample_points_by_density(mesh, dens, args.n_points,
                                            floor=args.floor, seed=args.seed)
        scales = local_scales(pts, knn=3, factor=0.25)
        out = os.path.join(args.out_dir, f"{v}.npz")
        np.savez(out, points=pts.astype(np.float32),
                 scales=scales.astype(np.float32), density=dpt.astype(np.float32))
        print(f"  [{v:11}] density[min={dens.min():.3f} med={np.median(dens):.3f} "
              f"max={dens.max():.3f}] -> {out}")


if __name__ == "__main__":
    main()
