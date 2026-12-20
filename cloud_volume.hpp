#pragma once

#ifndef ALAYA_CLOUD_GRID_DEVICE
#include <array>
#include <cstdint>
#include <limits>
#include <vector>

struct CloudLobe { F center, radius; };
#ifdef ALAYA_DR_VOLUME
struct DRVolumeParam {
  const char *name;
  int size;
  double values[3];
  double velocity[3]{};
};
struct VolumeConfig {
  const char *name;
  F lower, upper;
  const CloudLobe *lobes;
  size_t lobeCount;
  const char *shader;
  const DRVolumeParam *params;
  size_t paramCount;
  F tint;
  float directStrength, lightRadius;
  bool scatterEmission;
};
#endif
#endif
#ifdef ALAYA_CLOUD_GRID_DEVICE
#include "cloud_device.inc"
#else
#include "cloud_scene.inc"
#endif

#ifdef ALAYA_DR_VOLUME
#include "dr_volume.hpp"
#endif
namespace cloud {
#ifdef ALAYA_MULTI_VOLUME
#ifdef __METAL_VERSION__
constexpr constant int nx = int(208*volumeGridScale), ny = int(124*volumeGridScale), nz = int(100*volumeGridScale);
#else
constexpr int nx = int(208*volumeGridScale), ny = int(124*volumeGridScale), nz = int(100*volumeGridScale);
#endif
#else
#ifdef __METAL_VERSION__
constant int nx = 208, ny = 124, nz = 100;
#else
constexpr int nx = 208, ny = 124, nz = 100;
#endif
#endif
#ifdef __METAL_VERSION__
constant float extinction = 1.02f;
constant F sunColor{1.f, .57f, .27f};
constant F skyColor{.23f, .35f, .62f};
#else
constexpr float extinction = 1.02f;
constexpr F sunColor{1.f, .57f, .27f};
constexpr F skyColor{.23f, .35f, .62f};
#endif
FN F lightDirection() { return norm(cloudSun); }

FN float blend(float a, float b, float w) { return a + (b - a) * w; }
FN F blend(F a, F b, float w) { return a + (b - a) * w; }
FN float ramp(float lo, float hi, float v) {
  const float t = sat((v-lo)/(hi-lo));
  return t*t*(3-2*t);
}
FN int index(int x, int y, int z) { return x + nx*(y + ny*z); }

template <typename T>
FN T sampleGrid(DEV const T *grid, F p, F lower, F inverseSize) {
  const F u = (p-lower)*inverseSize;
  if (u.x<0 || u.x>1 || u.y<0 || u.y>1 || u.z<0 || u.z>1) return T{};
  const F g{u.x*(nx-1), u.y*(ny-1), u.z*(nz-1)};
  const int x = int(g.x) < nx-2 ? int(g.x) : nx-2;
  const int y = int(g.y) < ny-2 ? int(g.y) : ny-2;
  const int z = int(g.z) < nz-2 ? int(g.z) : nz-2;
  const float a = g.x-x, b = g.y-y, c = g.z-z;
  const int base = index(x,y,z);
  const T low = blend(blend(grid[base],grid[base+1],a),
                          blend(grid[base+nx],grid[base+nx+1],a),b);
  const int high = base + nx*ny;
  return blend(low, blend(blend(grid[high],grid[high+1],a),
                          blend(grid[high+nx],grid[high+nx+1],a),b),c);
}

FN bool clipBox(F origin, F ray, F lower, F upper, LOCAL float &near, LOCAL float &far) {
  for (int i=0; i<3; ++i) {
    const float d = i==0 ? ray.x : i==1 ? ray.y : ray.z;
    const float o = i==0 ? origin.x : i==1 ? origin.y : origin.z;
    const float lo = i==0 ? lower.x : i==1 ? lower.y : lower.z;
    const float hi = i==0 ? upper.x : i==1 ? upper.y : upper.z;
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

FN F sky(F d) {
  const float elevation=ramp(0,.53f,d.z);
  const float alignment=fmax(0.f,dp(d,lightDirection()));
  F color=blend(F{.65f,.35f,.29f},F{.072f,.159f,.38f},elevation);
  color=color+sunColor*(.50f*pow(alignment,18.f)+.36f*pow(alignment,140.f));
  return color+sunColor*(6.f*ramp(.99982f,.99994f,alignment));
}

#ifdef ALAYA_GOD_RAYS
FN F hazeInverseSize() {
  return {1/(hazeMax.x-hazeMin.x),1/(hazeMax.y-hazeMin.y),1/(hazeMax.z-hazeMin.z)};
}
FN float hazeAt(F p) {
  const float altitude = (p.z-hazeBottom)/(hazeTop-hazeBottom);
  const F uvw = (p-hazeMin)*hazeInverseSize();
  const float horizontal = fmin(fmin(uvw.x,1-uvw.x),fmin(uvw.y,1-uvw.y));
  return hazeDensity * ramp(0,.10f,horizontal)
       * ramp(0,.12f,altitude) * (1-ramp(.60f,1,altitude));
}

FN float hazePhase(F ray) {
  const float g = hazeAnisotropy;
  const float mu = fmin(1.f,fmax(-1.f,dp(ray,lightDirection())));
  return (1-g*g)/pow(1+g*g-2*g*mu,1.5f);
}

FN F hazeSource(float phase, float visibility) {
  return skyColor*.18f + sunColor*(hazeIntensity*phase*visibility);
}
#endif

#ifdef ALAYA_HEAT_HAZE
#include "heat_haze.hpp"
#endif
#ifdef ALAYA_MULTI_VOLUME
#include "multi_volume.hpp"
#else
FN F invSize() {
  return {1 / (cloudMax.x-cloudMin.x), 1 / (cloudMax.y-cloudMin.y),
          1 / (cloudMax.z-cloudMin.z)};
}
#ifndef ALAYA_CLOUD_GRID_DEVICE
// The host bakes both grids. A CUDA kernel reads device copies of them.
#ifdef __CUDACC__
__device__ const float *deviceDensity;
__device__ const float *deviceSunlight;
#else
std::vector<float> density(nx * ny * nz);
std::vector<float> sunlight(nx * ny * nz);
#endif
FN const float *densityData() {
#ifdef __CUDA_ARCH__
  return deviceDensity;
#elif defined(__CUDACC__)
  return nullptr;
#else
  return density.data();
#endif
}
FN const float *sunlightData() {
#ifdef __CUDA_ARCH__
  return deviceSunlight;
#elif defined(__CUDACC__)
  return nullptr;
#else
  return sunlight.data();
#endif
}
#ifdef ALAYA_DR_VOLUME
// Allocate RGB storage only for a volume with emitting material.
std::vector<F> emission;
#endif

#endif
template <typename T>
FN T sample(DEV const T *grid, F p) {
  return sampleGrid(grid,p,cloudMin,invSize());
}

FN bool clip(F origin, F ray, LOCAL float &near, LOCAL float &far) {
  return clipBox(origin,ray,cloudMin,cloudMax,near,far);
}

#if !defined(__CUDACC__) && !defined(ALAYA_CLOUD_GRID_DEVICE)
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

inline F cell(int x, int y, int z) {
  return cloudMin + (cloudMax-cloudMin)*F{float(x)/(nx-1),float(y)/(ny-1),float(z)/(nz-1)};
}

inline float volumeDensity(F p, F &emitted) {
  float envelope = 0;
  for (const CloudLobe &lobe : cloudLobes) {
    const F d = p-lobe.center;
    const F q{d.x/lobe.radius.x,d.y/lobe.radius.y,d.z/lobe.radius.z};
    envelope = fmax(envelope, 1-dp(q,q));
  }
  if (envelope <= 0) return 0;
#ifdef ALAYA_DR_VOLUME
  return drvolume::field.sample(p,envelope,(p.z-cloudMin.z)*invSize().z,emitted);
#else
  const F warped = p + F{noise(p*.19f),noise(p*.19f+F{11,3,4}),
                           noise(p*.19f+F{-2,7,9})}*1.7f;
  const float billows = .58f*noise(warped*.53f) + .29f*noise(warped*1.05f)
                       + .13f*noise(warped*2.13f);
  const float eroded = envelope + (billows-.68f)*1.13f;
  return ramp(0,.57f,eroded) * blend(.37f,1.20f,billows);
#endif
}

#ifdef ALAYA_GOD_RAYS
inline float sunOpticalDepth(F p) {
  float near = 0, far = std::numeric_limits<float>::infinity();
  if (!clip(p,lightDirection(),near,far)) return 0;
  const int count = std::clamp(int(ceil((far-near)/.75f)),1,256);
  const float step = (far-near)/count;
  float opticalDepth = 0;
  for (int k=0; k<count && opticalDepth<14; ++k)
    opticalDepth += sample(density.data(),p+lightDirection()*(near+(k+.5f)*step))*step;
  return opticalDepth;
}
#endif

inline void bake(Scene) {
#ifdef ALAYA_DR_VOLUME
  drvolume::field.load(drShaderName, drParams.data(), drParams.size(), drLegacyCloud);
  emission.clear();
#endif
  for (int z=0; z<nz; ++z)
    for (int y=0; y<ny; ++y)
      for (int x=0; x<nx; ++x) {
        const int i = index(x,y,z);
        F emitted{};
        density[i] = volumeDensity(cell(x,y,z),emitted);
#ifdef ALAYA_DR_VOLUME
        if (density[i] > 0 && (emitted.x > 0 || emitted.y > 0 || emitted.z > 0)) {
          if (emission.empty()) emission.resize(density.size());
          emission[i] = emitted;
        }
#endif
      }
  for (int z=0; z<nz; ++z)
    for (int y=0; y<ny; ++y)
      for (int x=0; x<nx; ++x) {
        const int i=index(x,y,z);
        const F p=cell(x,y,z);
        if (density[i] <= 0 &&
#ifdef ALAYA_GOD_RAYS
            hazeAt(p) <= 0 &&
#endif
            (x==0 || density[i-1]<=0) && (x==nx-1 || density[i+1]<=0) &&
            (y==0 || density[i-nx]<=0) && (y==ny-1 || density[i+nx]<=0) &&
            (z==0 || density[i-nx*ny]<=0) && (z==nz-1 || density[i+nx*ny]<=0)) continue;
#ifdef ALAYA_GOD_RAYS
        sunlight[i] = sunOpticalDepth(p);
#else
        float opticalDepth = 0;
        constexpr float step = .75f;
        for (int k=0; k<52; ++k) {
          opticalDepth += sample(density.data(),p+lightDirection()*((k+.5f)*step))*step;
          if (opticalDepth > 14) break;
        }
        sunlight[i]=opticalDepth;
#endif
      }
}

#endif

#ifdef ALAYA_METAL_CLOUD
inline F bakedTint() {
#ifdef ALAYA_DR_VOLUME
  if (drLegacyCloud) {
    const auto &tint = drvolume::field.globals.Cl;
    return {float(tint[0]),float(tint[1]),float(tint[2])};
  }
  return drTint;
#else
  return {1,1,1};
#endif
}
#endif

FN F composite(F background, F origin, F ray, float far
#ifdef ALAYA_CLOUD_GRID_DEVICE
               , DEV const float *densityGrid, DEV const float *sunlightGrid, F tint, DEV const F *emissionGrid, int emissionOn
#endif
               ) {
#ifndef ALAYA_CLOUD_GRID_DEVICE
  const float *densityGrid = densityData(), *sunlightGrid = sunlightData();
#endif
  float near=0;
  if (!clip(origin,ray,near,far)) return background;
  constexpr float maxStep=.22f;
  const int count=int(ceil((far-near)/maxStep));
  const float step=(far-near)/count;
  const float alignment=fmax(0.f,dp(ray,lightDirection()));
  const float forward=.85f+1.30f*pow(alignment,12.f);
#ifdef ALAYA_GOD_RAYS
  const float phase = hazePhase(ray);
#endif
  float transmission=1;
  F light{0,0,0};
  for (int i=0; i<count && transmission>.003f; ++i) {
    const F p=origin+ray*(near+(i+.5f)*step);
    const float rho=sample(densityGrid,p);
#ifdef ALAYA_GOD_RAYS
    const float fog = hazeAt(p);
    if (rho<.0002f && fog<=0.f) continue;
#else
    if (rho<.0002f) continue;
#endif
    const float optical=sample(sunlightGrid,p);
    const float shadow=exp(-optical*extinction);
    const float diffuse=exp(-optical*.21f);
    const float height=ramp(cloudMin.z,cloudMax.z,p.z);
    F source=skyColor*(.34f+.25f*height)
                  + sunColor*(.34f*diffuse+.94f*forward*shadow);
#ifdef ALAYA_CLOUD_GRID_DEVICE
    source=source*tint;
    if (emissionOn) source=source+sample(emissionGrid,p);
#elif defined(ALAYA_DR_VOLUME)
    if (drLegacyCloud) {
      const auto &tint=drvolume::field.globals.Cl;
      source=source*F{float(tint[0]),float(tint[1]),float(tint[2])};
    } else {
      source=source*drTint;
    }
    if (!emission.empty()) source=source+sample(emission.data(),p);
#endif
#ifdef ALAYA_GOD_RAYS
    if (fog>0.f) {
      // Combine both extinction coefficients over this camera-ray interval.
      const float cloudExtinction = rho*extinction;
      const float combined = cloudExtinction+fog;
      const float sunVisibility = hazeCloudShadows ? shadow : 1.f;
      const F fogSource = hazeSource(phase,sunVisibility);
#ifdef ALAYA_CLOUD_GRID_DEVICE
      const float hazeTau = combined*step;
      const float opacity = hazeTau < .01f ? hazeTau*(1.f-hazeTau*(.5f-hazeTau/6.f)) : 1.f-exp(-hazeTau);
#else
      const float opacity = -expm1(-combined*step);
#endif
      const F mixture = (source*cloudExtinction+fogSource*fog)*(1.f/combined);
      light=light+mixture*(transmission*opacity);
      transmission*=1-opacity;
      continue;
    }
#endif
#ifdef ALAYA_CLOUD_GRID_DEVICE
    // Avoid cancellation for small optical depths using only MSL core math.
    const float tau = rho*extinction*step;
    const float opacity = tau < .01f ? tau*(1.f-tau*(.5f-tau/6.f)) : 1.f-exp(-tau);
#else
    const float opacity=-expm1(-rho*extinction*step);
#endif
    light=light+source*(transmission*opacity);
    transmission*=1-opacity;
  }
  return light+background*transmission;
}
#endif
}
