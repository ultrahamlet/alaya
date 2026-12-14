#pragma once

#include <array>
#include <cstdint>
#include <vector>

struct CloudLobe { F center, radius; };
#include "cloud_scene.inc"

namespace cloud {
constexpr int nx = 208, ny = 124, nz = 100;
constexpr float extinction = 1.02f;
constexpr F sunColor{1.f, .57f, .27f};
constexpr F skyColor{.23f, .35f, .62f};
const F invSize{1 / (cloudMax.x-cloudMin.x), 1 / (cloudMax.y-cloudMin.y),
                1 / (cloudMax.z-cloudMin.z)};
const F lightDirection = norm(cloudSun);
std::vector<float> density(nx * ny * nz);
std::vector<float> sunlight(nx * ny * nz);

inline float blend(float a, float b, float w) { return a + (b - a) * w; }
inline F blend(F a, F b, float w) { return a + (b - a) * w; }
inline float ramp(float lo, float hi, float v) {
  const float t = sat((v-lo)/(hi-lo));
  return t*t*(3-2*t);
}
inline float hash(int x, int y, int z) {
  uint32_t h = uint32_t(x)*0x83d2e73bu ^ uint32_t(y)*0xa24baed5u
             ^ uint32_t(z)*0x9fb21c65u ^ cloudSeed;
  h ^= h >> 16;
  h *= 0x7feb352du;
  h ^= h >> 15;
  return float(h >> 8) / 16777216.f;
}
inline float noise(F p) {
  const int x = int(floor(p.x)), y = int(floor(p.y)), z = int(floor(p.z));
  const float u = ramp(0,1,p.x-x), v = ramp(0,1,p.y-y), w = ramp(0,1,p.z-z);
  const float a = blend(blend(hash(x,y,z), hash(x+1,y,z), u),
                        blend(hash(x,y+1,z), hash(x+1,y+1,z), u), v);
  const float b = blend(blend(hash(x,y,z+1), hash(x+1,y,z+1), u),
                        blend(hash(x,y+1,z+1), hash(x+1,y+1,z+1), u), v);
  return blend(a,b,w);
}

inline int index(int x, int y, int z) { return x + nx*(y + ny*z); }

inline float sample(const std::vector<float> &grid, F p) {
  const F u = (p-cloudMin)*invSize;
  if (u.x<0 || u.x>1 || u.y<0 || u.y>1 || u.z<0 || u.z>1) return 0;
  const F g{u.x*(nx-1), u.y*(ny-1), u.z*(nz-1)};
  const int x = std::min(int(g.x),nx-2);
  const int y = std::min(int(g.y),ny-2);
  const int z = std::min(int(g.z),nz-2);
  const float a = g.x-x, b = g.y-y, c = g.z-z;
  const int base = index(x,y,z);
  const float low = blend(blend(grid[base],grid[base+1],a),
                          blend(grid[base+nx],grid[base+nx+1],a),b);
  const int high = base + nx*ny;
  return blend(low, blend(blend(grid[high],grid[high+1],a),
                          blend(grid[high+nx],grid[high+nx+1],a),b),c);
}

inline F cell(int x, int y, int z) {
  return cloudMin + (cloudMax-cloudMin)*F{float(x)/(nx-1),float(y)/(ny-1),float(z)/(nz-1)};
}

inline float volumeDensity(F p) {
  float envelope = 0;
  for (const CloudLobe &lobe : cloudLobes) {
    const F d = p-lobe.center;
    const F q{d.x/lobe.radius.x,d.y/lobe.radius.y,d.z/lobe.radius.z};
    envelope = fmax(envelope, 1-dp(q,q));
  }
  if (envelope <= 0) return 0;
  const F warped = p + F{noise(p*.19f),noise(p*.19f+F{11,3,4}),
                           noise(p*.19f+F{-2,7,9})}*1.7f;
  const float billows = .58f*noise(warped*.53f) + .29f*noise(warped*1.05f)
                       + .13f*noise(warped*2.13f);
  const float eroded = envelope + (billows-.68f)*1.13f;
  return ramp(0,.57f,eroded) * blend(.37f,1.20f,billows);
}

inline void bake() {
  for (int z=0; z<nz; ++z)
    for (int y=0; y<ny; ++y)
      for (int x=0; x<nx; ++x)
        density[index(x,y,z)] = volumeDensity(cell(x,y,z));
  for (int z=0; z<nz; ++z)
    for (int y=0; y<ny; ++y)
      for (int x=0; x<nx; ++x) {
        const int i=index(x,y,z);
        if (density[i] <= 0 &&
            (x==0 || density[i-1]<=0) && (x==nx-1 || density[i+1]<=0) &&
            (y==0 || density[i-nx]<=0) && (y==ny-1 || density[i+nx]<=0) &&
            (z==0 || density[i-nx*ny]<=0) && (z==nz-1 || density[i+nx*ny]<=0)) continue;
        const F p=cell(x,y,z);
        float opticalDepth = 0;
        constexpr float step = .75f;
        for (int k=0; k<52; ++k) {
          opticalDepth += sample(density,p+lightDirection*((k+.5f)*step))*step;
          if (opticalDepth > 14) break;
        }
        sunlight[i]=opticalDepth;
      }
}

inline bool clip(F origin, F ray, float &near, float &far) {
  for (int i=0; i<3; ++i) {
    const float d = i==0 ? ray.x : i==1 ? ray.y : ray.z;
    const float o = i==0 ? origin.x : i==1 ? origin.y : origin.z;
    const float lo = i==0 ? cloudMin.x : i==1 ? cloudMin.y : cloudMin.z;
    const float hi = i==0 ? cloudMax.x : i==1 ? cloudMax.y : cloudMax.z;
    if (fabs(d)<1.e-7f) {
      if (o<lo || o>hi) return false;
      continue;
    }
    const float a=(lo-o)/d, b=(hi-o)/d;
    near=fmax(near,fmin(a,b));
    far=fmin(far,fmax(a,b));
    if (far<=near) return false;
  }
  return true;
}

inline F sky(F d) {
  const float elevation=ramp(0,.53f,d.z);
  const float alignment=fmax(0,dp(d,lightDirection));
  F color=blend(F{.65f,.35f,.29f},F{.072f,.159f,.38f},elevation);
  color=color+sunColor*(.50f*pow(alignment,18.f)+.36f*pow(alignment,140.f));
  return color+sunColor*(6.f*ramp(.99982f,.99994f,alignment));
}

inline F composite(F background, F origin, F ray, float far) {
  float near=0;
  if (!clip(origin,ray,near,far)) return background;
  constexpr float maxStep=.22f;
  const int count=int(ceil((far-near)/maxStep));
  const float step=(far-near)/count;
  const float alignment=fmax(0,dp(ray,lightDirection));
  const float forward=.85f+1.30f*pow(alignment,12.f);
  float transmission=1;
  F light{0,0,0};
  for (int i=0; i<count && transmission>.003f; ++i) {
    const F p=origin+ray*(near+(i+.5f)*step);
    const float rho=sample(density,p);
    if (rho<.0002f) continue;
    const float optical=sample(sunlight,p);
    const float shadow=exp(-optical*extinction);
    const float diffuse=exp(-optical*.21f);
    const float height=ramp(cloudMin.z,cloudMax.z,p.z);
    const F source=skyColor*(.34f+.25f*height)
                  + sunColor*(.34f*diffuse+.94f*forward*shadow);
    const float opacity=-expm1(-rho*extinction*step);
    light=light+source*(transmission*opacity);
    transmission*=1-opacity;
  }
  return light+background*transmission;
}
}
