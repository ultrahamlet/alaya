#ifdef ALAYA_WAVE_BATCH
#include <chrono>
#include <fstream>
#include <iostream>
#include <cstdio>
#include <thread>
#include <string>
#endif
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
            vector<F>& rgb,const vector<DBall>& balls,const vector<DCell>& cells,const vector<int>& ids
#ifdef ALAYA_CLOUDS
            ,const vector<float>& density,const vector<float>& sunlight
#endif
            ) {
#ifdef ALAYA_WAVE_BATCH
  using Clock=chrono::steady_clock;
  auto init=Clock::now();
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
#ifdef ALAYA_CLOUDS
  const float *gridDensity=upload(density), *gridSunlight=upload(sunlight);
  check(cudaMemcpyToSymbol(cloud::deviceDensity,&gridDensity,sizeof(gridDensity)));
  check(cudaMemcpyToSymbol(cloud::deviceSunlight,&gridSunlight,sizeof(gridSunlight)));
#endif
#ifdef ALAYA_WAVE_BATCH
  cerr<<"CUDA init/upload "<<chrono::duration<double>(Clock::now()-init).count()<<" s\n";
  int index;
  F aim,up;
  float lens;
  WaveFrame &w=scene.wave;
  while(cin>>index){
    if(index<0 || index>9999 ||
       !(cin>>c.eye.x>>c.eye.y>>c.eye.z>>aim.x>>aim.y>>aim.z
            >>up.x>>up.y>>up.z>>lens>>w.amp>>w.lip>>w.freq>>w.phase
            >>w.crest>>w.angle>>w.detail))throw runtime_error("invalid wave frame");
    c.front=norm(c.eye-aim);
    F horizontal=norm(cp(up,c.front));
    c.right=horizontal*lens;
    c.up=cp(c.front,horizontal)*lens;
    for(int retry=0;;++retry){
      check(cudaMemGetInfo(&freeBytes,&totalBytes));
      if(freeBytes>=(size_t(2048)<<20))break;
      if(retry>=60)throw runtime_error("VRAM still low after 300s; resume later");
      if(!retry)cerr<<"Waiting for VRAM\n";
      this_thread::sleep_for(chrono::seconds(5));
    }
    auto startFrame=Clock::now();
#endif
  for (int i = 0; i < c.spp; i += 4) {
    launch<<<(rgb.size() + 127) / 128, 128>>>(scene, c, out, i);
    check(cudaGetLastError());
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
    auto done=Clock::now();
    char name[32];
    snprintf(name,sizeof(name),"frame-%04d.ppm",index);
    string tmp=string(name)+".part";
    ofstream file(tmp,ios::binary);
    file<<"P6\n"<<c.w<<" "<<c.h<<"\n255\n";
    for(F pixel:rgb){
      for(float x:{pixel.x,pixel.y,pixel.z}){
        if(!isfinite(x))throw runtime_error("nonfinite pixel");
        x=x/c.spp*.85;
        x=x*(2.51f*x+.03f)/(x*(2.43f*x+.59f)+.14f);
        file.put((unsigned char)(255*pow(sat(x),1/2.2f)+.5f));
      }
    }
    file.close();
    if(!file || std::rename(tmp.c_str(),name))throw runtime_error("frame write failed");
    cerr<<"frame "<<index+1<<" render+copy "<<chrono::duration<double>(done-startFrame).count()
        <<" s, total "<<chrono::duration<double>(Clock::now()-startFrame).count()<<" s\n";
  }
  if(!cin.eof())throw runtime_error("invalid batch input");
#endif
  cudaFree(const_cast<DBall*>(scene.balls));
  cudaFree(const_cast<DCell*>(scene.cells));
  cudaFree(const_cast<int*>(scene.ids));
  cudaFree(out);
  cudaFree(bo);
  cudaFree(tr);
}
