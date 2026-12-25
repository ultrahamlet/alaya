// Exercise the generated device functions on a CPU without CUDA or Metal.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
#define ALAYA_DEVICE 1
#include "path.h"
#ifdef ALAYA_WAVE_BATCH
#include "wave_batch.hpp"
#endif
void gpuRun(const vector<Primitive>& t,const vector<Bounds>& b,Camera c,vector<F>& rgb,const vector<DBall>& balls,const vector<DCell>& cells,const vector<int>& ids
#ifdef ALAYA_CLOUD_GRID_DEVICE
            ,const vector<float>& density,const vector<float>& sunlight,F tint
#ifndef ALAYA_MV_GPU
            ,const vector<F>& emission,int emissionOn
#endif
#ifdef ALAYA_MV_GPU
            ,const vector<F>& emission,const vector<F>& scatter,const vector<VolumeLayer>& layers,const vector<VolumeLight>& lights,const vector<float>& haze,F heatShift
#endif
#endif
#ifdef ALAYA_HAIR
            ,const vector<HairSegment>& hair,const vector<Bounds>& hairNodes
#endif
#ifdef ALAYA_SPHERES
            ,const vector<Sphere>& spheres,const vector<Bounds>& sphereNodes
#endif
#ifdef ALAYA_INSTANCES
            ,const vector<Part>&,const vector<Instance>& copies,const vector<Bounds>& copyNodes
#endif
            ){
  Scene g={t.data(),b.data(),balls.data(),cells.data(),ids.data()
#ifdef ALAYA_CLOUD_GRID_DEVICE
           ,density.data(),sunlight.data(),tint
#ifndef ALAYA_MV_GPU
           ,emission.data(),emissionOn
#endif
#ifdef ALAYA_MV_GPU
           ,emission.data(),scatter.data(),layers.data(),lights.data(),haze.data(),heatShift,int(lights.size())
#endif
#endif
  };
#ifdef ALAYA_HAIR
  g.hair=hair.data();
  g.hairNodes=hairNodes.data();
#endif
#ifdef ALAYA_SPHERES
  g.spheres=spheres.data();
  g.sphereNodes=sphereNodes.data();
#endif
#ifdef ALAYA_INSTANCES
  g.inst=copies.data();
  g.instNodes=copyNodes.data();
#endif
#ifdef ALAYA_WAVE_BATCH
  WaveBatch batch;
  while(batch.next(c,g.wave)){
    batch.start();
    fill(rgb.begin(),rgb.end(),F{0,0,0});
#endif
  for(int start=0;start<c.spp;start+=4)
    for(int j=0;j<int(rgb.size());j++)
      rgb[j]=rgb[j]+renderPixel(g,c,j,start,min(c.spp,start+4));
#ifdef ALAYA_WAVE_BATCH
    batch.write(rgb,c);
  }
#endif
}
