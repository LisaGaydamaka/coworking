# Sabnis longitudinal domain forecasting — 2026-12-02

Independent methodological validation of the eNRI D1–D3 forecasting problem using Sabnis et al., DOI 10.1007/s11357-025-01583-z. Source: KumarLabJax/DO-vFI-modeling, pinned commit 600f7bd6b5283ae8c8c8b6b5ec8c1915cfb70047; downloaded original CSVs checked against Git blob hashes. No merging with RUDN data. No changes to previous experiments.

## Protocol
- DO clinical frailty, B6 video, DO video separately. B6 clinical omitted: duplicate rows, no distinct ages. The DO clinical and video cohorts overlap, so they are not statistically independent replications.
- Remove exact duplicates; aggregate same mouse/time by median; check metadata and video date-age discrepancies. DO clinical time is FIdate, age anchored at first reported AgeW. Video time is AgeAtVid; retain missing filename dates but report conflicts when dates available. Remove visits with more than 20% missing prespecified features; train-median impute remaining missing values. Use consecutive eligible visits.
- 13 clinical candidate deficits; 12 video candidates covering locomotion, gait, exploration and grooming. Exclude nearly constant columns within training (98% dominant category), exclude FI and age from EFA.
- GroupKFold(5) by MouseID; one initial observation per training mouse for EFA. Fixed empirical midrank transform and scaling; Spearman correlation, 200 independent permutation null matrices, 95th percentile parallel analysis; MINRES/Oblimin; regression factor scores standardized on training baseline. Zero-factor PA is flagged, with exploratory one-factor fallback. Factors ordered by squared loadings and oriented by largest absolute loading; factor identities are not assumed comparable across folds.
- Persistence, train mean, OLS on same factor, Ridge on same factor (alpha=1), OLS with age and interval, Ridge all factors with age and interval; additional sex/diet sensitivity.
- MAE, RMSE, R2, Spearman, MAE skill relative to persistence. Metrics by fold/factor and cohort macro-average, no cross-fold pooling of factor labels.
- FI prediction: previous FI, previous domains, both, and age/interval sensitivity; persistence and mean baselines. DO clinical uses CFI/FIs and checks NFI agreement; video uses CFI_norm, which may reuse clinical scores across video visits (particularly B6), hence exploratory only.
- Learning curves: 10,20,40,60,80 and all available training mice, 5 repeats except full sample; fixed outer test mice, EFA trained on full outer training cohort, so curves measure regression sample size only.
- Output: results/REPORT.md, audit, provenance, factor weights and PA, held-out predictions, metric tables, learning curves and PNG plots. Scores apply to mice with available follow-up, not mortality. Multiple transitions per mouse are dependent. No causal inference or direct equivalence to original D1–D3.

## Run
The shared coworking workflow executes bash run.sh when this component's .run is changed on main.
