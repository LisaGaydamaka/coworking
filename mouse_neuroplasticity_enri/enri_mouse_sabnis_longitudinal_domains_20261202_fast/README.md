# Sabnis longitudinal forecasting — fast run

Separate accelerated variant of ../enri_mouse_sabnis_longitudinal_domains_20261202. Same pinned source data, cleaning, three cohorts, grouped five-fold validation, train-only factor extraction and score transformation, FI comparison and metrics. Differences: 100 rather than 200 permutations for parallel analysis; six main domain prediction models (sex/diet sensitivity excluded); learning curves deferred. No changes to the earlier experiment or shared workflow.

The first full run failed before training because the default runner Python 3.14 attempted to compile pinned SciPy and lacked OpenBLAS. This variant explicitly selects Python 3.12 or 3.11, requires binary wheels for scientific dependencies and uses an isolated temporary virtual environment. The pure-Python factor-analyzer package is installed separately. Prints progress at dataset and fold boundaries.

Outputs: results/REPORT.md, audit, provenance, factor weights and parallel analysis, held-out domain and FI predictions, summary metrics. Factor identities are fold-local; FI in video data may reuse clinical scores; age in DO clinical is reconstructed from first reported age and actual visit dates. Evaluation conditional on follow-up; the same DO mice may occur in clinical and video datasets.

Run via .run trigger under the repository's existing workflow.
