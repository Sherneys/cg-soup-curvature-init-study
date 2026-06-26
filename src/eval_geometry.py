# src/eval_geometry.py
# Geometry-based evaluation of a trained DiffSoup checkpoint against a reference
# surface mesh. Complements the image metrics (PSNR/SSIM/LPIPS) requested by the
# advisor: do the triangles preserve *shape*, not just appearance?
#
# Metrics (all distances normalised by the reference bbox diagonal -> unit-free %):
#   - Chamfer distance        (mean of soup->ref and ref->soup nearest distances)
#   - Hausdorff distance       (95th-percentile, robust to a few outliers; + true max)
#   - Surface normal error     (mean angle between a soup point's triangle normal
#                               and the nearest reference normal, in degrees)
#   - Curvature preservation   (mean |curv_soup(p) - curv_ref(nn(p))|, local-PCA curvature)
#
# Soup -> point cloud: each base triangle is weighted by (mean alpha) x (area) and
# sampled in proportion, so transparent / tiny triangles contribute few points.
# This is a geometric proxy for the photometric soup; documented as such.
#
# Usage:
#   python src/eval_geometry.py --ckpt output\diffsoup_face_a2_curv_s0\final_params.pt `
#       --ref output\face_a2_head_continuous.ply --samples 60000
#   (optional: --crop_center X Y Z --crop_radius R   to restrict both clouds)

from __future__ import annotations

import argparse
import json
import os

import numpy as np
import open3d as o3d
import torch
from scipy.spatial import cKDTree


def soup_pointcloud(ckpt, n_samples, rng):
    """Sample points + per-point triangle normals from the soup, weighted by
    (mean alpha) x (triangle area)."""
    V = ckpt["V"].numpy().astype(np.float64)
    F = ckpt["F"].numpy().astype(np.int64)
    tri = V[F]                                            # (N,3,3)
    e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    fn = np.cross(e1, e2)
    area = 0.5 * np.linalg.norm(fn, axis=1)
    nrm = fn / (np.linalg.norm(fn, axis=1, keepdims=True) + 1e-12)
    alpha = ckpt["alpha_acc"].numpy().reshape(F.shape[0], -1).mean(1)
    alpha = np.clip(alpha, 0, 1)
    w = alpha * area
    w = w / (w.sum() + 1e-12)
    counts = rng.multinomial(n_samples, w)               # points per triangle
    pts, nns = [], []
    for fi in np.nonzero(counts)[0]:
        k = counts[fi]
        r1, r2 = rng.random(k), rng.random(k)
        sq = np.sqrt(r1)
        a = 1 - sq; b = sq * (1 - r2); c = sq * r2
        P = a[:, None] * tri[fi, 0] + b[:, None] * tri[fi, 1] + c[:, None] * tri[fi, 2]
        pts.append(P); nns.append(np.tile(nrm[fi], (k, 1)))
    return np.concatenate(pts), np.concatenate(nns)


def mesh_pointcloud(ref_path, n_samples):
    m = o3d.io.read_triangle_mesh(ref_path)
    m.compute_vertex_normals()
    pcd = m.sample_points_uniformly(number_of_points=n_samples, use_triangle_normal=True)
    P = np.asarray(pcd.points)
    Nn = np.asarray(pcd.normals)
    return P, Nn


def local_curvature(P, k=24):
    """Surface variation curvature: lambda0 / (lambda0+lambda1+lambda2) via local PCA."""
    tree = cKDTree(P)
    _, idx = tree.query(P, k=k)
    curv = np.empty(len(P))
    for i in range(len(P)):
        Q = P[idx[i]] - P[idx[i]].mean(0)
        ev = np.linalg.eigvalsh(Q.T @ Q / k)
        curv[i] = ev[0] / (ev.sum() + 1e-12)
    return curv


def crop(P, N, center, radius):
    d = np.linalg.norm(P - np.asarray(center), axis=1)
    keep = d <= radius
    return P[keep], N[keep]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--ref", required=True, help="reference surface mesh (.ply)")
    ap.add_argument("--samples", type=int, default=60000)
    ap.add_argument("--crop_center", type=float, nargs=3, default=None)
    ap.add_argument("--crop_radius", type=float, default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=None, help="json output (default: <ckpt dir>/geometry.json)")
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)

    ckpt = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    Ps, Ns = soup_pointcloud(ckpt, args.samples, rng)
    Pr, Nr = mesh_pointcloud(args.ref, args.samples)

    if args.crop_center is not None and args.crop_radius is not None:
        Ps, Ns = crop(Ps, Ns, args.crop_center, args.crop_radius)
        Pr, Nr = crop(Pr, Nr, args.crop_center, args.crop_radius)

    # scale normaliser: reference bbox diagonal
    diag = float(np.linalg.norm(Pr.max(0) - Pr.min(0)))

    tree_r = cKDTree(Pr)
    tree_s = cKDTree(Ps)
    d_s2r, idx_s2r = tree_r.query(Ps)          # soup -> ref
    d_r2s, _ = tree_s.query(Pr)                # ref  -> soup

    chamfer = (d_s2r.mean() + d_r2s.mean()) / diag
    hausdorff95 = max(np.percentile(d_s2r, 95), np.percentile(d_r2s, 95)) / diag
    hausdorff = max(d_s2r.max(), d_r2s.max()) / diag

    # normal error: soup normal vs nearest ref normal (orientation-agnostic)
    cosang = np.abs(np.sum(Ns * Nr[idx_s2r], axis=1).clip(-1, 1))
    normal_err_deg = float(np.degrees(np.arccos(cosang)).mean())

    # curvature preservation: soup vs ref-at-nearest
    cs = local_curvature(Ps)
    cr = local_curvature(Pr)
    curv_err = float(np.abs(cs - cr[idx_s2r]).mean())

    res = {
        "ckpt": os.path.abspath(args.ckpt),
        "ref": os.path.abspath(args.ref),
        "init": ckpt.get("init"), "seed": ckpt.get("seed"),
        "faces": int(ckpt["F"].shape[0]), "samples": int(len(Ps)),
        "bbox_diag": diag,
        "chamfer_pct": float(chamfer * 100),
        "chamfer_s2r_pct": float(d_s2r.mean() / diag * 100),
        "chamfer_r2s_pct": float(d_r2s.mean() / diag * 100),
        "hausdorff95_pct": float(hausdorff95 * 100),
        "hausdorff_pct": float(hausdorff * 100),
        "normal_err_deg": normal_err_deg,
        "curv_pres_err": curv_err,
    }
    print(f"[geom] {os.path.basename(os.path.dirname(args.ckpt))} "
          f"init={res['init']} faces={res['faces']}")
    print(f"   Chamfer={res['chamfer_pct']:.3f}%  (s2r={res['chamfer_s2r_pct']:.3f} "
          f"r2s={res['chamfer_r2s_pct']:.3f})  Hausdorff95={res['hausdorff95_pct']:.3f}%")
    print(f"   NormalErr={res['normal_err_deg']:.2f} deg  CurvPresErr={res['curv_pres_err']:.5f}")

    out = args.out or os.path.join(os.path.dirname(args.ckpt), "geometry.json")
    with open(out, "w") as f:
        json.dump(res, f, indent=2)
    print(f"[save] {out}")


if __name__ == "__main__":
    main()
