"""Optional LLVM PTX syntax/codegen probe, not a linked CUDA runtime test."""
import os
from pathlib import Path
from accelerator import device_code
from scene_ir import read_scene
from sdf_render import generate,vec,num
import subprocess
# Compile just the compute kernel, with device math declared but not linked.
src="""#define __CUDACC__ 1
#define __global__ __attribute__((global))
#define __device__ __attribute__((device))
#define __host__ __attribute__((host))
#define ALAYA_ACCEL 1
#include <__clang_cuda_builtin_vars.h>
"""
for f in 'exp sqrt floor fabs cos sin'.split():
 src+=f'extern "C" __device__ float {f}(float);\n'
for f in 'pow fmin fmax copysign'.split():
 src+=f'extern "C" __device__ float {f}(float,float);\n'
cu=Path('cuda.cu').read_text()
Path('build/probe.cu').write_text(src+cu[cu.index('#ifdef ALAYA_ACCEL'):cu.index('void check')])
for name in ('Bulk50k','Fusion','Studio','Radio','Hybrid'):
 scene=read_scene(Path('examples',name+'.alaya'))
 Path('build/device.inc').write_text(device_code(scene,generate,vec,num))
 subprocess.run([os.getenv('ALAYA_CLANG','/opt/homebrew/opt/llvm/bin/clang++'),'--cuda-device-only','-std=c++17','-O2','--cuda-gpu-arch=sm_86','-Xclang','-target-feature','-Xclang','+ptx75','-nocudainc','-nocudalib','-iquote','.','-Ibuild','-S','build/probe.cu','-o',f'build/{name}.ptx'],check=True)
 print(name,'PTX',Path('build',name+'.ptx').stat().st_size)
