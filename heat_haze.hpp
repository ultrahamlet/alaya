#pragma once

// Included inside namespace cloud. Approximate refraction with a single
// deflection whose angle integrates a bounded refractive-index gradient.
inline F heatInverseSize{}, heatShift{};

inline void prepareHeatHaze(double time) {
  const F extent = heatMax-heatMin;
  if (extent.x<=0 || extent.y<=0 || extent.z<=0)
    throw runtime_error("Heat haze bounds collapse at render precision");
  heatInverseSize = {1/extent.x,1/extent.y,1/extent.z};
  auto offset = [time](float speed) {
    const double d = time*speed;
    if (!std::isfinite(d) || std::abs(d)*heatNoiseScale>1.e7)
      throw runtime_error("Heat haze displacement out of range");
    return float(d);
  };
  heatShift = {offset(heatVelocity.x),offset(heatVelocity.y),offset(heatVelocity.z)};
}

inline float heatMask(F p) {
  const F uvw = (p-heatMin)*heatInverseSize;
  const float edge = fmin(fmin(uvw.x,1-uvw.x),fmin(uvw.y,1-uvw.y));
  return ramp(0,.19f,edge)*ramp(0,.22f,uvw.z)*(1-ramp(.58f,1,uvw.z));
}

inline float refractiveField(F p) {
  const F q = (p-heatShift)*heatNoiseScale;
  return heatMask(p)*(noise3(q)-.5f);
}

inline bool heatRay(F origin, F ray, float hitDistance, float &split, F &refracted) {
  float near = 0, far = hitDistance;
  if (!clipBox(origin,ray,heatMin,heatMax,near,far)) return false;

  // Quadrature is independent of camera samples and continuous in time.
  constexpr int samples = 6;
  const float step = (far-near)/samples;
  const F e{.035f/heatNoiseScale,0,0};
  const F ey{0,e.x,0}, ez{0,0,e.x};
  F gradient{};
  for (int k=0; k<samples; ++k) {
    const F p = origin+ray*(near+(k+.5f)*step);
    gradient = gradient+F{refractiveField(p+e)-refractiveField(p-e),
                          refractiveField(p+ey)-refractiveField(p-ey),
                          refractiveField(p+ez)-refractiveField(p-ez)};
  }
  const F transverse = gradient-ray*dp(ray,gradient);
  const F bend = transverse*(heatStrength*step/(2*e.x));
  if (dp(bend,bend)<1.e-10f) return false;
  const float magnitude = sqrt(dp(bend,bend));
  refracted = norm(ray+bend*fmin(1.f,.16f/magnitude));
  split = near+(far-near)*.5f;
  return true;
}
