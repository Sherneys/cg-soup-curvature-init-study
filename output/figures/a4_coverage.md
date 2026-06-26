# A4 — surface coverage (reuse synth checkpoints). Coverage = % of GT
surface within tau (% bbox diag) of a soup point. Higher = better coverage.

| shape | budget | init | cov@1% | cov@2% | cov_hi@2% (creases) | cov_lo@2% (flat) | mean r2s% |
|---|---|---|---|---|---|---|---|
| sphere | 100 | curvature | 22.1% | 40.0% | 39.8% | 40.0% | 3.686 |
| sphere | 100 | random | 24.4% | 45.7% | 45.4% | 45.6% | 3.082 |
| sphere | 250 | curvature | 70.2% | 84.5% | 84.8% | 84.5% | 0.989 |
| sphere | 250 | random | 71.4% | 86.5% | 86.8% | 86.1% | 0.959 |
| sphere | 500 | curvature | 97.2% | 99.8% | 99.8% | 99.8% | 0.352 |
| sphere | 500 | random | 97.6% | 99.7% | 99.8% | 99.7% | 0.342 |
| torus | 100 | curvature | 44.0% | 72.3% | 72.6% | 72.0% | 1.689 |
| torus | 100 | random | 39.9% | 69.3% | 71.0% | 68.2% | 1.774 |
| torus | 250 | curvature | 92.3% | 98.9% | 98.3% | 99.2% | 0.529 |
| torus | 250 | random | 93.1% | 99.3% | 99.2% | 99.4% | 0.521 |
| torus | 500 | curvature | 99.7% | 100.0% | 100.0% | 100.0% | 0.361 |
| torus | 500 | random | 99.8% | 100.0% | 100.0% | 100.0% | 0.360 |
| fandisk | 100 | curvature | 77.3% | 91.0% | 87.1% | 94.2% | 0.823 |
| fandisk | 100 | random | 77.9% | 90.4% | 86.5% | 91.3% | 0.864 |
| fandisk | 250 | curvature | 99.9% | 100.0% | 100.0% | 100.0% | 0.313 |
| fandisk | 250 | random | 100.0% | 100.0% | 100.0% | 100.0% | 0.313 |
| fandisk | 500 | curvature | 99.8% | 100.0% | 100.0% | 100.0% | 0.340 |
| fandisk | 500 | random | 99.9% | 100.0% | 100.0% | 100.0% | 0.337 |
