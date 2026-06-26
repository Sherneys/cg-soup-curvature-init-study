# src/eval_registration.py
# Registration / ICP evaluation of a trained DiffSoup checkpoint against a
# reference surface mesh — the "impact" angle requested by the advisor:
# does curvature-guided allocation make ICP more reliable / accurate?
#
# Variance control (v2): the perturbation set is drawn from a FIXED global seed,
# independent of the soup sampling, so curv and rand (and every budget) are tested
# on the IDENTICAL set of perturbations -> a paired comparison, far less noise.
#
# Two modes:
#   single  (default)  : success/rot/trans/iters at one perturbation magnitude
#   --basin "5,10,..."  : success rate vs perturbation angle (convergence basin)
#
# Metrics: iters_to_converge, reg_rot_err_deg, reg_trans_err_pct, inlier_rmse_pct,
#          success_rate (rot err < 5 deg).
#
# Usage:
#   python src/eval_registration.py --ckpt <run>/final_params.pt `
#       --ref output\face_a2_head_continuous_200k.ply --trials 60 --max_deg 15
#   python src/eval_registration.py --ckpt ... --ref ... --basin 5,10,15,20,25,30

from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import open3d as o3d
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eval_geometry import soup_pointcloud, crop

PERT_SEED = 20260615           # fixed -> identical perturbations for every run (paired)


def to_pcd(P, normals=None):
    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(np.ascontiguousarray(P))
    if normals is not None:
        pcd.normals = o3d.utility.Vector3dVector(np.ascontiguousarray(normals))
    return pcd


def make_perturbations(n, max_deg, trans_frac):
    """Deterministic, run-independent perturbation set (paired across runs)."""
    rng = np.random.default_rng(PERT_SEED)
    out = []
    for _ in range(n):
        axis = rng.normal(size=3); axis /= np.linalg.norm(axis) + 1e-12
        ang = np.radians(rng.uniform(0.5 * max_deg, max_deg))
        R = o3d.geometry.get_rotation_matrix_from_axis_angle(axis * ang)
        td = rng.normal(size=3); td /= np.linalg.norm(td) + 1e-12
        T = np.eye(4); T[:3, :3] = R; T[:3, 3] = td * trans_frac
        out.append(T)
    return out


def icp_iters(src, tgt, max_corr, max_iter=60, tol_frac=1e-4, diag=1.0):
    T = np.eye(4); prev = np.inf; tol = tol_frac * diag
    method = o3d.pipelines.registration.TransformationEstimationPointToPlane()
    res = None
    for it in range(max_iter):
        res = o3d.pipelines.registration.registration_icp(
            src, tgt, max_corr, T, method,
            o3d.pipelines.registration.ICPConvergenceCriteria(max_iteration=1))
        T = res.transformation
        if abs(prev - res.inlier_rmse) < tol:
            return it + 1, T, res.inlier_rmse, res.fitness
        prev = res.inlier_rmse
    return max_iter, T, res.inlier_rmse, res.fitness


def run_trials(Ps, ref_pcd, diag, perts, max_corr):
    iters, rot_err, trans_err, rmse, succ = [], [], [], [], []
    for Tp in perts:
        src = to_pcd((Ps @ Tp[:3, :3].T) + Tp[:3, 3])
        it, T, ir, fit = icp_iters(src, ref_pcd, max_corr, diag=diag)
        E = T @ Tp
        ang = np.degrees(np.arccos(np.clip((np.trace(E[:3, :3]) - 1) / 2, -1, 1)))
        iters.append(it); rot_err.append(ang)
        trans_err.append(np.linalg.norm(E[:3, 3]) / diag * 100)
        rmse.append(ir / diag * 100); succ.append(ang < 5.0)
    return dict(
        iters_to_converge=float(np.mean(iters)),
        reg_rot_err_deg=float(np.mean(rot_err)),
        reg_trans_err_pct=float(np.mean(trans_err)),
        inlier_rmse_pct=float(np.mean(rmse)),
        success_rate=float(np.mean(succ)),
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ckpt", required=True)
    ap.add_argument("--ref", required=True)
    ap.add_argument("--trials", type=int, default=60)
    ap.add_argument("--samples", type=int, default=40000)
    ap.add_argument("--src_points", type=int, default=4000)
    ap.add_argument("--max_deg", type=float, default=15.0)
    ap.add_argument("--trans_pct", type=float, default=3.0, help="fixed translation, % of diag")
    ap.add_argument("--basin", default=None, help="comma list of rotation magnitudes (deg)")
    ap.add_argument("--seed", type=int, default=0, help="soup-sampling seed only")
    args = ap.parse_args()

    ckpt = torch.load(args.ckpt, map_location="cpu", weights_only=False)
    Ps, _ = soup_pointcloud(ckpt, args.samples, np.random.default_rng(args.seed))

    m = o3d.io.read_triangle_mesh(args.ref)
    m.compute_vertex_normals()
    ref_pcd = m.sample_points_uniformly(number_of_points=args.samples, use_triangle_normal=True)
    Pr = np.asarray(ref_pcd.points)
    diag = float(np.linalg.norm(Pr.max(0) - Pr.min(0)))
    max_corr = 0.08 * diag
    trans_frac = args.trans_pct / 100.0 * diag

    samp_rng = np.random.default_rng(args.seed + 1)
    if len(Ps) > args.src_points:
        Ps = Ps[samp_rng.choice(len(Ps), args.src_points, replace=False)]

    tag = os.path.basename(os.path.dirname(args.ckpt))
    if args.basin:
        mags = [float(x) for x in args.basin.split(",")]
        basin = []
        for mg in mags:
            perts = make_perturbations(args.trials, mg, trans_frac)
            r = run_trials(Ps, ref_pcd, diag, perts, max_corr)
            r["max_deg"] = mg
            basin.append(r)
            print(f"[basin] {tag} init={ckpt.get('init')} faces={ckpt['F'].shape[0]} "
                  f"deg={mg:.0f} success={r['success_rate']*100:.0f}% rotErr={r['reg_rot_err_deg']:.2f}")
        out = os.path.join(os.path.dirname(args.ckpt), "registration_basin.json")
        json.dump({"init": ckpt.get("init"), "seed": ckpt.get("seed"),
                   "faces": int(ckpt["F"].shape[0]), "trials": args.trials,
                   "trans_pct": args.trans_pct, "basin": basin}, open(out, "w"), indent=2)
        print(f"[save] {out}")
    else:
        perts = make_perturbations(args.trials, args.max_deg, trans_frac)
        res = run_trials(Ps, ref_pcd, diag, perts, max_corr)
        res.update(init=ckpt.get("init"), seed=ckpt.get("seed"),
                   faces=int(ckpt["F"].shape[0]), trials=args.trials, max_deg=args.max_deg)
        print(f"[reg] {tag} init={res['init']} faces={res['faces']} deg={args.max_deg:.0f}")
        print(f"   success={res['success_rate']*100:.0f}%  rotErr={res['reg_rot_err_deg']:.2f}  "
              f"transErr={res['reg_trans_err_pct']:.2f}%  iters={res['iters_to_converge']:.1f}")
        out = os.path.join(os.path.dirname(args.ckpt), "registration.json")
        json.dump(res, open(out, "w"), indent=2)
        print(f"[save] {out}")


if __name__ == "__main__":
    main()
