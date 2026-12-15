// Exercise the generated device functions on a CPU without CUDA or Metal.
#include <algorithm>
#include <cmath>
#include <vector>
using namespace std;
#define ALAYA_DEVICE 1
#include "path.h"
void gpuRun(const vector<Primitive>& t,const vector<Bounds>& b,Camera c,vector<F>& rgb,const vector<DBall>& balls,const vector<DCell>& cells,const vector<int>& ids
#ifdef ALAYA_CLOUD_GRID_DEVICE
            ,const vector<float>& density,const vector<float>& sunlight,F tint
#endif
            ){
  Scene g={t.data(),b.data(),balls.data(),cells.data(),ids.data()
#ifdef ALAYA_CLOUD_GRID_DEVICE
           ,density.data(),sunlight.data(),tint
#endif
  };
  for(int start=0;start<c.spp;start+=4)
    for(int j=0;j<int(rgb.size());j++)
      rgb[j]=rgb[j]+renderPixel(g,c,j,start,min(c.spp,start+4));
}
