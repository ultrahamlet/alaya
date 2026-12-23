#!/bin/bash
# Make a new private test directory only. Never replace the resident MCP or LLM.
set -euo pipefail
cd "$(dirname "$0")"
if [[ $# -ne 1 || "$1" == --help ]]; then
    echo "Usage: $0 user@host" >&2
    if [[ $# -eq 1 ]]; then exit 0; fi
    exit 2
fi
host=$1
if [[ ! "$host" =~ ^([[:alnum:]_][[:alnum:]_.-]*@)?[[:alnum:]][[:alnum:].-]*$ ]]; then
    echo "Invalid SSH destination. Use user@host or an SSH host alias." >&2
    exit 2
fi
opts=(-o ConnectTimeout=10 -o ServerAliveInterval=30)
dest="opt/Alaya5-test-$(date +%Y%m%d-%H%M%S)-$$"
echo "CUDA 検証先 $host:~/$dest"
ssh "${opts[@]}" "$host" 'set -e
export PATH="$PATH:/usr/local/cuda/bin"
hostname
nvidia-smi --query-gpu=index,name,memory.total,memory.free --format=csv
command -v nvcc
free=$(nvidia-smi -i 0 --query-gpu=memory.free --format=csv,noheader,nounits)
echo "GPU0 free $free MiB"
if [ "$free" -lt 3072 ]; then echo "空きVRAMが3072 MiB未満のため、LLMとMCPはそのままで検証を中止します。"; exit 3; fi'
files=(alaya env.sh run.py graph.py scene_ir.py sdf_render.py accelerator.py test_phase5.py
       path.h render.cpp geometry.hpp sdf.hpp blob.hpp device_fields.h cuda.cu cuda_tree.cuh device_reference.cpp
       examples/*.alaya examples/*.obj)
if [[ -f build/tower.obj ]]; then files+=(build/tower.obj); fi
COPYFILE_DISABLE=1 tar -czf - "${files[@]}" | ssh "${opts[@]}" "$host" "set -e; umask 077; mkdir -p opt; mkdir '$dest'; cd '$dest'; tar -xzf -"
ssh "${opts[@]}" "$host" "set -e; cd '$dest'; source env.sh; export CUDA_VISIBLE_DEVICES=0 BACKEND=cuda ALAYA_STRICT_GPU=1; python3 test_phase5.py cuda; bash alaya examples/Fusion.alaya build/Fusion-CUDA.png"
mkdir -p build
scp "$host:$dest/build/Fusion-CUDA.png" "build/${dest##*/}.png"
open "build/${dest##*/}.png"
