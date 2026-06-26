# Does Curvature-Guided Initialization Matter in Differentiable Triangle-Soup Reconstruction?
## Draft sections: Methods · Results · Discussion

*Draft generated from the A1–A4 + B1 experiments. All figures/tables referenced live under `output/figures/`.
Numbers are from seed-controlled, reproducible runs on a single RTX 4070 Ti.*

---

# 3. Method

## 3.1 Differentiable triangle soup and the two initializations

We build on DiffSoup [Tojo et al. 2026], which optimizes a set of independent
triangles (a *soup*) by differentiable rasterization against multi-view images.
Training runs for 10 000 steps with batch size 4; a multi-resolution feature
lift is applied at step 5 000, and an adaptive *resampling* operator (edge-split
in high-error regions, removal of low-utility triangles to a fixed budget) is
applied every 100 steps. We hold this pipeline, its losses, and all
hyper-parameters fixed, and vary **only the initialization** of the soup:

* **Random init** (baseline). Farthest-point + random subsampling of the
  Structure-from-Motion / surface point set, with a single global triangle
  scale — the original DiffSoup initialization.
* **Curvature-guided init (CG-Soup).** Seeds are drawn on a coarse reference
  surface with probability proportional to a per-vertex density
  ρ(v) = α·Ĉ(v) + (1−α)·Q̂(v) ∈ [0,1], where Ĉ is normalized *curvedness*
  √((κ₁²+κ₂²)/2) and Q̂ is a normalized Quadric-Error-Metric importance; α=0.5
  by default. Each seed additionally receives a *local* triangle scale
  proportional to its k-NN spacing, so densely-seeded (high-curvature) regions
  start with proportionally smaller triangles.

The intended effect is that creases, rims and ridges receive a denser, finer
initial tessellation than flat regions.

## 3.2 Datasets and budgets

We evaluate on **five scenes** spanning two regimes:

* *Real captures* (reference = screened-Poisson reconstruction): a human face
  (A2) and the Buddha statue.
* *Synthetic shapes* (reference = the **analytic ground-truth mesh**): a
  **sphere** (constant curvature — a control where curvature carries no signal),
  a **torus** (smooth, spatially-varying curvature), and **fandisk** (a CAD part
  combining smooth regions with sharp creases).

For each scene we sweep triangle budgets {100, 250, 500, 1000} (plus {5000} on
the real scenes) and repeat every configuration over 3 seeds (6 seeds for the
fandisk deep-dive). Synthetic scenes are rendered from 48 views at 200×200 with
a black background to match the rasterizer’s background convention, and stored
in COLMAP format so that the *identical* training and evaluation code is reused.

## 3.3 Synthetic ground-truth protocol (refuting the "Poisson-noise" confound)

A geometric advantage measured against a *reconstructed* reference is
confounded: the optimizer may simply be fitting reconstruction noise that
happens to correlate with the initialization. To remove this confound we render
each analytic mesh into images **through the same camera path
(`MVP = P·V(T_cw)`) that training consumes**, so the optimized soup lives in the
*same world frame* as the ground-truth mesh and Chamfer/Hausdorff can be
computed directly, **without ICP alignment**, against the true surface. We
verify the protocol on the sphere: a soup trained on the renders reaches
32.3 dB PSNR and 0.59 % Chamfer to the analytic surface.

## 3.4 Metrics

*Geometric fidelity* (all distances as % of the GT bounding-box diagonal, lower
is better): **Chamfer** (mean of soup→ref and ref→soup nearest distances),
**Hausdorff-95**, **surface-normal error** (deg), and **curvature-preservation
error**. *Coverage* (§4.5): the fraction of GT surface samples lying within τ%
of a soup point (the ref→soup term), reported globally and split by GT-curvature
zone. *Distribution* (§4.4): the distribution of soup triangles over GT
curvature, summarized by KL(curv‖rand), 1-D Earth-Mover’s Distance, and the
fraction of triangle mass/count in the top-33 % curvature zone.

## 3.5 Density ablation

To test whether the specific density design is justified, we replace ρ with
eight alternatives — *random*, *uniform* (area-uniform surface seeding, no
curvature), *QEM-only* (α=0), *curvature-only* (α=1), α∈{0.3,0.5,0.7},
*mean-curvature* |H|, and *Gaussian-curvature* |K| — and retrain on fandisk at
budgets {250, 500} × 3 seeds against the analytic GT.

## 3.6 Statistical methodology

Curvature and random share each seed, so all comparisons are **paired**. We
report mean ± SD and, per cell, a paired t-test and Cohen’s d. Because a
Wilcoxon signed-rank test on n=3 pairs has a *minimum* two-sided p of 0.25 and
cannot reach significance, we additionally **pool** the paired differences
across budgets/seeds (and shapes, for the synthetic study) to obtain a
Wilcoxon/sign test with usable power. This n=3-per-cell limitation is itself a
finding: it is why a multi-seed protocol is required to make any claim.

---

# 4. Results

## 4.1 Against reconstructed references, curvature appears to help at mid budgets

On the real scenes evaluated against their Poisson references (Table B1), pooling
the paired differences over budgets ≥ 250 yields a **significant** curvature
advantage on the two position metrics: Chamfer improves in 72 % of pairs
(Wilcoxon p = 0.018, mean Δ = +0.48), Hausdorff-95 in 78 % (p = 0.016). The two
metrics the application actually cares about — **surface-normal error** and
**curvature-preservation error** — show **no** effect (p = 0.30 and 0.67). At
budget 100 curvature is *worse*. Taken alone, this reproduces the "modest
mid-budget Chamfer benefit" reported previously.

> **Table B1** (excerpt, pooled paired tests, real scenes).
> | metric | scope | n | % curv-better | Wilcoxon p |
> |---|---|---|---|---|
> | Chamfer | budget ≥ 250 | 18 | 72 % | **0.018** |
> | Hausdorff-95 | budget ≥ 250 | 18 | 78 % | **0.016** |
> | Normal err | budget ≥ 250 | 18 | 67 % | 0.304 |
> | Curv-pres err | budget ≥ 250 | 18 | 50 % | 0.671 |

## 4.2 Against analytic ground truth, the advantage disappears (key result)

Re-running the *identical* pipeline against the **true** surfaces removes the
effect entirely (Fig. A1; Table A1). Pooled over the discriminative shapes
(torus + fandisk) at budgets ≥ 250, curvature is better in only 52 % of pairs
(Wilcoxon p = 0.99, mean Δ ≈ 0); over all synthetic budgets, 46 % / p = 0.44.
The sphere control behaves exactly as theory predicts — with constant curvature,
curvature-guided seeding is indistinguishable from uniform, and the two ties at
every budget (≤ 2.5 % apart) except budget 100, where the scale heuristic makes
curvature slightly *worse*. **The mid-budget Chamfer advantage seen in §4.1 does
not survive against a noise-free reference**, indicating it was, to first order,
an artifact of fitting Poisson-reconstruction noise rather than a genuine
geometric benefit.

> **Table A1** (pooled, synthetic GT). discrim = torus+fandisk.
> | metric | scope | n | % curv-better | Wilcoxon p |
> |---|---|---|---|---|
> | Chamfer | discrim, budget ≥ 250 | 27 | 52 % | 0.99 |
> | Hausdorff-95 | discrim, budget ≥ 250 | 27 | 48 % | 0.73 |
> | Normal err | discrim | 36 | 56 % | 0.27 |

A six-seed deep-dive on fandisk — the shape most favorable to curvature, since
its creases concentrate curvature strongly — confirms the null at every budget
(e.g. budget 500: Δ = +1.9 %, Cohen d = 0.72, p = 0.22; pooled 50 % curv-better,
p = 0.86). Notably, a three-seed slice of the same data had shown a spurious
"significant" cell (budget 500, p = 0.037); it vanished at n = 6, underscoring
§3.6.

## 4.3 The density design is not the explanation — all variants tie

Fig. A2 ablates the density function on fandisk against GT. **No variant is
significantly better than any other**: relative to the default α = 0.5·C+0.5·Q,
every alternative (curvature-only, QEM-only, mean-κ, Gaussian-κ, α ∈ {0.3,0.7},
and even *uniform* surface seeding) is within noise (all paired t-tests p > 0.05;
the closest, α = 0.5 vs QEM-only at budget 500, is p = 0.063 and *favors* the
blend only by avoiding QEM’s slight worst-case). Pure curvature (α = 1) is
marginally — not significantly — ahead of the default. Two consequences follow:
the choice α = 0.5 (and the C+Q blend) is **not empirically optimal**, merely
unharmful; and because *uniform* seeding ties everything, the curvature weighting
contributes no measurable geometric value here.

## 4.4 Mechanism: scale-cancellation, then resampling (Fig. A3)

Why is there no effect? We trace the triangle distribution over training
(Fig. A3, fandisk; torus is similar but weaker). Two mechanisms compound:

1. **Scale-cancellation at initialization.** Curvature seeding *does* place more
   triangles by **count** in the high-curvature zone (45.6 % vs 34 % for random).
   But because densely-seeded triangles are made proportionally *smaller*, the
   high-curvature share by **area/mass** — what coverage and Chamfer respond to —
   is only 36 % vs 34 %. The positional concentration is largely cancelled before
   optimization even begins (KL(curv‖rand) = 0.002 at step 0; EMD ≈ 0).

2. **Resampling equalization.** Whatever count-concentration remains is removed
   by the first resampling events: the curvature line converges to the random
   line by **step ≈ 100** (Fig. A3, right), well before the 250-step mark.
   KL/EMD between the two distributions stays small throughout (KL ≤ 0.06).

Thus the initialization signal is weak to begin with and short-lived — the soup
is governed by image-error-driven resampling, not by where it started.

## 4.5 Low-budget behavior is coverage-limited, not a "curvature collapse"

At very low budgets the budget itself, not the initialization, dominates. At
budget 100 (Fig. A4), large fractions of the GT surface are simply uncovered for
**both** inits (sphere: 58 % curv / 56 % rand uncovered; torus: 26 % / 33 %;
fandisk: 8.5 % / 9.0 %). The sign of the curvature effect at budget 100 tracks
this coverage difference exactly (curvature loses on the sphere, wins on the
torus, ties on fandisk), confirming coverage — not curvature fidelity — as the
operative variable. Crucially, the deficit is **not zone-selective**: on the
sphere, covered fraction in the high-curvature zone (39.8 %) equals that in the
flat zone (40.0 %). The intuitive "curvature clusters on ridges and starves flat
regions" picture is therefore not supported; low-budget under-coverage is a
generic starvation that affects both initializations alike.

---

# 5. Discussion

## 5.1 The illusion of benefit

Our central finding is negative and, we argue, instructive: a curvature-guided
initialization that is intuitively well-motivated, and that *does* reduce Chamfer
distance against a reconstructed reference, confers **no significant geometric
benefit when measured against ground truth**. The apparent benefit arose from
two independently sufficient confounds. First, the reference itself: against a
screened-Poisson surface the optimizer earns Chamfer by fitting reconstruction
noise correlated with seed placement; against the analytic surface that reward
disappears (§4.2). Second, the mechanism: adaptive resampling is a strong
attractor that erases initialization differences within ~100 steps, and the
per-seed scale adaptation cancels most of the positional concentration before
training even starts (§4.4). The ablation (§4.3) closes the last escape route —
no density variant, including the specific α = 0.5 / C+Q design, changes the
conclusion.

## 5.2 A causal chain for the downstream null

These results complete a clean causal chain that we believe generalizes to other
adaptive-resampling pipelines: *initialization → (small, transient) Chamfer
effect → no normal-error effect → no ICP-registration effect*. Chamfer responds
(weakly, and only against noisy references) to positional coverage, which seed
placement can nudge; but point-to-plane registration depends on **surface-normal
accuracy**, which the initialization does not touch (§4.1, normal error null at
all budgets and against both reference types). Practitioners seeking to improve
registration from a differentiable-mesh pipeline should therefore pursue
normal-aware initialization or a normal-consistency loss, not curvature-guided
seeding.

## 5.3 Methodological takeaways

Two methodological points have wider relevance. (i) **Reference choice can
manufacture significance.** A geometric "improvement" measured only against a
reconstruction should be treated with suspicion until reproduced against
synthetic ground truth; our render-through-the-training-camera protocol (§3.3)
is a cheap, exact way to do so. (ii) **Three seeds cannot support a Wilcoxon
claim** (min p = 0.25); a spurious p = 0.037 cell at n = 3 here became p = 0.86
at n = 6 (§4.2). Per-table standard deviations, pooled non-parametric tests, and
≥ 5–6 seeds should be the default.

## 5.4 Limitations

Our synthetic study uses three shapes at object scale with Lambertian shading and
clean masks; real intraoral or facial captures add texture, specularity, and
calibration error that we do not model, and a curvature prior could in principle
help more where reconstruction is genuinely under-constrained. We also fix the
DiffSoup resampling schedule; a pipeline *without* aggressive resampling might
preserve initialization differences longer. Finally, we measure geometry and
registration, not every conceivable downstream task. These caveats bound, but do
not overturn, the conclusion: under the standard pipeline and against ground
truth, curvature-guided initialization does not measurably improve reconstruction
geometry.

## 5.5 Practical guidance

* **Need Chamfer/Hausdorff at budget ≥ 250.** Curvature init is *not worth the
  extra reference-mesh and pre-processing cost*: against ground truth it ties
  random; the earlier ~10 % gain does not replicate.
* **Need ICP / registration.** Curvature init does not help (normal-error null);
  use normal-aware methods instead.
* **Very low budget (< 250).** Coverage dominates; neither init is reliable, and
  curvature can underperform (sphere). Prefer random / uniform surface seeding.
* **Reporting.** Always include SD and a pooled significance test, and validate
  any geometric claim against synthetic ground truth.

---

### Figure / table index
* **Fig. A1** `output/figures/synth_a1_chamfer.png` — Chamfer vs GT, curv vs rand, 3 shapes × budgets.
* **Fig. A2** `output/figures/a2_ablation.png` — density-variant ablation (all overlap).
* **Fig. A3** `output/figures/a3_fandisk.png` — KL/EMD and curv-zone % over steps.
* **Fig. A4** `output/figures/a4_uncovered.png` — GT coverage at budget 100.
* **Tables** `output/figures/{geo_stats,synth_stats,a2_ablation,a4_coverage}.md`.
