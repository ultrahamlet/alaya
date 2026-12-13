#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
export BACKEND=metal ALAYA_STRICT_GPU=1
python3 examples/bulk50k.py
python3 test_phase7c.py metal
./alaya examples/Bulk50k.alaya build/Bulk50k-Metal.png
open build/Bulk50k-Metal.png
