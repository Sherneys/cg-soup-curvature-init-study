# src/make_synthetic_scene.py
# A1 (Synthetic Ground Truth): render a known analytic mesh (sphere / torus /
# fandisk / cube / custom) into a COLMAP MipNeRF360-format scene so the EXACT
# same training + eval pipeline (src/diffsoup_train.py, src/eval_geometry.py)
# can be reused unchanged. Because we control the GT mesh, the Chamfer/Hausdorff
# reference is the *true* surface — not a Poisson reconstruction — which is what
# the advisor asked for to refute the "you are just fitting Poisson noise" attack.
#
# Convention note: rendering and training both build the camera matrix with the
# IDENTICAL utils.mvp_from_K_Tcw(K, Tcw, ..., flip_z=True). The soup is therefore
# optimised in the same world frame as the GT mesh, so eval_geometry.py (which
# compares soup-to-GT *without* ICP) is meaningful. We verify empirically: a soup
# trained on these renders reaches small Chamfer-to-GT.
#
# Outputs under <out>/:
#   sparse/0/cameras.txt, images.txt, points3D.txt   (COLMAP text)
#   images/r_0000.png ...                             (RGB renders, white bg)
#   gt_mesh.ply                                       (eval reference, --ref)
#   curv_init.npz                                     (curvature-guided seeds)
#
# Usage:
#   .venv\Scripts\python.exe src\make_synthetic_scene.py --shape sphere `
#       --out output\synth\sphere --views 72 --res 256
#   (--mesh path.obj to supply fandisk or any custom mesh)

from __future__ import annotations

import argparse
import os
import sys

import numpy as np
import trimesh

_DIFFSOUP_ROOT = os.environ.get("DIFFSOUP_ROOT", r"D:\Project\diffsoup")
sys.path.insert(0, os.path.join(_DIFFSOUP_ROOT, "examples"))

import imageio.v2 as iio
import torch
import diffsoup as ds
from utils import mvp_from_K_Tcw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from curvature_density import density_map


# ── Mesh generation ──────────────────────────────────────────────────

def make_mesh(shape: str, mesh_path: str | None) -> trimesh.Trimesh:
    if mesh_path:
        m = trimesh.load(mesh_path, process=True, force="mesh")
    elif shape == "sphere":
        m = trimesh.creation.icosphere(subdivisions=4, radius=1.0)
    elif shape == "torus":
        m = trimesh.creation.torus(major_radius=1.0, minor_radius=0.38,
                                    major_sections=96, minor_sections=48)
    elif shape == "cube":
        m = trimesh.creation.box(extents=(1.4, 1.4, 1.4))
    elif shape == "cylinder":
        m = trimesh.creation.cylinder(radius=0.7, height=1.8, sections=96)
    else:
        raise SystemExit(f"unknown shape '{shape}' (use --mesh for custom)")
    return m


def normalize_mesh(m: trimesh.Trimesh) -> trimesh.Trimesh:
    """Center at centroid, scale so bounding-sphere radius = 1."""
    m = m.copy()
    c = m.bounding_box.centroid
    m.apply_translation(-c)
    r = np.linalg.norm(m.vertices, axis=1).max()
    m.apply_scale(1.0 / r)
    return m


# ── Camera placement ─────────────────────────────────────────────────

def fibonacci_sphere(n: int) -> np.ndarray:
    """n roughly-uniform directions on the unit sphere."""
    i = np.arange(n) + 0.5
    phi = np.arccos(1 - 2 * i / n)
    golden = np.pi * (1 + 5 ** 0.5)
    theta = golden * i
    return np.column_stack([
        np.sin(phi) * np.cos(theta),
        np.sin(phi) * np.sin(theta),
        np.cos(phi),
    ])


def look_at_Tcw(center: np.ndarray, target=np.zeros(3), world_up=np.array([0., 1., 0.])):
    """OpenCV-style world->camera (x right, y down, z forward-to-target).
    Any self-consistent frame works since render and train share mvp_from_K_Tcw."""
    z = target - center
    z = z / (np.linalg.norm(z) + 1e-12)
    if abs(z @ world_up) > 0.95:                  # avoid degenerate up
        world_up = np.array([0., 0., 1.])
    x = np.cross(world_up, z); x /= (np.linalg.norm(x) + 1e-12)
    y = np.cross(z, x)
    R = np.stack([x, y, z], axis=0)               # rows = camera axes
    t = -R @ center
    Tcw = np.eye(4); Tcw[:3, :3] = R; Tcw[:3, 3] = t
    return Tcw


def rotmat2qvec(R: np.ndarray) -> np.ndarray:
    """COLMAP rotation-matrix -> quaternion (w,x,y,z)."""
    Rxx, Ryx, Rzx, Rxy, Ryy, Rzy, Rxz, Ryz, Rzz = R.flat
    K = np.array([
        [Rxx - Ryy - Rzz, 0, 0, 0],
        [Ryx + Rxy, Ryy - Rxx - Rzz, 0, 0],
        [Rzx + Rxz, Rzy + Ryz, Rzz - Rxx - Ryy, 0],
        [Ryz - Rzy, Rzx - Rxz, Rxy - Ryx, Rxx + Ryy + Rzz],
    ]) / 3.0
    vals, vecs = np.linalg.eigh(K)
    q = vecs[[3, 0, 1, 2], np.argmax(vals)]
    if q[0] < 0:
        q = -q
    return q


# ── Rendering via the diffsoup rasterizer ────────────────────────────

def shade_mesh(m, V_t, F_t, alpha_src, K, Tcw, H, W, device, vnormals):
    """Render one Lambertian view; returns (H,W,3) uint8 with white background."""
    Tcw_t = torch.from_numpy(Tcw).float().to(device)
    MVP = mvp_from_K_Tcw(K, Tcw_t, (H, W), z_near=0.01, z_far=100.0, flip_z=True).unsqueeze(0)
    V_clip = ds_project(V_t, MVP)
    rast = ds.rasterize_multires_triangle_alpha(
        (H, W), V_clip, F_t, level=0, alpha_src=alpha_src, stochastic=False,
    )[0]                                            # (H,W,4): bary0,bary1,z,tid+1
    tid = rast[..., 3].long() - 1                   # -1 = background
    bary0, bary1 = rast[..., 0], rast[..., 1]
    fg = tid >= 0
    # BLACK background: diffsoup_train.py renders background pixels as 0, so the
    # GT must match (white bg would force the soup to splatter the whole frame).
    img = torch.zeros(H, W, 3, device=device)

    if fg.any():
        ids = tid[fg]
        b0 = bary0[fg]; b1 = bary1[fg]; b2 = 1 - b0 - b1
        # interpolate per-corner (vertex) normals for smooth shading
        fn = vnormals[F_t.long()[ids]]              # (P,3,3) corner normals
        n = b0[:, None] * fn[:, 0] + b1[:, None] * fn[:, 1] + b2[:, None] * fn[:, 2]
        n = torch.nn.functional.normalize(n, dim=-1)
        # two fixed world-space lights + ambient -> no fully-black faces
        L1 = torch.tensor([0.5, 0.7, 0.5], device=device); L1 /= L1.norm()
        L2 = torch.tensor([-0.6, -0.2, -0.3], device=device); L2 /= L2.norm()
        shade = (0.30
                 + 0.65 * (n @ L1).clamp(min=0)
                 + 0.25 * (n @ L2).clamp(min=0)).clamp(0, 1)
        albedo = torch.tensor([0.80, 0.78, 0.72], device=device)
        img[fg] = (shade[:, None] * albedo).clamp(0, 1)

    cov = float(fg.float().mean())
    return (img.cpu().numpy() * 255).astype(np.uint8), cov


def ds_project(V, MVP):
    from utils import project_vertices
    return project_vertices(V, MVP)


# ── Curvature init for the synthetic mesh ────────────────────────────

def build_curv_init(m, n_points, out_npz, floor=0.05, seed=0):
    from curvature_init import sample_points_by_density, local_scales
    density, _, _ = density_map(m, n_rings=2)
    pts, dens = sample_points_by_density(m, density, n_points, floor=floor, seed=seed)
    scales = local_scales(pts, knn=3, factor=0.25)
    np.savez(out_npz, points=pts.astype(np.float32),
             scales=scales.astype(np.float32), density=dens.astype(np.float32))
    return len(pts)


# ── Main ─────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--shape", default="sphere")
    ap.add_argument("--mesh", default=None, help="custom mesh (e.g. fandisk.obj)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--views", type=int, default=72)
    ap.add_argument("--res", type=int, default=256)
    ap.add_argument("--radius", type=float, default=3.0)
    ap.add_argument("--fov_deg", type=float, default=45.0)
    ap.add_argument("--n_init_points", type=int, default=20000,
                    help="curvature-init seeds AND surface points3D for random init")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    rng = np.random.default_rng(args.seed)
    spr = os.path.join(args.out, "sparse", "0")
    img_dir = os.path.join(args.out, "images")
    os.makedirs(spr, exist_ok=True)
    os.makedirs(img_dir, exist_ok=True)

    # GT mesh
    m = normalize_mesh(make_mesh(args.shape, args.mesh))
    print(f"[mesh] {args.shape}: {len(m.vertices)} verts, {len(m.faces)} faces, "
          f"bbox_diag={np.linalg.norm(m.bounds[1]-m.bounds[0]):.3f}")
    m.export(os.path.join(args.out, "gt_mesh.ply"))

    vnormals = torch.from_numpy(np.asarray(m.vertex_normals)).float().to(device)

    # soup for rendering
    num_faces = len(m.faces)
    new_v = m.vertices[m.faces.reshape(-1)].copy()
    V_t = torch.from_numpy(new_v).float().to(device)
    F_t = torch.arange(num_faces * 3, dtype=torch.int32, device=device).reshape(num_faces, 3)
    # vertex normals exploded to soup corners, so F_t indexes them directly
    vn_soup = vnormals[torch.from_numpy(m.faces.reshape(-1)).long().to(device)]
    alpha_param = ds.build_multires_triangle_color(num_faces, 0, 0, 1).to(device)
    alpha_param.fill_(10.0)                                                   # ~opaque
    alpha_src = ds.accumulate_to_level(0, 0, alpha_param).sigmoid()

    # intrinsics
    H = W = args.res
    f = 0.5 * W / np.tan(np.radians(args.fov_deg) / 2)
    cx, cy = W / 2.0, H / 2.0
    K = torch.tensor([[f, 0, cx], [0, f, cy], [0, 0, 1]], dtype=torch.float32, device=device)

    # cameras + renders
    dirs = fibonacci_sphere(args.views)
    centers = dirs * args.radius
    cam_lines, img_lines, covs = [], [], []
    for i, C in enumerate(centers):
        Tcw = look_at_Tcw(C.astype(np.float64))
        rgb, cov = shade_mesh(m, V_t, F_t, alpha_src, K, Tcw, H, W, device, vn_soup)
        covs.append(cov)
        name = f"r_{i:04d}.png"
        iio.imwrite(os.path.join(img_dir, name), rgb)
        q = rotmat2qvec(Tcw[:3, :3]); t = Tcw[:3, 3]
        img_lines.append(
            f"{i+1} {q[0]:.9f} {q[1]:.9f} {q[2]:.9f} {q[3]:.9f} "
            f"{t[0]:.9f} {t[1]:.9f} {t[2]:.9f} 1 {name}\n\n")

    # COLMAP text files
    with open(os.path.join(spr, "cameras.txt"), "w") as fcam:
        fcam.write("# Camera list\n")
        fcam.write(f"1 PINHOLE {W} {H} {float(K[0,0]):.6f} {float(K[1,1]):.6f} "
                   f"{cx:.6f} {cy:.6f}\n")
    with open(os.path.join(spr, "images.txt"), "w") as fimg:
        fimg.write("# Image list\n")
        fimg.writelines(img_lines)

    # points3D = uniform surface samples (random-init source; analog of SfM points)
    pts_surf, _ = trimesh.sample.sample_surface(m, args.n_init_points)
    with open(os.path.join(spr, "points3D.txt"), "w") as fp:
        fp.write("# 3D point list\n")
        for j, p in enumerate(pts_surf):
            fp.write(f"{j+1} {p[0]:.6f} {p[1]:.6f} {p[2]:.6f} 200 200 200 0.5\n")

    # curvature init seeds
    n_seed = build_curv_init(m, args.n_init_points, os.path.join(args.out, "curv_init.npz"),
                             seed=args.seed)

    print(f"[render] {args.views} views, coverage mean={np.mean(covs):.3f} "
          f"min={np.min(covs):.3f} max={np.max(covs):.3f}")
    print(f"[scene]  {args.out}  (curv seeds={n_seed}, points3D={len(pts_surf)})")
    if np.mean(covs) < 0.05:
        print("[WARN] very low coverage — cameras may not see the object; check radius/fov")


if __name__ == "__main__":
    main()
