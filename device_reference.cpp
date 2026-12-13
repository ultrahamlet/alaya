// Exercise the generated device functions on a CPU without CUDA or Metal.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
#define ALAYA_DEVICE 1
#include "path.h"
void gpuRun(const vector<Primitive>& t,const vector<Bounds>& b,Camera c,vector<F>& rgb){
  Scene g={t.data(),b.data()};
  for(int start=0;start<c.spp;start+=4)
    for(int j=0;j<int(rgb.size());j++)
      rgb[j]=rgb[j]+renderPixel(g,c,j,start,min(c.spp,start+4));
}
