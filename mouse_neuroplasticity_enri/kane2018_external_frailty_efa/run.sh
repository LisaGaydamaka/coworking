#!/usr/bin/env bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m pip install --quiet numpy==1.26.4 pandas==2.2.3 scipy==1.13.1 scikit-learn==1.5.2 factor-analyzer==0.5.1 lifelines==0.30.0 matplotlib==3.9.4
python analyze.py
