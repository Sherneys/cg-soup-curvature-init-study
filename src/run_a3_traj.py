# src/run_a3_traj.py
# A3 driver: train curvature- and random-init runs WITH trajectory capture
# (diffsoup_train --traj_dir), then run analyze_a3 per shape.
# Resumable: skips a run whose final trajectory step (step_10000.pt) exists.
#
# Usage: .venv\Scripts\python.exe src\run_a3_traj.py --shapes fandisk torus --budget 1000 --seeds 0 1 2

from __future__ import annotations
import argparse, os, subprocess

PY = os.path.join(".venv", "Scripts", "python.exe")
ENV = dict(os.environ, PYTHONUTF8="1",
           DIFFSOUP_ROOT=os.environ.get("DIFFSOUP_ROOT", r"D:\Project\diffsoup"))
A3 = os.path.join("output", "synth", "a3")


def run(cmd):
    print("  $", " ".join(cmd)); return subprocess.run(cmd, env=ENV).returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--shapes", nargs="+", default=["fandisk", "torus"])
    ap.add_argument("--budget", type=int, default=1000)
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument("--steps", type=int, default=10000)
    args = ap.parse_args()

    for shape in args.shapes:
        scene = os.path.join("output", "synth", shape)
        for init in ("curvature", "random"):
            for s in args.seeds:
                traj = os.path.join(A3, f"{shape}_{init}_s{s}")
                if os.path.exists(os.path.join(traj, f"step_{args.steps:05d}.pt")):
                    print(f"[skip] {shape}_{init}_s{s}"); continue
                cmd = [PY, "src/diffsoup_train.py", "--scene_root", scene,
                       "--downscale", "1", "--max_faces", str(args.budget),
                       "--steps", str(args.steps), "--batch_size", "4", "--seed", str(s),
                       "--out_dir", os.path.join(A3, "_train", f"{shape}_{init}_s{s}"),
                       "--traj_dir", traj]
                if init == "curvature":
                    cmd += ["--init", "curvature", "--init_npz", os.path.join(scene, "curv_init.npz")]
                else:
                    cmd += ["--init", "random"]
                print(f"[run ] {shape}_{init}_s{s}")
                run(cmd)
        run([PY, "src/analyze_a3.py", "--shape", shape, "--seeds", *map(str, args.seeds)])


if __name__ == "__main__":
    main()
