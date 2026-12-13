#include <cmath>
#include <cuda_runtime.h>
#include <stdexcept>
#include <vector>
using namespace std;
#ifdef ALAYA_ACCEL
#define ALAYA_DEVICE 1
#endif
#include "path.h"
__global__ void launch(Scene g, Camera c, F *rgb, int start) {
  int j = int(blockIdx.x * blockDim.x + threadIdx.x);
  if (j >= c.w * c.h)
    return;
  F val = renderPixel(g, c, j, start, start + 4 < c.spp ? start + 4 : c.spp);
  rgb[j] = start ? rgb[j] + val : val;
}
void check(cudaError_t e) {
  if (e != cudaSuccess)
    throw runtime_error(cudaGetErrorString(e));
}
template<class T> T *upload(const vector<T>& data){
  T *p;
  check(cudaMalloc(&p,data.size()*sizeof(T)));
  check(cudaMemcpy(p,data.data(),data.size()*sizeof(T),cudaMemcpyHostToDevice));
  return p;
}
void gpuRun(const vector<Primitive> &t, const vector<Bounds> &b, Camera c,
            vector<F>& rgb,const vector<DBall>& balls,const vector<DCell>& cells,const vector<int>& ids) {
  Primitive *tr;
  Bounds *bo;
  F *out;
  size_t freeBytes,totalBytes;
  check(cudaMemGetInfo(&freeBytes,&totalBytes));
  size_t buffers=t.size()*sizeof(Primitive)+b.size()*sizeof(Bounds)+rgb.size()*sizeof(F);
  buffers+=balls.size()*sizeof(DBall)+cells.size()*sizeof(DCell)+ids.size()*sizeof(int);
  if(freeBytes<buffers+(size_t(2048)<<20))
    throw runtime_error("CUDA reserve: insufficient free VRAM");
  check(cudaMalloc(&tr, t.size() * sizeof(Primitive)));
  check(cudaMalloc(&bo, b.size() * sizeof(Bounds)));
  check(cudaMalloc(&out, rgb.size() * sizeof(F)));
  check(cudaMemcpy(tr, t.data(), t.size() * sizeof(Primitive),
                   cudaMemcpyHostToDevice));
  check(cudaMemcpy(bo, b.data(), b.size() * sizeof(Bounds),
                   cudaMemcpyHostToDevice));
  Scene scene{tr,bo,upload(balls),upload(cells),upload(ids)};
  for (int i = 0; i < c.spp; i += 4) {
    launch<<<(rgb.size() + 127) / 128, 128>>>(scene, c, out, i);
    check(cudaGetLastError());
    check(cudaDeviceSynchronize());
  }
  check(cudaMemcpy(rgb.data(), out, rgb.size() * sizeof(F),
                   cudaMemcpyDeviceToHost));
  cudaFree(const_cast<DBall*>(scene.balls));
  cudaFree(const_cast<DCell*>(scene.cells));
  cudaFree(const_cast<int*>(scene.ids));
  cudaFree(out);
  cudaFree(bo);
  cudaFree(tr);
}
