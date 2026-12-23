#!/bin/bash
# Make a new private test directory only. Never replace the resident MCP or LLM.
set -euo pipefail
cd "$(dirname "$0")"
host=bill-fox@192.168.0.183
opts=(-o ConnectTimeout=10 -o ServerAliveInterval=30)
dest="opt/Alaya7D-test-$(date +%Y%m%d-%H%M%S)-$$"
echo "CUDA 検証先 $host:~/$dest"
ssh "${opts[@]}" "$host" 'set -e
export PATH="$PATH:/usr/local/cuda/bin"
hostname
nvidia-smi --query-gpu=index,name,memory.total,memory.free --format=csv
command -v nvcc
free=$(nvidia-smi -i 0 --query-gpu=memory.free --format=csv,noheader,nounits)
echo "GPU0 free $free MiB"
if [ "$free" -lt 6144 ]; then echo "空きVRAMが6144 MiB未満のため、LLMとMCPはそのままで検証を中止します。"; exit 3; fi'
files=(env.sh run.py graph.py scene_ir.py sdf_render.py accelerator.py bench7d.py
       path.h render.cpp geometry.hpp sdf.hpp blob.hpp device_fields.h cuda.cu cuda_tree.cuh
       examples/Bulk50k.alaya examples/massive.py)
COPYFILE_DISABLE=1 tar --no-xattrs -czf - "${files[@]}" | ssh "${opts[@]}" "$host" "set -e; umask 077; mkdir -p opt; mkdir '$dest'; cd '$dest'; tar -xzf -"
ssh "${opts[@]}" "$host" "set -e; cd '$dest'; source env.sh; export CUDA_VISIBLE_DEVICES=0; python3 bench7d.py cuda"
localdir="build/${dest##*/}"
mkdir -p "$localdir"
scp "$host:$dest/build/7d/cuda.csv" "$host:$dest/build/7d/cuda-*.png" "$localdir/"
open "$localdir/cuda-10000000.png"
