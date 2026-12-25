#include <cmath>
#include <cuda_runtime.h>
#include <stdexcept>
#include <vector>
using namespace std;
#ifdef ALAYA_ACCEL
#define ALAYA_DEVICE 1
#endif
#include "path.h"
#ifdef ALAYA_WAVE_BATCH
#include <thread>
#include "wave_batch.hpp"
#endif
#ifdef ALAYA_CUDA_TREE
#include "cuda_tree.cuh"
#endif
#ifdef ALAYA_RT
#include "rt_host.hpp"
#else
template<int Samples>
__global__ void launch(Scene g, Camera c, F *rgb, int start) {
  int j = int(blockIdx.x * blockDim.x + threadIdx.x);
  if (j >= c.w * c.h)
    return;
  F val = renderPixel(g, c, j, start, start + Samples < c.spp ? start + Samples : c.spp);
  rgb[j] = start ? rgb[j] + val : val;
}
#endif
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
            vector<F>& rgb,const vector<DBall>& balls,const vector<DCell>& cells,const vector<int>& ids
#ifdef ALAYA_CLOUDS
            ,const vector<float>& density,const vector<float>& sunlight
#endif
#ifdef ALAYA_HAIR
            ,const vector<HairSegment>& hair,const vector<Bounds>& hairNodes
#endif
#ifdef ALAYA_SPHERES
            ,const vector<Sphere>& spheres,const vector<Bounds>& sphereNodes
#endif
#ifdef ALAYA_INSTANCES
            ,const vector<Part>& parts,const vector<Instance>& copies,const vector<Bounds>& copyNodes
#endif
            ) {
#ifdef ALAYA_WAVE_BATCH
  auto init=WaveBatch::Clock::now();
#endif
  Primitive *tr;
  Bounds *bo;
  F *out;
  size_t freeBytes,totalBytes;
  check(cudaMemGetInfo(&freeBytes,&totalBytes));
  size_t buffers=t.size()*sizeof(Primitive)+b.size()*sizeof(Bounds)+rgb.size()*sizeof(F);
  buffers+=balls.size()*sizeof(DBall)+cells.size()*sizeof(DCell)+ids.size()*sizeof(int);
#ifdef ALAYA_CLOUDS
  buffers+=(density.size()+sunlight.size())*sizeof(float);
#endif
#ifdef ALAYA_HAIR
  buffers+=hair.size()*sizeof(HairSegment)+hairNodes.size()*sizeof(Bounds);
#endif
#ifdef ALAYA_SPHERES
  buffers+=spheres.size()*sizeof(Sphere)+sphereNodes.size()*sizeof(Bounds);
#endif
#ifdef ALAYA_INSTANCES
  buffers+=copies.size()*sizeof(Instance)+copyNodes.size()*sizeof(Bounds);
#endif
  if(freeBytes<buffers+(size_t(2048)<<20))
    throw runtime_error("CUDA reserve: insufficient free VRAM");
  check(cudaMalloc(&tr, t.size() * sizeof(Primitive)));
  check(cudaMalloc(&bo, b.size() * sizeof(Bounds)));
  check(cudaMalloc(&out, rgb.size() * sizeof(F)));
  check(cudaMemcpy(tr, t.data(), t.size() * sizeof(Primitive),
                   cudaMemcpyHostToDevice));
  check(cudaMemcpy(bo, b.data(), b.size() * sizeof(Bounds),
                   cudaMemcpyHostToDevice));
  const DBall *devBalls=upload(balls);
  const DCell *devCells;
  const int *devIds;
#ifdef ALAYA_CUDA_TREE
  if(ids.empty()){
    DCell *builtCells;
    int *builtIds;
    gputree::build(devBalls,cells,builtCells,builtIds);
    devCells=builtCells;
    devIds=builtIds;
  }else
#endif
  {
    devCells=upload(cells);
    devIds=upload(ids);
  }
  Scene scene{tr,bo,devBalls,devCells,devIds};
#ifdef ALAYA_HAIR
  scene.hair=upload(hair);
  scene.hairNodes=upload(hairNodes);
#endif
#ifdef ALAYA_SPHERES
  scene.spheres=upload(spheres);
  scene.sphereNodes=upload(sphereNodes);
#endif
#ifdef ALAYA_INSTANCES
  scene.inst=upload(copies);
  scene.instNodes=upload(copyNodes);
#endif
#ifdef ALAYA_CLOUDS
  const float *gridDensity=upload(density), *gridSunlight=upload(sunlight);
  check(cudaMemcpyToSymbol(cloud::deviceDensity,&gridDensity,sizeof(gridDensity)));
  check(cudaMemcpyToSymbol(cloud::deviceSunlight,&gridSunlight,sizeof(gridSunlight)));
#endif
#ifdef ALAYA_RT
  rt::Tracer tracer(t
#ifdef ALAYA_HAIR
                    , hair
#endif
#ifdef ALAYA_SPHERES
                    , spheres
#endif
#ifdef ALAYA_INSTANCES
                    , parts, copies
#endif
                    );
  if (const char *list = getenv("ALAYA_RT_FRAMES")) {
    rt::Film(tracer, c.w, c.h).shoot(list, scene, c);
    c.spp = 1;   // the usual output is only a sketch then
  }
#endif
  bool singleSample = false;
#ifdef D_GRAPH
  // Optimized CUDA code can drop samples when a warp diverges in Blob tracing.
  for (int i = 0; i < D_OBJECTS; ++i)
    if (dObject(i).count) {
      singleSample = true;
      break;
    }
#endif
#ifdef ALAYA_WAVE_BATCH
  cerr<<"CUDA init/upload "<<chrono::duration<double>(WaveBatch::Clock::now()-init).count()<<" s\n";
  WaveBatch batch;
  while(batch.next(c,scene.wave)){
    for(int retry=0;;++retry){
      check(cudaMemGetInfo(&freeBytes,&totalBytes));
      if(freeBytes>=(size_t(2048)<<20))break;
      if(retry>=60)throw runtime_error("VRAM still low after 300s; resume later");
      if(!retry)cerr<<"Waiting for VRAM\n";
      this_thread::sleep_for(chrono::seconds(5));
    }
    batch.start();
#endif
  for (int i = 0; i < c.spp; i += singleSample ? 1 : 4) {
#ifdef ALAYA_RT
    tracer.run({scene, c, out, i, min(c.spp, i + (singleSample ? 1 : 4)), 0, rtAperture_, rtFocus_, nullptr, nullptr, nullptr, nullptr, c, tracer.top});
#else
    if (singleSample)
      launch<1><<<(rgb.size() + 127) / 128, 128>>>(scene, c, out, i);
    else
      launch<4><<<(rgb.size() + 127) / 128, 128>>>(scene, c, out, i);
    check(cudaGetLastError());
#endif
#ifndef ALAYA_WAVE_BATCH
    check(cudaDeviceSynchronize());
#endif
  }
  check(cudaMemcpy(rgb.data(), out, rgb.size() * sizeof(F),
                   cudaMemcpyDeviceToHost));
#ifdef ALAYA_CLOUDS
  cudaFree(const_cast<float*>(gridDensity));
  cudaFree(const_cast<float*>(gridSunlight));
#endif
#ifdef ALAYA_WAVE_BATCH
    // Blocking D2H copy above waits for all launches in the default stream.
    batch.write(rgb,c);
  }
#endif
#ifdef ALAYA_HAIR
  cudaFree(const_cast<HairSegment*>(scene.hair));
  cudaFree(const_cast<Bounds*>(scene.hairNodes));
#endif
#ifdef ALAYA_SPHERES
  cudaFree(const_cast<Sphere*>(scene.spheres));
  cudaFree(const_cast<Bounds*>(scene.sphereNodes));
#endif
#ifdef ALAYA_INSTANCES
  cudaFree(const_cast<Instance*>(scene.inst));
  cudaFree(const_cast<Bounds*>(scene.instNodes));
#endif
  cudaFree(const_cast<DBall*>(scene.balls));
  cudaFree(const_cast<DCell*>(scene.cells));
  cudaFree(const_cast<int*>(scene.ids));
  cudaFree(out);
  cudaFree(bo);
  cudaFree(tr);
}
