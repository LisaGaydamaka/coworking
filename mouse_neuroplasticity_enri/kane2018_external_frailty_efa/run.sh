#!/usr/bin/env bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
# Use a Python supported by the pinned scientific packages, not runner default 3.14.
PY=""
for ver in 3.12 3.11; do
  if command -v python$ver >/dev/null 2>&1; then PY="$(command -v python$ver)"; break; fi
  for candidate in "${RUNNER_TOOL_CACHE:-/opt/hostedtoolcache}"/Python/$ver.*/x64/bin/python; do
    if [[ -x "$candidate" ]]; then PY="$candidate"; break 2; fi
  done
done
if [[ -z "$PY" ]]; then
  python -m pip install --user uv
  export PATH="$HOME/.local/bin:$PATH"
  uv python install 3.12
  PY="$(uv python find 3.12)"
fi
"$PY" --version
VENV="$(mktemp -d)/venv"
"$PY" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --only-binary=:all: numpy==1.26.4 pandas==2.2.3 scipy==1.13.1 scikit-learn==1.5.2 lifelines==0.30.0 matplotlib==3.9.4
"$VENV/bin/python" -m pip install --quiet factor-analyzer==0.5.1
"$VENV/bin/python" -u analyze.py
