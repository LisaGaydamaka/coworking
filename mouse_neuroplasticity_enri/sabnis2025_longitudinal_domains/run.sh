#!/usr/bin/env bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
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
VENV="$(mktemp -d)/venv"
"$PY" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --only-binary=:all: numpy==1.26.4 pandas==2.2.3 scipy==1.13.1 scikit-learn==1.5.2
"$VENV/bin/python" -m pip install --quiet factor-analyzer==0.5.1
mkdir -p data
for f in B6_frailty.csv DO_frailty.csv B6DO_video.csv; do
  curl -fsSL --retry 3 "https://raw.githubusercontent.com/KumarLabJax/DO-vFI-modeling/600f7bd6b5283ae8c8c8b6b5ec8c1915cfb70047/Data/$f" -o "data/$f"
done
sha256sum data/*.csv > data/SHA256SUMS
"$VENV/bin/python" -u analyze.py
