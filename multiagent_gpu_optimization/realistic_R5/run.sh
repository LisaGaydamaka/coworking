#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pip install numpy scipy matplotlib
OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 python3 optimize_r5.py | tee run.log
