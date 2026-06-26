# B1 — Statistical analysis of the geometry matrix

Lower is better for every metric. **Δ% > 0 means curvature is better.**
Pairing is by seed (s0/s1/s2). n=3 per cell.

> Note: a Wilcoxon signed-rank test on n=3 paired samples has a
> minimum two-sided p-value of 0.25 — it *cannot* reach p<0.05.
> Per-cell Wilcoxon is therefore reported for completeness only; the
> pooled tests at the bottom are where significance can actually appear.


## Chamfer (%)

| dataset | budget | curv (mean±sd) | rand (mean±sd) | Δ% (curv better) | Cohen d | Wilcoxon p | t-test p |
|---|---|---|---|---|---|---|---|
| face | 100 | 4.571±0.613 | 3.615±0.229 | -26.4% | -2.00 | 0.250 | 0.074 |
| face | 250 | 3.239±0.149 | 3.501±0.190 | +7.5% | +2.10 | 0.250 | 0.068 |
| face | 500 | 3.169±0.021 | 3.431±0.134 | +7.6% | +2.22 | 0.250 | 0.061 |
| face | 1000 | 3.448±0.147 | 3.760±0.153 | +8.3% | +1.11 | 0.250 | 0.195 |
| buddha | 100 | 20.475±3.968 | 17.741±2.784 | -15.4% | -0.50 | 0.750 | 0.481 |
| buddha | 250 | 18.093±1.789 | 18.722±2.581 | +3.4% | +0.56 | 1.000 | 0.437 |
| buddha | 500 | 17.633±0.811 | 18.798±1.407 | +6.2% | +1.01 | 0.500 | 0.223 |
| buddha | 1000 | 17.898±0.128 | 18.161±1.469 | +1.4% | +0.19 | 1.000 | 0.775 |

## Hausdorff-95 (%)

| dataset | budget | curv (mean±sd) | rand (mean±sd) | Δ% (curv better) | Cohen d | Wilcoxon p | t-test p |
|---|---|---|---|---|---|---|---|
| face | 100 | 10.389±2.582 | 7.203±0.147 | -44.2% | -1.30 | 0.250 | 0.153 |
| face | 250 | 9.519±0.538 | 10.695±0.237 | +11.0% | +3.38 | 0.250 | 0.028 |
| face | 500 | 9.135±0.268 | 10.306±0.778 | +11.4% | +2.06 | 0.250 | 0.070 |
| face | 1000 | 9.350±0.682 | 10.764±0.759 | +13.1% | +0.99 | 0.500 | 0.230 |
| buddha | 100 | 23.841±3.568 | 22.937±1.977 | -3.9% | -0.17 | 0.750 | 0.797 |
| buddha | 250 | 21.164±1.478 | 20.344±1.380 | -4.0% | -0.61 | 0.500 | 0.404 |
| buddha | 500 | 22.532±1.294 | 23.296±0.711 | +3.3% | +0.39 | 0.750 | 0.571 |
| buddha | 1000 | 23.474±0.996 | 25.452±0.728 | +7.8% | +1.15 | 0.250 | 0.184 |

## Normal err (deg)

| dataset | budget | curv (mean±sd) | rand (mean±sd) | Δ% (curv better) | Cohen d | Wilcoxon p | t-test p |
|---|---|---|---|---|---|---|---|
| face | 100 | 46.171±0.438 | 45.854±1.127 | -0.7% | -0.24 | 0.750 | 0.713 |
| face | 250 | 45.961±0.375 | 46.746±0.687 | +1.7% | +0.79 | 0.250 | 0.303 |
| face | 500 | 46.799±0.034 | 47.049±0.394 | +0.5% | +0.63 | 0.500 | 0.389 |
| face | 1000 | 48.429±0.205 | 48.186±0.162 | -0.5% | -0.68 | 0.500 | 0.360 |
| buddha | 100 | 57.862±6.928 | 61.244±6.733 | +5.5% | +0.34 | 0.750 | 0.614 |
| buddha | 250 | 58.528±7.832 | 54.076±4.970 | -8.2% | -0.40 | 1.000 | 0.559 |
| buddha | 500 | 52.460±2.874 | 56.766±2.150 | +7.6% | +1.43 | 0.250 | 0.131 |
| buddha | 1000 | 54.092±1.676 | 52.817±2.958 | -2.4% | -0.73 | 0.500 | 0.334 |

## Curv-pres err

| dataset | budget | curv (mean±sd) | rand (mean±sd) | Δ% (curv better) | Cohen d | Wilcoxon p | t-test p |
|---|---|---|---|---|---|---|---|
| face | 100 | 0.069±0.001 | 0.069±0.002 | -0.6% | -0.15 | 1.000 | 0.814 |
| face | 250 | 0.069±0.002 | 0.069±0.003 | +0.2% | +0.03 | 1.000 | 0.960 |
| face | 500 | 0.073±0.001 | 0.073±0.001 | -0.0% | -0.03 | 1.000 | 0.966 |
| face | 1000 | 0.080±0.002 | 0.081±0.001 | +0.5% | +0.72 | 0.500 | 0.340 |
| buddha | 100 | 0.025±0.002 | 0.031±0.001 | +18.4% | +3.09 | 0.250 | 0.033 |
| buddha | 250 | 0.028±0.003 | 0.026±0.002 | -9.7% | -1.80 | 0.250 | 0.090 |
| buddha | 500 | 0.028±0.003 | 0.035±0.005 | +19.2% | +0.85 | 0.250 | 0.278 |
| buddha | 1000 | 0.034±0.002 | 0.035±0.002 | +2.5% | +0.27 | 0.750 | 0.681 |


## Pooled paired tests (all datasets × budgets × seeds)

Sign of diff = (rand − curv); positive = curvature better. The Wilcoxon
here pools every paired observation, so n is large enough to be meaningful.

| metric | scope | n pairs | mean Δ | % pairs curv-better | Wilcoxon p | sign-test p |
|---|---|---|---|---|---|---|
| Chamfer (%) | all budgets | 24 | -0.0998 | 58% | 0.422 | 0.541 |
| Chamfer (%) | budget≥250 | 18 | +0.4820 | 72% | 0.018 | 0.096 |
| Hausdorff-95 (%) | all budgets | 24 | +0.1992 | 62% | 0.509 | 0.307 |
| Hausdorff-95 (%) | budget≥250 | 18 | +0.9472 | 78% | 0.016 | 0.031 |
| Normal err (deg) | all budgets | 24 | +0.3044 | 62% | 0.360 | 0.307 |
| Normal err (deg) | budget≥250 | 18 | -0.1049 | 67% | 0.304 | 0.238 |
| Curv-pres err | all budgets | 24 | +0.0013 | 58% | 0.188 | 0.541 |
| Curv-pres err | budget≥250 | 18 | +0.0009 | 50% | 0.671 | 1.000 |
