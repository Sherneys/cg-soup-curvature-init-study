# Does Curvature-Guided Initialization Matter in Differentiable Triangle-Soup Reconstruction?

A reproducible study (with a **negative result**) on whether seeding a DiffSoup
optimization by surface curvature improves reconstruction geometry.

**Short answer: no.** Against *analytic ground-truth* surfaces, curvature-guided
initialization is statistically indistinguishable from random initialization.
The apparent mid-budget Chamfer benefit seen against *reconstructed* (screened-Poisson)
references does not survive once the noisy reference is removed — it was largely an
artifact of fitting reconstruction noise, compounded by (a) per-seed scale adaptation
that cancels the positional concentration before training, and (b) adaptive resampling
that erases initialization differences within ~100 steps.

> ภาษาไทย: เอกสารสรุปฉบับเต็มสำหรับนำเสนอ อยู่ที่ [`docs/paper_summary_TH.docx`](docs/paper_summary_TH.docx)
> (มีรูปประกอบ Fig. A1–A4 และตารางสถิติ)

---

## Key findings

| # | Finding |
|---|---------|
| 4.1 | Against Poisson references, curvature *appears* to help on Chamfer/Hausdorff at budget ≥ 250 (Wilcoxon p ≈ 0.016–0.018) — but **not** on normal / curvature-preservation error. |
| 4.2 | Against **analytic ground truth**, the advantage **disappears** (pooled p = 0.99, mean Δ ≈ 0). The sphere control ties exactly as theory predicts. |
| 4.3 | **Density-design ablation**: no variant (curvature-only, QEM-only, mean-κ, Gauss-κ, α∈{0.3,0.5,0.7}, even *uniform*) beats any other — curvature weighting adds no measurable value. |
| 4.4 | **Mechanism**: scale-cancellation at init (KL = 0.002 at step 0) + resampling equalization (curv→rand by step ≈ 100). |
| 4.5 | Low-budget behavior is **coverage-limited**, not a "curvature collapse"; under-coverage is not zone-selective. |

Methodological takeaways: (i) a reconstructed reference can **manufacture significance** —
validate against synthetic GT; (ii) **3 seeds cannot support a Wilcoxon claim**
(min p = 0.25); use ≥ 5–6 seeds and pooled non-parametric tests.

---

## Repository layout

```
docs/
  paper_draft_methods_results_discussion.md   # Methods · Results · Discussion (EN)
  paper_summary_TH.docx                        # Thai presentation summary, with figures
output/figures/
  synth_a1_chamfer.png   # Fig. A1 — Chamfer vs analytic GT (advantage gone)
  a2_ablation.png        # Fig. A2 — density-variant ablation (all overlap)
  a3_fandisk.png         # Fig. A3 — KL/EMD + curv-zone share over steps
  a3_torus.png           #          (torus version, supplementary)
  a4_uncovered.png       # Fig. A4 — GT coverage at budget 100
  *.md                   # stats tables (geo / synth / a2 / a4 coverage)
src/
  curvature_init.py, curvature_density.py      # the curvature-guided seeding
  make_synthetic_scene.py                      # render analytic mesh through training cameras
  run_synth_a1.py, plot_synth_a1.py, stats_synth.py
  eval_geometry.py, stats_geometry.py, eval_registration.py
  make_density_variants.py, run_a2_ablation.py, plot_a2_ablation.py
  analyze_a3.py, run_a3_traj.py, run_a4_coverage.py
  diffsoup_train.py                            # training harness (curvature vs random)
scripts/
  make_paper_summary_TH_docx.py                # regenerate the Thai docx
```

## Reproducing

The training/eval code builds on **DiffSoup** [Tojo et al. 2026]; `diffsoup_train.py`
and `make_synthetic_scene.py` import the upstream `diffsoup` and `utils` modules,
which are **not** vendored here. Place this `src/` alongside an installed DiffSoup,
then:

```bash
# 1. render the analytic ground-truth scenes (sphere / torus / fandisk)
python src/make_synthetic_scene.py
# 2. train curvature vs random across budgets × seeds
python src/run_synth_a1.py
# 3. geometric metrics against the analytic surface (no ICP needed)
python src/eval_geometry.py
# 4. pooled paired statistics
python src/stats_synth.py
# figures
python src/plot_synth_a1.py
```

Numbers are from seed-controlled runs on a single RTX 4070 Ti.

## Scope / privacy

This repository intentionally contains **only the synthetic-scene figures**
(sphere / torus / fandisk). Figures derived from real human-face captures (PDPA-
sensitive patient data) are **excluded** and are not part of this study's public artifacts.
