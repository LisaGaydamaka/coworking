#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m pip install matplotlib==3.10.8
python3 optimize.py | tee run.log
