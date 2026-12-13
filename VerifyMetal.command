#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
export BACKEND=metal ALAYA_STRICT_GPU=1
python3 test_phase5.py metal
./alaya examples/Fusion.alaya build/Fusion-Metal.png
open build/Fusion-Metal.png
