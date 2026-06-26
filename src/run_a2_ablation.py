# src/run_a2_ablation.py
# A2 density ablation on the fandisk synthetic-GT scene (true GT, sharp creases —
# the one shape where curvature showed signal in A1). For each density variant we
# train + eval Chamfer/Hausdorff/Normal/Curv vs the analytic GT, to test whether
# the design choice rho = 0.5*C + 0.5*Q is actually optimal among alternatives.
#
# Variants: uniform, qem_only, curv_only, a0.3, a0.5(=default), a0.7,
#           mean_curv, gauss_curv   (+ pure 'random' init baseline)
# Resumable: skips cells whose geometry.json exists.
#
# Usage:
#   .venv\Scripts\python.exe src\run_a2_ablation.py --budgets 250 500 --seeds 0 1 2
#   .venv\Scripts\python.exe src\run_a2_ablation.py --collect

from __future__ import annotations
import argparse, json, os, subprocess, collections, glob
import numpy as np

PY = os.path.join(".venv", "Scripts", "python.exe")
ENV = dict(os.environ, PYTHONUTF8="1",
           DIFFSOUP_ROOT=os.environ.get("DIFFSOUP_ROOT", r"D:\Project\diffsoup"))
SCENE = os.path.join("output", "synth", "fandisk")
VARDIR = os.path.join(SCENE, "variants")
A2DIR = os.path.join("output", "synth", "a2_fandisk")
VARIANTS = ["random", "uniform", "qem_only", "curv_only",
            "a0.3", "a0.5", "a0.7", "mean_curv", "gauss_curv"]


def run(cmd):
    print("  $", " ".join(cmd));
    return subprocess.run(cmd, env=ENV).returncode == 0


def train_eval(variant, budget, seed, steps):
    tag = f"{variant}_f{budget}_s{seed}"
    out_dir = os.path.join(A2DIR, tag)
    geo = os.path.join(out_dir, "geometry.json")
    if os.path.exists(geo):
        print(f"[skip] {tag}"); return
    print(f"[run ] {tag}")
    cmd = [PY, "src/diffsoup_train.py", "--scene_root", SCENE,
           "--downscale", "1", "--max_faces", str(budget), "--steps", str(steps),
           "--batch_size", "4", "--seed", str(seed), "--out_dir", out_dir]
    if variant == "random":
        cmd += ["--init", "random"]
    else:
        cmd += ["--init", "curvature", "--init_npz", os.path.join(VARDIR, f"{variant}.npz")]
    if not run(cmd):
        print(f"  [FAIL train {tag}]"); return
    if not run([PY, "src/eval_geometry.py", "--ckpt", os.path.join(out_dir, "final_params.pt"),
                "--ref", os.path.join(SCENE, "gt_mesh.ply"), "--samples", "60000", "--seed", "0"]):
        print(f"  [FAIL eval {tag}]")


def collect():
    rows = collections.defaultdict(lambda: collections.defaultdict(list))
    for g in glob.glob(os.path.join(A2DIR, "*", "geometry.json")):
        tag = os.path.basename(os.path.dirname(g))
        parts = tag.rsplit("_", 2)            # variant may contain no underscore here
        variant, fb, sd = parts[0], parts[1], parts[2]
        d = json.load(open(g))
        rows[(variant, int(fb[1:]))]["chamfer"].append(d["chamfer_pct"])
        rows[(variant, int(fb[1:]))]["haus"].append(d["hausdorff95_pct"])
    budgets = sorted({b for (_, b) in rows})
    out = ["# A2 — density ablation on fandisk (Chamfer % vs true GT, mean±std, lower=better)\n"]
    for b in budgets:
        out.append(f"\n## budget {b}\n")
        out.append("| variant | Chamfer | Hausdorff-95 |")
        out.append("|---|---|---|")
        ranked = sorted([v for (v, bb) in rows if bb == b],
                        key=lambda v: np.mean(rows[(v, b)]["chamfer"]))
        for v in ranked:
            ch = rows[(v, b)]["chamfer"]; hd = rows[(v, b)]["haus"]
            star = " ⟵ default" if v == "a0.5" else (" (random)" if v == "random" else "")
            out.append(f"| {v}{star} | {np.mean(ch):.3f}±{np.std(ch):.3f} (n{len(ch)}) "
                       f"| {np.mean(hd):.3f}±{np.std(hd):.3f} |")
    os.makedirs("output/figures", exist_ok=True)
    open("output/figures/a2_ablation.md", "w", encoding="utf-8").write("\n".join(out) + "\n")
    print("\n".join(out))
    print("\n[save] output/figures/a2_ablation.md")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--budgets", nargs="+", type=int, default=[250, 500])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument("--steps", type=int, default=10000)
    ap.add_argument("--variants", nargs="+", default=VARIANTS)
    ap.add_argument("--collect", action="store_true")
    args = ap.parse_args()
    if args.collect:
        collect(); return
    for budget in args.budgets:
        for variant in args.variants:
            for seed in args.seeds:
                train_eval(variant, budget, seed, args.steps)
    collect()


if __name__ == "__main__":
    main()
