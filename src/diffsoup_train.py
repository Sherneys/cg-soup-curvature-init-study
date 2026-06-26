# src/diffsoup_train.py
# DiffSoup training with switchable initialization (S2/S3 of CG-Soup).
#
# Adapted from diffsoup/examples/01_mip360.py (Tojo et al., CVPR 2026).
# Identical training loop/losses/resampling; the only change is the
# `--init` switch in the geometry section:
#   --init random     original behavior (FPS + random subsample of points3D)
#   --init curvature  load seeds + per-point scales from curvature_init.py
#
# Usage:
#   $env:PYTHONUTF8 = "1"
#   python src\diffsoup_train.py --scene_root output\buddha_sfm\dense `
#       --init curvature --init_npz output\mesh_coarse_curv_init.npz `
#       --downscale 4 --batch_size 2 --out_dir output\diffsoup_buddha_curv
#
# Requires the diffsoup repo for its example utils; location taken from the
# DIFFSOUP_ROOT env var (default D:\Project\diffsoup).

from __future__ import annotations

import argparse
import csv
import os
import random
import sys
import time
from typing import List, Optional

_DIFFSOUP_ROOT = os.environ.get("DIFFSOUP_ROOT", r"D:\Project\diffsoup")
sys.path.insert(0, os.path.join(_DIFFSOUP_ROOT, "examples"))

import imageio.v2 as iio
import matplotlib.pyplot as plt
import numpy as np
import open3d as o3d
import torch
from pytorch_msssim import ssim
from scipy.spatial import cKDTree
from torch.optim import Adam
from tqdm.auto import tqdm

import diffsoup as ds
from utils import (
    load_mipnerf360_scene,
    mvp_from_K_Tcw,
    read_points3D,
    project_vertices,
    psnr_fn,
    exp_decay_mult,
    count_visible_triangles,
    build_keep_map,
    split_edges_from_training_views,
)

# ── Reproducibility ──────────────────────────────────────────────────

SEED = 0
np.random.seed(SEED)
random.seed(SEED)
torch.manual_seed(SEED)
torch.cuda.manual_seed_all(SEED)


# ── Normal-consistency regularizer (CG-Soup S3) ──────────────────────
#   Triangle soup has no shared edges, so smoothness is enforced on the
#   k nearest triangles by centroid: penalize 1 - |cos| between face
#   normals (|.| because soup winding order is arbitrary).

def face_normals(V: torch.Tensor, F: torch.Tensor) -> torch.Tensor:
    tri = V[F.long()]
    n = torch.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0], dim=-1)
    return torch.nn.functional.normalize(n, dim=-1, eps=1e-8)


def build_face_knn(V: torch.Tensor, F: torch.Tensor, k: int) -> torch.Tensor:
    with torch.no_grad():
        c = V[F.long()].mean(dim=1).detach().cpu().numpy()
    _, idx = cKDTree(c).query(c, k=k + 1)
    return torch.from_numpy(idx[:, 1:].astype(np.int64)).to(V.device)


# ── Object masks (head-only training) ────────────────────────────────

def load_view_masks(mask_dir: str, frames, device) -> torch.Tensor:
    """(N, H, W, 1) float masks matching frames by image basename."""
    ms = []
    for fr in frames:
        stem = os.path.splitext(os.path.basename(fr["img_path"]))[0]
        m = iio.imread(os.path.join(mask_dir, f"{stem}.png"))
        if m.ndim == 3:
            m = m[..., 0]
        ms.append(torch.from_numpy((m > 127).astype(np.float32)).to(device))
    return torch.stack(ms, dim=0).unsqueeze(-1)


def masked_psnr(pred: torch.Tensor, gt: torch.Tensor, m: torch.Tensor) -> float:
    mse = (((pred - gt) ** 2) * m).sum() / (m.sum() * 3).clamp(min=1.0)
    return float((-10.0 * torch.log10(mse)).item())


def mask_bbox_crop(pred: torch.Tensor, gt: torch.Tensor, m: torch.Tensor, margin: int = 8):
    """Crop (H,W,*) tensors to the mask bounding box for SSIM/LPIPS."""
    ys, xs = torch.where(m[..., 0] > 0.5)
    if len(ys) == 0:
        return pred, gt
    y0, y1 = max(0, ys.min().item() - margin), min(m.shape[0], ys.max().item() + margin + 1)
    x0, x1 = max(0, xs.min().item() - margin), min(m.shape[1], xs.max().item() + margin + 1)
    mm = m[y0:y1, x0:x1]
    return pred[y0:y1, x0:x1] * mm, gt[y0:y1, x0:x1] * mm


# ── Convergence tracking (CG-Soup S3 ext: convergence-time KPI) ───────
#   Periodic test-set eval during training, so we can measure steps/time
#   to reach a target PSNR — the KPI the proposal lists but earlier runs
#   never logged. Render path mirrors the final eval exactly (masked when
#   masks are given, stochastic=False).

def eval_test_metrics(test_frames, V, F, feat_src, alpha_src, color_mlp,
                      Rmin, Rmax, feat_dim, K, H, W, z_near, z_far, flip_z,
                      device, test_masks=None):
    """Mean test PSNR/SSIM at the current model state."""
    psnrs, ssims = [], []
    with torch.no_grad():
        alpha_acc = ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid()
        feat_acc = ds.accumulate_to_level(Rmin, Rmax, feat_src).sigmoid()
        for i, fr in enumerate(test_frames):
            MVP = mvp_from_K_Tcw(
                K, fr["Tcw"], (H, W), z_near=z_near, z_far=z_far, flip_z=flip_z,
            ).unsqueeze(0)
            MVP_inv = torch.inverse(MVP).contiguous()
            V_clip = project_vertices(V, MVP)
            rast_out = ds.rasterize_multires_triangle_alpha(
                (H, W), V_clip, F, level=Rmax, alpha_src=alpha_acc, stochastic=False,
            )
            feat = ds.multires_triangle_color(
                rast_out, level=Rmax, feat=feat_acc,
            ).view(-1, H, W, feat_dim)
            feat = torch.cat([feat, ds.encode_view_dir_sh2(rast_out, MVP_inv)], dim=-1)
            color = color_mlp.forward(feat, mask=rast_out[..., -1] > 0).view(1, H, W, 3)
            pred = color.squeeze(0).clamp(0, 1)
            gt = fr["image"].clamp(0, 1)
            if test_masks is not None:
                tm = test_masks[i]
                psnrs.append(masked_psnr(pred, gt, tm))
                pc, gc = mask_bbox_crop(pred, gt, tm)
                ssims.append(float(ssim(
                    gc.permute(2, 0, 1).unsqueeze(0), pc.permute(2, 0, 1).unsqueeze(0),
                    data_range=1.0).item()))
            else:
                psnrs.append(float(psnr_fn(pred, gt).item()))
                ssims.append(float(ssim(
                    gt.permute(2, 0, 1).unsqueeze(0), pred.permute(2, 0, 1).unsqueeze(0),
                    data_range=1.0).item()))
    return float(np.mean(psnrs)), float(np.mean(ssims))


# ── Initialization variants ──────────────────────────────────────────

def init_soup_random(scene_root: str, device, crop_center=None, crop_radius=None) -> tuple[torch.Tensor, torch.Tensor]:
    """Original 01_mip360.py init: FPS 10k + random 5k from COLMAP points3D."""
    xyz_np = read_points3D(scene_root)
    print(f"[points3D] loaded original {xyz_np.shape[0]:,} points")
    if crop_center is not None and crop_radius is not None:
        d = np.linalg.norm(xyz_np - np.asarray(crop_center), axis=1)
        xyz_np = xyz_np[d <= crop_radius]
        print(f"[crop] points3D within r={crop_radius}: {len(xyz_np):,}")
    N_total = xyz_np.shape[0]

    sel = np.random.choice(xyz_np.shape[0], min(5_000, N_total), replace=False)
    xyz_sel = xyz_np[sel]

    pcd = o3d.geometry.PointCloud()
    pcd.points = o3d.utility.Vector3dVector(xyz_np)
    pcd_down = pcd.farthest_point_down_sample(min(10_000, N_total))
    xyz_np = np.asanyarray(pcd_down.points)

    xyz_np = np.concatenate([xyz_np, xyz_sel], axis=0)
    # Drop duplicate seeds: when cropped points3D < 10k, FPS returns all points
    # and the random subsample overlaps it, so the concat duplicates rows. Those
    # zero-distance pairs drive nn_spacing(mean) -> 0 -> zero-area triangles ->
    # an empty render. De-duplicating keeps the scale well-defined.
    xyz_np = np.unique(xyz_np, axis=0)

    spacing = 0.25 * ds.nn_spacing(xyz_np, reduction="mean")

    print(f"[points3D] using {len(xyz_np):,} / {N_total:,} points (random/FPS subsample)")
    xyz = torch.from_numpy(xyz_np).to(device=device, dtype=torch.float32)
    return ds.triangle_soup_from_points(xyz, scale=spacing)


def init_soup_curvature(init_npz: str, device) -> tuple[torch.Tensor, torch.Tensor]:
    """CG-Soup init: density-sampled seeds with per-point triangle scales."""
    data = np.load(init_npz)
    pts, scales = data["points"], data["scales"]
    print(f"[curv-init] {pts.shape[0]:,} seeds from {init_npz}")
    print(f"[curv-init] scale min={scales.min():.5f} median={np.median(scales):.5f} max={scales.max():.5f}")

    xyz = torch.from_numpy(pts).to(device=device, dtype=torch.float32)
    V, F = ds.triangle_soup_from_points(xyz, scale=1.0)
    # shrink each unit triangle around its centroid to its per-point scale
    c = xyz.repeat_interleave(3, dim=0)
    s = torch.from_numpy(scales).to(device=device, dtype=torch.float32).repeat_interleave(3)[:, None]
    V = c + (V - c) * s
    return V, F


# ── Main ─────────────────────────────────────────────────────────────

def main(
    scene_root: str,
    batch_size: int = 4,
    steps: int = 10_000,
    downscale: int = 4,
    flip_z: bool = True,
    out_dir: Optional[str] = None,
    init: str = "random",
    init_npz: Optional[str] = None,
    max_faces: int = 15_000,
    seed: int = SEED,
    reg_normal: float = 0.0,
    reg_knn: int = 4,
    masks: Optional[str] = None,
    crop_center=None,
    crop_radius: Optional[float] = None,
    eval_every: int = 0,
    traj_dir: Optional[str] = None,
    traj_schedule: Optional[str] = None,
):
    np.random.seed(seed)
    random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    scene_name = os.path.basename(os.path.normpath(scene_root))
    if out_dir is None:
        out_dir = os.path.join("./results/diffsoup_train", f"{scene_name}_{init}")
    os.makedirs(out_dir, exist_ok=True)

    # ── Load data ────────────────────────────────────────────────────

    train_data = load_mipnerf360_scene(
        scene_root, split="train", downscale=downscale, device=device,
    )
    K, H, W = train_data["K"], train_data["H"], train_data["W"]
    frames = train_data["frames"]
    N_train = len(frames)
    print(f"[views] train={N_train}  folder={train_data['folder']} size={H}x{W}")

    # ── Geometry: triangle soup (init switch) ────────────────────────

    if init == "curvature":
        if not init_npz:
            raise SystemExit("--init curvature requires --init_npz (from src/curvature_init.py)")
        V_single, F = init_soup_curvature(init_npz, device)
    else:
        V_single, F = init_soup_random(scene_root, device, crop_center, crop_radius)
    print(f"[soup] initial faces={F.shape[0]:,}")

    train_masks = None
    if masks:
        train_masks = load_view_masks(masks, frames, device)
        assert train_masks.shape[1:3] == (H, W), \
            f"mask size {tuple(train_masks.shape[1:3])} != image size {(H, W)} — regenerate masks at this downscale"
        print(f"[masks] loaded {train_masks.shape[0]} train masks from {masks}")

    # ── Feature buffers ──────────────────────────────────────────────
    #   Rmin, Rmax: multi-resolution level range.  Both colour and opacity
    #   features share the same range and are lifted together at step 5 000.

    Rmin, Rmax = 0, 0
    feat_dim = 7

    feat_src = ds.build_multires_triangle_color(
        F.shape[0], Rmin, Rmax, feat_dim,
    ).to(device="cuda")
    feat_src.requires_grad = True

    alpha_src = ds.build_multires_triangle_color(
        F.shape[0], Rmin, Rmax, feat_dim=1,
    ).to(device="cuda")
    alpha_src.requires_grad = True

    # ── Precompute GT and MVPs ───────────────────────────────────────

    gt_rgb = torch.stack([fr["image"].clamp(0, 1) for fr in frames], dim=0)

    z_near_train, z_near_test, z_far = 0.01, 0.5, 100.0

    MVPs = torch.stack([
        mvp_from_K_Tcw(K, fr["Tcw"], (H, W), z_near=z_near_train, z_far=z_far, flip_z=flip_z)
        for fr in frames
    ], dim=0)
    MVPs_inv = torch.inverse(MVPs).contiguous()

    # ── Colour MLP ───────────────────────────────────────────────────

    color_mlp = ds.ColorMLP(
        input_dim=feat_dim + 9, hidden_dim=16, n_layers=2, output_dim=3,
    ).to(device="cuda")

    V_single = V_single.requires_grad_(True)

    # ── Initial renders ──────────────────────────────────────────────

    eval_ids = torch.linspace(0, max(N_train - 1, 0), steps=min(3, N_train)).round().long().unique()
    eval_MVP = MVPs[eval_ids]
    eval_MVP_inv = MVPs_inv[eval_ids]

    with torch.no_grad():
        pred_init = []
        for view_idx in range(eval_MVP.shape[0]):
            V_clip = project_vertices(V_single, eval_MVP[view_idx : view_idx + 1])
            rast_out = ds.rasterize_multires_triangle_alpha(
                (H, W), V_clip, F,
                level=Rmax,
                alpha_src=ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid(),
            )
            feat = ds.multires_triangle_color(
                rast_out, level=Rmax,
                feat=ds.accumulate_to_level(Rmin, Rmax, feat_src).sigmoid(),
            ).view(-1, H, W, feat_dim)
            feat = torch.cat([feat, ds.encode_view_dir_sh2(rast_out, eval_MVP_inv[view_idx : view_idx + 1])], dim=-1)
            color = color_mlp.forward(feat, mask=rast_out[..., -1] > 0).view(1, H, W, 3)
            pred_init.append(color.squeeze(0))
        pred_init = torch.stack(pred_init, dim=0)
    for j in range(pred_init.shape[0]):
        iio.imwrite(
            os.path.join(out_dir, f"initial_pred_{j}.png"),
            (pred_init[j].clamp(0, 1).cpu().numpy() * 255).astype(np.uint8),
        )
    print(f"[save] initial renders → {out_dir}/initial_pred_*.png")

    # ── Optimisers ───────────────────────────────────────────────────

    optimizer_soup = Adam([
        {"params": [feat_src], "lr": 5e-2},
        {"params": [alpha_src], "lr": 5e-2},
    ])
    optimizer_vert = ds.optimize.VectorAdam(params=[V_single], lr=1e-2)
    optimizer_shader = Adam([{"params": color_mlp.parameters(), "lr": 1e-2}])

    base_soup_lrs = [pg["lr"] for pg in optimizer_soup.param_groups]
    base_vert_lrs = [pg["lr"] for pg in optimizer_vert.param_groups]
    base_shader_lrs = [pg["lr"] for pg in optimizer_shader.param_groups]

    # ── Training loop ────────────────────────────────────────────────

    losses: List[float] = []
    perm = torch.randperm(N_train, device=device)
    ptr = 0

    nbr_idx = build_face_knn(V_single, F, reg_knn) if reg_normal > 0 else None

    # ── Trajectory capture (CG-Soup A3: triangle-distribution-over-steps) ──
    #   Saves soup geometry (V,F + per-face mean alpha) at scheduled steps so we
    #   can compute KL/EMD between curvature- and random-init distributions and
    #   test H3 (adaptive resampling collapses the two distributions by ~250 steps).
    traj_steps = set()
    if traj_dir:
        os.makedirs(traj_dir, exist_ok=True)
        sched = traj_schedule or "1,50,100,150,200,250,300,400,500,750,1000,2000,5000,10000"
        traj_steps = {int(x) for x in sched.split(",") if x.strip()}

        def _save_traj(step):
            with torch.no_grad():
                a = ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid()
                a = a.reshape(F.shape[0], -1).mean(1)
            torch.save({"step": step, "V": V_single.detach().cpu(), "F": F.detach().cpu(),
                        "alpha": a.detach().cpu(), "init": init},
                       os.path.join(traj_dir, f"step_{step:05d}.pt"))

        _save_traj(0)   # initial state (the raw init, before any optimisation)

    # Convergence trace (opt-in via --eval_every): periodic test eval +
    # training wall-clock with eval time excluded → out_dir/convergence_trace.csv
    conv_trace: List[tuple] = []
    conv_test_frames = conv_test_masks = None
    if eval_every:
        _conv_test = load_mipnerf360_scene(
            scene_root, split="test", downscale=downscale, device=device,
        )
        conv_test_frames = _conv_test["frames"]
        conv_test_masks = load_view_masks(masks, conv_test_frames, device) if masks else None
        print(f"[conv] eval every {eval_every} steps on {len(conv_test_frames)} test views")
    loop_start = time.perf_counter()
    eval_seconds = 0.0

    pbar = tqdm(range(1, steps + 1), desc="optimising", leave=True)
    for i_iter in pbar:
        end = min(ptr + batch_size, N_train)
        batch_idx = perm[ptr:end]
        ptr = end
        if ptr == N_train:
            perm = torch.randperm(N_train, device=device)
            ptr = 0

        # LR schedule
        mult = exp_decay_mult(i_iter, steps, final_mult=0.01)
        for opt, base_lrs in (
            (optimizer_soup, base_soup_lrs),
            (optimizer_vert, base_vert_lrs),
            (optimizer_shader, base_shader_lrs),
        ):
            for pg, base_lr in zip(opt.param_groups, base_lrs):
                pg["lr"] = base_lr * mult

        batch_MVP = MVPs[batch_idx]
        batch_MVP_inv = MVPs_inv[batch_idx]
        batch_gt_rgb = gt_rgb[batch_idx]

        V_clip = project_vertices(V_single, batch_MVP)
        alpha_acc = ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid()
        feat_acc = ds.accumulate_to_level(Rmin, Rmax, feat_src).sigmoid()

        rast_out = ds.rasterize_multires_triangle_alpha(
            (H, W), V_clip, F, level=Rmax, alpha_src=alpha_acc,
        )
        feat = ds.multires_triangle_color(
            rast_out, level=Rmax, feat=feat_acc,
        ).view(-1, H, W, feat_dim)
        feat = torch.cat([feat, ds.encode_view_dir_sh2(rast_out, batch_MVP_inv)], dim=-1)
        color = color_mlp.forward(feat, mask=rast_out[..., -1] > 0).view(-1, H, W, 3)

        # Opacity auxiliary loss (zero-valued; hooks gradient into alpha_src)
        if train_masks is not None:
            bm = train_masks[batch_idx]
            aux_loss = ds.opacity_aux_loss(
                color.detach() * bm, batch_gt_rgb * bm, rast_out, V_clip, F,
                level=Rmax, alpha_src=alpha_acc,
            )
            color = ds.edge_grad(color, rast_out, V_clip, F)
            l1_loss = ((batch_gt_rgb - color).abs() * bm).sum() / (bm.sum() * 3).clamp(min=1.0)
            ssim_loss = 0.5 * (1 - ssim(
                (batch_gt_rgb * bm).permute(0, 3, 1, 2), (color * bm).permute(0, 3, 1, 2), data_range=1.0,
            ))
        else:
            aux_loss = ds.opacity_aux_loss(
                color.detach(), batch_gt_rgb, rast_out, V_clip, F,
                level=Rmax, alpha_src=alpha_acc,
            )
            color = ds.edge_grad(color, rast_out, V_clip, F)
            l1_loss = (batch_gt_rgb - color).abs().mean()
            ssim_loss = 0.5 * (1 - ssim(
                batch_gt_rgb.permute(0, 3, 1, 2), color.permute(0, 3, 1, 2), data_range=1.0,
            ))
        loss = aux_loss + 0.8 * l1_loss + 0.2 * ssim_loss

        if nbr_idx is not None:
            n = face_normals(V_single, F)
            cos = (n[nbr_idx] * n.unsqueeze(1)).sum(dim=-1)
            loss = loss + reg_normal * (1.0 - cos.abs()).mean()

        optimizer_soup.zero_grad(set_to_none=True)
        optimizer_vert.zero_grad(set_to_none=True)
        optimizer_shader.zero_grad(set_to_none=True)
        loss.backward()
        optimizer_soup.step()
        optimizer_vert.step()
        optimizer_shader.step()

        l = float(loss.detach().item())
        losses.append(l)
        pbar.set_postfix(loss=f"{l:.6f}")

        if eval_every and (i_iter % eval_every == 0 or i_iter == 1):
            t_eval = time.perf_counter()
            if device.type == "cuda":
                torch.cuda.synchronize()
            p_test, s_test = eval_test_metrics(
                conv_test_frames, V_single, F, feat_src, alpha_src, color_mlp,
                Rmin, Rmax, feat_dim, K, H, W, z_near_test, z_far, flip_z, device,
                test_masks=conv_test_masks,
            )
            if device.type == "cuda":
                torch.cuda.synchronize()
            eval_seconds += time.perf_counter() - t_eval
            train_sec = (time.perf_counter() - loop_start) - eval_seconds
            conv_trace.append((i_iter, round(train_sec, 3), int(F.shape[0]),
                               round(p_test, 4), round(s_test, 5)))

        # ── Lift multi-resolution levels at step 5 000 ───────────────
        if i_iter == 5_000 and i_iter < steps:
            with torch.no_grad():
                feat_src_lifted = ds.accumulate_to_level(0, 0, feat_src, target_level=2)
                Rmin, Rmax = 2, 5
                new_feat_src = ds.build_multires_triangle_color(
                    F.shape[0], Rmin, Rmax, feat_dim=feat_dim,
                ).to(device="cuda")
                new_feat_src[..., : feat_src_lifted.shape[1], :] = feat_src_lifted
                feat_src = new_feat_src

                alpha_src = ds.build_multires_triangle_color(
                    F.shape[0], Rmin, Rmax, feat_dim=1,
                ).to(device="cuda")

            feat_src.requires_grad = True
            alpha_src.requires_grad = True

            old_lr_feat = optimizer_soup.param_groups[0]["lr"]
            old_lr_alpha = optimizer_soup.param_groups[1]["lr"]
            old_lr_vert = optimizer_vert.param_groups[0]["lr"]

            optimizer_soup = Adam([
                {"params": [feat_src], "lr": old_lr_feat},
                {"params": [alpha_src], "lr": old_lr_alpha},
            ])
            optimizer_vert = ds.optimize.VectorAdam(params=[V_single], lr=old_lr_vert)

        # ── Resample soup ────────────────────────────────────────────
        if i_iter % 100 == 0 and i_iter < 9_550:
            with torch.no_grad():
                if F.shape[0] > max_faces:
                    alpha_acc = ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid()
                    tri_counts = count_visible_triangles(
                        (H // 2, W // 2), MVPs, V_single, F,
                        level=Rmax, alpha_src=alpha_acc, batch_size=1,
                    )
                    keep_map = build_keep_map(tri_counts, remove=F.shape[0] - max_faces)
                    F = F[keep_map]
                    V_single, F = ds.remove_unreferenced_vertices_from_soup(V_single, F)
                    feat_src = ds.expand_by_index(feat_src, keep_map)
                    alpha_src = ds.expand_by_index(alpha_src, keep_map)

                if i_iter < 9_500:
                    alpha_acc = ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid()
                    V_single, F, face_map = split_edges_from_training_views(
                        (H // 2, W // 2), MVPs, V_single, F,
                        Rmax, alpha_acc,
                        tau_ratio=1 / 5, num_views_cap=20,
                    )
                    feat_src = ds.expand_by_index(feat_src, face_map)
                    alpha_src = ds.expand_by_index(alpha_src, face_map)

            print(f"  [resample] verts={V_single.shape[0]:,}  faces={F.shape[0]:,}")

            if reg_normal > 0:
                nbr_idx = build_face_knn(V_single, F, reg_knn)

            V_single.requires_grad = True
            feat_src.requires_grad = True
            alpha_src.requires_grad = True

            old_lr_feat = optimizer_soup.param_groups[0]["lr"]
            old_lr_alpha = optimizer_soup.param_groups[1]["lr"]
            old_lr_vert = optimizer_vert.param_groups[0]["lr"]

            optimizer_soup = Adam([
                {"params": [feat_src], "lr": old_lr_feat},
                {"params": [alpha_src], "lr": old_lr_alpha},
            ])
            optimizer_vert = ds.optimize.VectorAdam(params=[V_single], lr=old_lr_vert)

        # Capture trajectory at scheduled steps (after any resample this step)
        if traj_dir and i_iter in traj_steps:
            _save_traj(i_iter)

    torch.cuda.empty_cache()

    # ── Convergence trace ────────────────────────────────────────────
    if eval_every and conv_trace:
        conv_path = os.path.join(out_dir, "convergence_trace.csv")
        with open(conv_path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["step", "train_sec", "faces", "psnr", "ssim"])
            w.writerows(conv_trace)
        print(f"[save] convergence trace ({len(conv_trace)} pts) → {conv_path}")

    # ── Final renders ────────────────────────────────────────────────

    with torch.no_grad():
        for j in range(eval_MVP.shape[0]):
            V_clip = project_vertices(V_single, eval_MVP[j : j + 1])
            rast_out = ds.rasterize_multires_triangle_alpha(
                (H, W), V_clip, F,
                level=Rmax,
                alpha_src=ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid(),
                stochastic=False,
            )
            feat = ds.multires_triangle_color(
                rast_out, level=Rmax,
                feat=ds.accumulate_to_level(Rmin, Rmax, feat_src).sigmoid(),
            ).view(-1, H, W, feat_dim)
            feat = torch.cat([feat, ds.encode_view_dir_sh2(rast_out, eval_MVP_inv[j : j + 1])], dim=-1)
            color = color_mlp.forward(feat, mask=rast_out[..., -1] > 0).view(1, H, W, 3)
            iio.imwrite(
                os.path.join(out_dir, f"final_pred_{j}.png"),
                (color.squeeze(0).clamp(0, 1).cpu().numpy() * 255).astype(np.uint8),
            )
    print(f"[save] final renders → {out_dir}/final_pred_*.png")

    # ── Loss curve ───────────────────────────────────────────────────

    plt.figure()
    plt.plot(np.arange(1, len(losses) + 1), losses)
    plt.xlabel("step"); plt.ylabel("loss"); plt.title(f"Training Loss ({init} init)")
    plt.grid(True, alpha=0.2)
    loss_png = os.path.join(out_dir, "loss_curve.png")
    plt.savefig(loss_png, bbox_inches="tight"); plt.close()
    print(f"[save] loss curve → {loss_png}")

    # ── Checkpoint ───────────────────────────────────────────────────

    with torch.no_grad():
        alpha_acc = ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid()
        feat_acc = ds.accumulate_to_level(Rmin, Rmax, feat_src).sigmoid()

    ckpt_path = os.path.join(out_dir, "final_params.pt")
    torch.save({
        "feat_acc": feat_acc.detach().cpu(),
        "alpha_acc": alpha_acc.detach().cpu(),
        "V": V_single.detach().cpu(),
        "F": F.detach().cpu(),
        "color_mlp": color_mlp.state_dict(),
        "Rmin": Rmin,
        "Rmax": Rmax,
        "feat_dim": feat_dim,
        "K": K.detach().cpu(), "H": H, "W": W,
        "flip_z": flip_z,
        "steps": steps,
        "losses": losses,
        "seed": seed,
        "init": init,
        "init_npz": init_npz,
        "max_faces": max_faces,
        "reg_normal": reg_normal,
        "reg_knn": reg_knn,
        "masks": masks,
        "crop_center": list(crop_center) if crop_center is not None else None,
        "crop_radius": crop_radius,
    }, ckpt_path)
    print(f"[save] checkpoint → {ckpt_path}")

    # ── Test evaluation ──────────────────────────────────────────────

    test_data = load_mipnerf360_scene(
        scene_root, split="test", downscale=downscale, device=device,
    )
    test_frames = test_data["frames"]
    print(f"[views] test={len(test_frames)}")

    out_dir_test = os.path.join(out_dir, "test_views")
    os.makedirs(out_dir_test, exist_ok=True)

    test_masks = load_view_masks(masks, test_frames, device) if masks else None
    psnrs, ssims = [], []

    with torch.no_grad():
        for i, fr in enumerate(test_frames):
            MVP = mvp_from_K_Tcw(
                K, fr["Tcw"], (H, W), z_near=z_near_test, z_far=z_far, flip_z=flip_z,
            ).unsqueeze(0)
            MVP_inv = torch.inverse(MVP).contiguous()
            V_clip = project_vertices(V_single, MVP)

            rast_out = ds.rasterize_multires_triangle_alpha(
                (H, W), V_clip, F,
                level=Rmax,
                alpha_src=ds.accumulate_to_level(Rmin, Rmax, alpha_src).sigmoid(),
                stochastic=False,
            )
            feat = ds.multires_triangle_color(
                rast_out, level=Rmax,
                feat=ds.accumulate_to_level(Rmin, Rmax, feat_src).sigmoid(),
            ).view(-1, H, W, feat_dim)
            feat = torch.cat([feat, ds.encode_view_dir_sh2(rast_out, MVP_inv)], dim=-1)
            color = color_mlp.forward(feat, mask=rast_out[..., -1] > 0).view(1, H, W, 3)

            pred_lin = color.squeeze(0).clamp(0, 1)
            gt_lin = fr["image"].clamp(0, 1)

            if test_masks is not None:
                tm = test_masks[i]
                psnrs.append(masked_psnr(pred_lin, gt_lin, tm))
                pc, gc = mask_bbox_crop(pred_lin, gt_lin, tm)
                ssims.append(float(ssim(
                    gc.permute(2, 0, 1).unsqueeze(0), pc.permute(2, 0, 1).unsqueeze(0), data_range=1.0,
                ).item()))
            else:
                psnrs.append(float(psnr_fn(pred_lin, gt_lin).item()))
                pred_nchw = pred_lin.permute(2, 0, 1).unsqueeze(0)
                gt_nchw = gt_lin.permute(2, 0, 1).unsqueeze(0)
                ssims.append(float(ssim(gt_nchw, pred_nchw, data_range=1.0).item()))

            stem = os.path.splitext(os.path.basename(fr["img_path"]))[0]
            iio.imwrite(
                os.path.join(out_dir_test, f"{i:04d}_{stem}_pred.png"),
                (pred_lin.cpu().numpy() * 255).astype(np.uint8),
            )
            iio.imwrite(
                os.path.join(out_dir_test, f"{i:04d}_{stem}_gt.png"),
                (gt_lin.cpu().numpy() * 255).astype(np.uint8),
            )

    print(f"[save] test renders → {out_dir_test}/")

    if psnrs:
        print(f"[metrics] PSNR  {np.mean(psnrs):.3f} dB")
        print(f"[metrics] SSIM  {np.mean(ssims):.4f}")

        with open(os.path.join(out_dir_test, "metrics.txt"), "w") as f:
            f.write(f"init={init} max_faces={max_faces} steps={steps} downscale={downscale} "
                    f"seed={seed} reg_normal={reg_normal} masked={bool(masks)}\n")
            for i, (p, s) in enumerate(zip(psnrs, ssims)):
                f.write(f"{i:04d} PSNR={p:.3f} SSIM={s:.4f}\n")
            f.write(f"\nmean PSNR={np.mean(psnrs):.3f} SSIM={np.mean(ssims):.4f}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DiffSoup training with switchable init (CG-Soup S2/S3)")
    parser.add_argument("--scene_root", type=str, required=True)
    parser.add_argument("--batch_size", type=int, default=4)
    parser.add_argument("--steps", type=int, default=10_000)
    parser.add_argument("--downscale", type=int, default=4, choices=[0, 1, 2, 4, 8],
                        help="Image downscale factor: 0/1=images/, 2=images_2/, 4=images_4/, 8=images_8/")
    parser.add_argument("--flip_z", action="store_true", default=True)
    parser.add_argument("--out_dir", type=str, default=None,
                        help="Output directory (default: ./results/diffsoup_train/<scene>_<init>)")
    parser.add_argument("--init", type=str, default="random", choices=["random", "curvature"])
    parser.add_argument("--init_npz", type=str, default=None,
                        help="Seeds from src/curvature_init.py (required for --init curvature)")
    parser.add_argument("--max_faces", type=int, default=15_000,
                        help="Face budget enforced by the resampling step")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--reg_normal", type=float, default=0.0,
                        help="Weight of the normal-consistency regularizer (0 = off)")
    parser.add_argument("--reg_knn", type=int, default=4,
                        help="Neighbours per face for the normal regularizer")
    parser.add_argument("--masks", type=str, default=None,
                        help="Mask folder from src/make_masks.py — train and score inside masks only")
    parser.add_argument("--crop_center", type=float, nargs=3, default=None,
                        help="Sphere-crop points3D for random init (pair with --masks)")
    parser.add_argument("--crop_radius", type=float, default=None)
    parser.add_argument("--eval_every", type=int, default=0,
                        help="Periodic test eval every N steps → convergence_trace.csv (0=off)")
    parser.add_argument("--traj_dir", type=str, default=None,
                        help="If set, dump soup geometry at scheduled steps for A3 KL/EMD analysis")
    parser.add_argument("--traj_schedule", type=str, default=None,
                        help="Comma-separated steps to capture (default dense-early schedule)")
    args = parser.parse_args()

    main(
        scene_root=args.scene_root,
        batch_size=args.batch_size,
        steps=args.steps,
        downscale=args.downscale,
        flip_z=args.flip_z,
        out_dir=args.out_dir,
        init=args.init,
        init_npz=args.init_npz,
        max_faces=args.max_faces,
        seed=args.seed,
        reg_normal=args.reg_normal,
        reg_knn=args.reg_knn,
        masks=args.masks,
        crop_center=args.crop_center,
        crop_radius=args.crop_radius,
        eval_every=args.eval_every,
        traj_dir=args.traj_dir,
        traj_schedule=args.traj_schedule,
    )
