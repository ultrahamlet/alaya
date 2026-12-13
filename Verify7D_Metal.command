#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
source env.sh
python3 bench7d.py metal
open build/7d/metal-10000000.png
