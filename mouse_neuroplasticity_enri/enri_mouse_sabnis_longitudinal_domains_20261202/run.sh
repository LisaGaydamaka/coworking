#!/usr/bin/env bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
# Do not use the runner's default Python 3.14: pinned SciPy needs a compatible wheel.
PY=""
for version in 3.12 3.11; do
  if command -v "python$version" >/dev/null 2>&1; then
    PY="$(command -v "python$version")"; break
  fi
  for candidate in /opt/hostedtoolcache/Python/"$version".*/x64/bin/python"$version"; do
    if [[ -x "$candidate" ]]; then PY="$candidate"; break 2; fi
  done
done
test -n "$PY" || { echo "Python 3.12 or 3.11 not available"; exit 1; }
"$PY" --version
VENV="$(mktemp -d "${RUNNER_TEMP:-/tmp}/sabnis-venv-XXXXXX")"
trap 'rm -rf "$VENV"' EXIT
"$PY" -m venv "$VENV"
P="$VENV/bin/python"
"$P" -m pip install --disable-pip-version-check --only-binary=:all: 'numpy==1.26.4' 'pandas==2.2.3' 'scipy==1.13.1' 'scikit-learn==1.5.2' 'matplotlib==3.9.4' 'tabulate==0.9.0'
"$P" -m pip install --disable-pip-version-check --no-deps 'factor-analyzer==0.5.1'
"$P" -u run_forecasts.py
