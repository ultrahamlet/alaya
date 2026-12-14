#pragma once

// Included by cloud_volume.hpp inside namespace cloud after the grid helpers.
constexpr size_t volumeCount = sizeof(volumeConfigs)/sizeof(volumeConfigs[0]);

struct VolumeGrid {
  F inverseSize{};
  std::vector<float> density;
  std::vector<float> sunlight;
  std::vector<F> emission;
#ifdef ALAYA_VOLUME_SCATTER_EMISSION
  std::vector<F> scatteredEmission;
#endif
};

inline std::array<VolumeGrid, volumeCount> volumes;

#ifdef ALAYA_VOLUME_DIRECT_LIGHT
struct VolumeLight { F position, power; float radiusSquared; };
inline std::vector<VolumeLight> emissionLights;

// Integrate emitting voxels into a small set of spatially distributed samples.
struct LightBin {
  double x{}, y{}, z{}, weight{}, red{}, green{}, blue{};

  void add(F position, F emitted, double contribution) {
    const double r = emitted.x*contribution, g = emitted.y*contribution,
                 b = emitted.z*contribution;
    const double w = .2126*r+.7152*g+.0722*b;
    red += r; green += g; blue += b;
    x += position.x*w; y += position.y*w; z += position.z*w;
    weight += w;
  }

  void finish(float radius) const {
    if (weight <= 0) return;
    emissionLights.push_back({
      {float(x/weight),float(y/weight),float(z/weight)},
      {float(red),float(green),float(blue)}, radius*radius
    });
  }
};
#endif

inline F volumeCell(const VolumeConfig &config, int x, int y, int z) {
  return config.lower+(config.upper-config.lower)*F{
    float(x)/(nx-1),float(y)/(ny-1),float(z)/(nz-1)};
}

inline float interior(const VolumeConfig &config, F p) {
  float envelope = 0;
  for (size_t i=0; i<config.lobeCount; ++i) {
    const auto &lobe = config.lobes[i];
    const F d = p-lobe.center;
    const F q{d.x/lobe.radius.x,d.y/lobe.radius.y,d.z/lobe.radius.z};
    envelope = fmax(envelope,1-dp(q,q));
  }
  return envelope;
}

inline void bakeDensity(size_t layer, double time) {
  const auto &config = volumeConfigs[layer];
  auto &volume = volumes[layer];
  const F extent = config.upper-config.lower;
  if (extent.x <= 0 || extent.y <= 0 || extent.z <= 0)
    throw runtime_error("Volume bounds collapse at render precision: "+std::string(config.name));
  volume.inverseSize = {1/extent.x,1/extent.y,1/extent.z};
  volume.density.resize(nx*ny*nz);
  volume.sunlight.resize(volume.density.size());
  drvolume::Field field;
  field.load(config.shader,config.params,config.paramCount,false,time);
#ifdef ALAYA_VOLUME_DIRECT_LIGHT
  std::array<LightBin, 12> bins{};
  const double voxelVolume = (double(extent.x)/(nx-1))*(double(extent.y)/(ny-1))*(double(extent.z)/(nz-1));
  const double lightScale = voxelVolume*extinction*config.directStrength;
#endif
  for (int z=0; z<nz; ++z)
    for (int y=0; y<ny; ++y)
      for (int x=0; x<nx; ++x) {
        const F p = volumeCell(config,x,y,z);
        const float inside = interior(config,p);
        if (inside <= 0) continue;
        const int i = index(x,y,z);
        F emitted{};
        volume.density[i] = field.sample(p,inside,float(z)/(nz-1),emitted);
        if (volume.density[i] > 0 && (emitted.x > 0 || emitted.y > 0 || emitted.z > 0)) {
          if (volume.emission.empty()) volume.emission.resize(volume.density.size());
          volume.emission[i] = emitted;
#ifdef ALAYA_VOLUME_DIRECT_LIGHT
          if (lightScale > 0) {
            const int bin = (2*x/nx)+2*(2*y/ny)+4*(3*z/nz);
            bins[bin].add(p,emitted,lightScale*volume.density[i]);
          }
#endif
        }
      }
#ifdef ALAYA_VOLUME_DIRECT_LIGHT
  for (const auto &bin : bins) bin.finish(config.lightRadius);
#endif
}

inline float volumeOpticalDepth(F p, F direction, float distance, float stepLimit) {
  float optical = 0;
  for (size_t layer=0; layer<volumeCount && optical<14; ++layer) {
    const auto &config = volumeConfigs[layer];
    const auto &volume = volumes[layer];
    float near = 0, far = distance;
    if (!clipBox(p,direction,config.lower,config.upper,near,far)) continue;
    const F extent = config.upper-config.lower;
    const float targetStep = fmin(stepLimit,fmin(extent.x,fmin(extent.y,extent.z))/24);
    const int count = int(fmin(128.f,ceil((far-near)/targetStep)));
    const float step = (far-near)/count;
    for (int k=0; k<count && optical<14; ++k) {
      const F q = p+direction*(near+(k+.5f)*step);
      optical += sampleGrid(volume.density.data(),q,config.lower,volume.inverseSize)*step;
    }
  }
  return optical;
}

inline float extinctionAlongSun(F p) {
  return volumeOpticalDepth(p,lightDirection(),std::numeric_limits<float>::infinity(),.75f);
}

#ifdef ALAYA_VOLUME_SCATTER_EMISSION
inline void bakeScatteredEmission(Scene scene, size_t layer) {
  const auto &config = volumeConfigs[layer];
  auto &volume = volumes[layer];
  if (!config.scatterEmission || emissionLights.empty()) return;
  volume.scatteredEmission.resize(volume.density.size());
  constexpr float isotropicPhase = .0795774715f;
  for (int z=0; z<nz; ++z)
    for (int y=0; y<ny; ++y)
      for (int x=0; x<nx; ++x) {
        const int i = index(x,y,z);
        if (volume.density[i] <= 0) continue;
        const F p = volumeCell(config,x,y,z);
        F irradiance{};
        for (const auto &light : emissionLights) {
          const F delta = light.position-p;
          const float r2 = dp(delta,delta);
          if (r2 <= 1.e-8f) continue;
          const float distance = sqrt(r2);
          const F direction = delta*(1.f/distance);
          if (intersectScene(scene,p,direction,distance,true).index>=0) continue;
          const float optical = volumeOpticalDepth(p,direction,distance,.18f);
          const float falloff = exp(-optical*extinction)/(r2+light.radiusSquared);
          irradiance = irradiance+light.power*falloff;
        }
        volume.scatteredEmission[i] = irradiance*config.tint*isotropicPhase;
      }
}
#endif

#ifdef ALAYA_GOD_RAYS
inline std::vector<float> hazeOpticalDepth;

inline void bakeHaze() {
  if (!hazeCloudShadows) return;
  const F extent = hazeMax-hazeMin;
  if (extent.x <= 0 || extent.y <= 0 || extent.z <= 0)
    throw runtime_error("God-ray haze bounds collapse at render precision");
  hazeOpticalDepth.resize(nx*ny*nz);
  for (int z=0; z<nz; ++z)
    for (int y=0; y<ny; ++y)
      for (int x=0; x<nx; ++x) {
        const F p = hazeMin+extent*F{float(x)/(nx-1),float(y)/(ny-1),float(z)/(nz-1)};
        hazeOpticalDepth[index(x,y,z)] = extinctionAlongSun(p);
      }
}
#endif

inline void bake([[maybe_unused]] Scene scene) {
#ifdef ALAYA_VOLUME_DIRECT_LIGHT
  emissionLights.clear();
#endif
  const char *rawTime = getenv("ALAYA_VOLUME_TIME");
  const double time = rawTime ? std::stod(rawTime) : 0.;
  if (!std::isfinite(time)) throw runtime_error("Invalid volume time");
#ifdef ALAYA_HEAT_HAZE
  prepareHeatHaze(time);
#endif
  for (size_t layer=0; layer<volumeCount; ++layer) {
    cerr << "Baking volume " << volumeConfigs[layer].name << "\n";
    bakeDensity(layer,time);
  }
  // All density grids are available before any layer computes sunlight.
  for (size_t layer=0; layer<volumeCount; ++layer) {
    auto &volume = volumes[layer];
    for (int z=0; z<nz; ++z)
      for (int y=0; y<ny; ++y)
        for (int x=0; x<nx; ++x) {
          const int i = index(x,y,z);
          if (volume.density[i] > 0)
            volume.sunlight[i] = extinctionAlongSun(volumeCell(volumeConfigs[layer],x,y,z));
        }
#ifdef ALAYA_VOLUME_SCATTER_EMISSION
    bakeScatteredEmission(scene,layer);
#endif
  }
#ifdef ALAYA_GOD_RAYS
  bakeHaze();
#endif
}

struct RayVolumeInterval { float near, far, step; };

inline F composite(F background, F origin, F ray, float hitDistance) {
  std::array<RayVolumeInterval, volumeCount> intervals{};
#ifdef ALAYA_GOD_RAYS
  std::array<float, 2*(volumeCount+1)> endpoints{};
  float hazeNear = 0, hazeFar = hitDistance;
#else
  std::array<float, 2*volumeCount> endpoints{};
#endif
  size_t endpointCount = 0;
  for (size_t layer=0; layer<volumeCount; ++layer) {
    const auto &config = volumeConfigs[layer];
    float near = 0, far = hitDistance;
    if (!clipBox(origin,ray,config.lower,config.upper,near,far)) continue;
    const F extent = config.upper-config.lower;
    const float step = fmin(.22f,fmin(extent.x,fmin(extent.y,extent.z))/24);
    intervals[layer] = {near,far,step};
    endpoints[endpointCount++] = near;
    endpoints[endpointCount++] = far;
  }
#ifdef ALAYA_GOD_RAYS
  const bool intersectsHaze = clipBox(origin,ray,hazeMin,hazeMax,hazeNear,hazeFar);
  if (intersectsHaze) {
    endpoints[endpointCount++] = hazeNear;
    endpoints[endpointCount++] = hazeFar;
  }
  const float phase = intersectsHaze ? hazePhase(ray) : 0.f;
#endif
  if (!endpointCount) return background;
  std::sort(endpoints.begin(),endpoints.begin()+endpointCount);
  const float forward = .85f+1.30f*pow(fmax(0,dp(ray,lightDirection())),12.f);
  float transmission = 1;
  F light{};
  for (size_t i=1; i<endpointCount && transmission>.003f; ++i) {
    const float start = endpoints[i-1], end = endpoints[i];
    if (end<=start) continue;
    std::array<size_t, volumeCount> active{};
    size_t activeCount = 0;
    float targetStep = .22f;
    for (size_t layer=0; layer<volumeCount; ++layer) {
      const auto &interval = intervals[layer];
      if (interval.near<=start && interval.far>=end) {
        active[activeCount++] = layer;
        targetStep = fmin(targetStep,interval.step);
      }
    }
#ifdef ALAYA_GOD_RAYS
    const bool sampleHaze = intersectsHaze && hazeNear<=start && hazeFar>=end;
    if (!activeCount && !sampleHaze) continue;
#else
    if (!activeCount) continue;
#endif
    const int steps = int(fmin(8192.f,ceil((end-start)/targetStep)));
    const float step = (end-start)/steps;
    for (int k=0; k<steps && transmission>.003f; ++k) {
      const F p = origin+ray*(start+(k+.5f)*step);
      float totalDensity = 0;
      F weightedSource{};
      for (size_t j=0; j<activeCount; ++j) {
        const size_t layer = active[j];
        const auto &config = volumeConfigs[layer];
        const auto &volume = volumes[layer];
        const float rho = sampleGrid(volume.density.data(),p,config.lower,volume.inverseSize);
        if (rho < .0002f) continue;
        const float optical = sampleGrid(volume.sunlight.data(),p,config.lower,volume.inverseSize);
        const float height = ramp(config.lower.z,config.upper.z,p.z);
        const float direct = .94f*forward*exp(-optical*extinction);
        F source = (skyColor*(.34f+.25f*height)+sunColor*(.34f*exp(-optical*.21f)+direct))*config.tint;
        if (!volume.emission.empty())
          source = source+sampleGrid(volume.emission.data(),p,config.lower,volume.inverseSize);
#ifdef ALAYA_VOLUME_SCATTER_EMISSION
        if (!volume.scatteredEmission.empty())
          source = source+sampleGrid(volume.scatteredEmission.data(),p,config.lower,volume.inverseSize);
#endif
        totalDensity += rho;
        weightedSource = weightedSource+source*rho;
      }
#ifdef ALAYA_GOD_RAYS
      if (sampleHaze) {
        const float rhoHaze = hazeAt(p)/extinction;
        if (rhoHaze>0) {
          const float optical = hazeCloudShadows
            ? sampleGrid(hazeOpticalDepth.data(),p,hazeMin,hazeInverseSize()) : 0.f;
          weightedSource = weightedSource+hazeSource(phase,exp(-optical*extinction))*rhoHaze;
          totalDensity += rhoHaze;
        }
      }
#endif
      if (totalDensity<=0) continue;
      const float opacity = -expm1(-totalDensity*extinction*step);
      light = light+weightedSource*(transmission*opacity/totalDensity);
      transmission *= 1-opacity;
    }
  }
  return light+background*transmission;
}
