# src/run_synth_a1.py
# A1 orchestrator: train + eval the synthetic-GT matrix and collect Chamfer/
# Hausdorff/Normal/Curv against the TRUE analytic mesh (gt_mesh.ply).
#
# Resumable: skips any (shape, init, budget, seed) whose geometry.json exists.
# Generates each scene once via make_synthetic_scene.py.
#
# Usage:
#   .venv\Scripts\python.exe src\run_synth_a1.py --shapes sphere torus fandisk `
#       --budgets 250 1000 --seeds 0 1 2 --steps 10000
#   .venv\Scripts\python.exe src\run_synth_a1.py --collect   # just aggregate

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

PY = os.path.join(".venv", "Scripts", "python.exe")
ENV = dict(os.environ, PYTHONUTF8="1", DIFFSOUP_ROOT=os.environ.get("DIFFSOUP_ROOT", r"D:\Project\diffsoup"))
SYNTH_ROOT = os.path.join("output", "synth")

MESH_ARG = {
    "sphere": [],
    "torus": [],
    "fandisk": ["--mesh", os.path.join(SYNTH_ROOT, "_meshes", "fandisk.obj")],
    "cube": [],
    "cylinder": [],
}


def run(cmd):
    print("  $", " ".join(cmd))
    r = subprocess.run(cmd, env=ENV)
    if r.returncode != 0:
        print(f"  [FAIL rc={r.returncode}]")
    return r.returncode == 0


def ensure_scene(shape, views, res):
    scene = os.path.join(SYNTH_ROOT, shape)
    if os.path.exists(os.path.join(scene, "gt_mesh.ply")) and \
       os.path.exists(os.path.join(scene, "curv_init.npz")):
        return scene
    cmd = [PY, "src/make_synthetic_scene.py", "--shape", shape,
           "--out", scene, "--views", str(views), "--res", str(res)] + MESH_ARG[shape]
    run(cmd)
    return scene


def train_eval(shape, scene, init, budget, seed, steps):
    tag = f"{shape}_{init}_f{budget}_s{seed}"
    out_dir = os.path.join(SYNTH_ROOT, "runs", tag)
    geo = os.path.join(out_dir, "geometry.json")
    if os.path.exists(geo):
        print(f"[skip] {tag}")
        return geo
    print(f"[run ] {tag}")
    cmd = [PY, "src/diffsoup_train.py", "--scene_root", scene,
           "--downscale", "1", "--max_faces", str(budget), "--steps", str(steps),
           "--batch_size", "4", "--seed", str(seed), "--out_dir", out_dir]
    if init == "curvature":
        cmd += ["--init", "curvature", "--init_npz", os.path.join(scene, "curv_init.npz")]
    else:
        cmd += ["--init", "random"]
    if not run(cmd):
        return None
    ckpt = os.path.join(out_dir, "final_params.pt")
    cmd = [PY, "src/eval_geometry.py", "--ckpt", ckpt,
           "--ref", os.path.join(scene, "gt_mesh.ply"), "--samples", "60000",
           "--seed", "0"]
    if not run(cmd):
        return None
    return geo


def collect():
    rows = []
    runs_dir = os.path.join(SYNTH_ROOT, "runs")
    if not os.path.isdir(runs_dir):
        return rows
    for tag in sorted(os.listdir(runs_dir)):
        geo = os.path.join(runs_dir, tag, "geometry.json")
        if not os.path.exists(geo):
            continue
        with open(geo) as f:
            d = json.load(f)
        # tag = shape_init_fBUDGET_sSEED
        shape, init, fb, sd = tag.split("_")
        rows.append({"shape": shape, "init": init,
                     "budget": int(fb[1:]), "seed": int(sd[1:]),
                     "chamfer": d["chamfer_pct"], "hausdorff95": d["hausdorff95_pct"],
                     "normal": d["normal_err_deg"], "curv": d["curv_pres_err"]})
    out = os.path.join(SYNTH_ROOT, "a1_results.json")
    with open(out, "w") as f:
        json.dump(rows, f, indent=2)
    print(f"[collect] {len(rows)} runs -> {out}")
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--shapes", nargs="+", default=["sphere", "torus", "fandisk"])
    ap.add_argument("--budgets", nargs="+", type=int, default=[100, 250, 500, 1000])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument("--steps", type=int, default=10000)
    ap.add_argument("--views", type=int, default=48)
    ap.add_argument("--res", type=int, default=256)
    ap.add_argument("--collect", action="store_true", help="only aggregate existing results")
    args = ap.parse_args()

    if args.collect:
        collect()
        return

    for shape in args.shapes:
        scene = ensure_scene(shape, args.views, args.res)
        for budget in args.budgets:
            for init in ("curvature", "random"):
                for seed in args.seeds:
                    train_eval(shape, scene, init, budget, seed, args.steps)
    collect()


if __name__ == "__main__":
    main()
