// Volumes inside the path tracer: (volume ...) entries of a scene. Included by
// path.h, first for shadow rays, then (ALAYA_VOLUME_SCATTER) for view rays.
#ifndef ALAYA_VOLUME_SCATTER
namespace drl {
FN float volumeAt(int slot, F p, float inside, float height, LOCAL F &albedo, LOCAL F &emission);
}

// Clip [0, end] of a ray to the span that covers every volume it crosses.
FN bool volumeSpan(F o, F d, float end, LOCAL float &from, LOCAL float &to) {
  const F inv = {recip(d.x), recip(d.y), recip(d.z)};
  from = end;
  to = 0;
  for (int i = 0; i < ALAYA_VOLUMES; i++) {
    const VolumeBox box = volumeBox(i);
    const F a = (box.lo - o) * inv, b = (box.hi - o) * inv;
    const float nearT = fmax(0.f, fmax(fmin(a.x, b.x), fmax(fmin(a.y, b.y), fmin(a.z, b.z))));
    const float farT = fmin(end, fmin(fmax(a.x, b.x), fmin(fmax(a.y, b.y), fmax(a.z, b.z))));
    if (farT <= nearT) continue;
    from = fmin(from, nearT);
    to = fmax(to, farT);
  }
  return to > from;
}

// Density at p. inside is 0 on the faces of the box and 1 in the middle.
FN float volumeDensity(LOCAL const VolumeBox &box, F p, LOCAL F &albedo, LOCAL F &emission) {
  const F a = p - box.lo, b = box.hi - p, size = box.hi - box.lo;
  const float inside = 2 * fmin(fmin(a.x, b.x) / size.x, fmin(fmin(a.y, b.y) / size.y, fmin(a.z, b.z) / size.z));
  if (inside <= 0) return 0;
  return drl::volumeAt(box.slot, p, inside, a.z / size.z, albedo, emission);
}

// Share of light left after the volumes along a shadow ray.
FN float volumeThrough(F o, F l, float end) {
  const int steps = ALAYA_VOLUME_SHADOW_STEPS;
  float from, to;
  if (steps == 0 || !volumeSpan(o, l, end, from, to)) return 1;
  const float step = (to - from) / steps;
  float depth = 0;
  F albedo, emission;
  for (int k = 0; k < steps && depth < 14; k++)
    for (int i = 0; i < ALAYA_VOLUMES; i++)
      depth += volumeDensity(volumeBox(i), o + l * (from + (k + .5f) * step), albedo, emission) * step;
  return exp(-depth);
}
#else
// Henyey-Greenstein phase function. mu is 1 when looking at the light.
FN float volumePhase(float g, float mu) {
  const float k = fmax(1e-4f, 1 + g * g - 2 * g * mu);
  return .0795774715f * (1 - g * g) / (k * sqrt(k));
}

// Add the light scattered toward o along [0, end] and dim what lies behind.
// Every step sends a shadow ray to every light, so objects cast shafts. One
// random offset per call removes banding.
FN void scatterVolumes(Scene g, F o, F d, float end, int steps, LOCAL F &energy, LOCAL F &result, LOCAL unsigned &s) {
  float from, to;
  if (!volumeSpan(o, d, end, from, to)) return;
  const float step = (to - from) / steps, offset = rand01(s);
  float left = 1;
  for (int k = 0; k < steps && left > .002f; k++) {
    const F p = o + d * (from + (k + offset) * step);
    float density = 0;
    F source = {0, 0, 0}, colour[ALAYA_VOLUMES];
    for (int i = 0; i < ALAYA_VOLUMES; i++) {
      const VolumeBox box = volumeBox(i);
      F albedo = {0, 0, 0}, emission = {0, 0, 0};
      const float here = volumeDensity(box, p, albedo, emission);
      density += here;
      colour[i] = albedo * here;
      source = source + (emission + albedo * box.ambient) * here;
    }
    if (density <= 0) continue;
#ifdef D_GRAPH
    for (int li = 0; li < D_LIGHTS; li++) {
      const DLight light = dLight(li);
#else
    for (const Emitter &light : emitters) {
#endif
      const F delta = light.point ? light.v - p : light.v * (-1.f);
      const float r2 = dp(delta, delta);
      const F l = norm(delta);
      const F through = shadowThrough(g, p, l, light.point ? sqrt(r2) : 1e8f);
      if (through.x <= 0 && through.y <= 0 && through.z <= 0) continue;
      F scattered = {0, 0, 0};
      for (int i = 0; i < ALAYA_VOLUMES; i++)
        scattered = scattered + colour[i] * volumePhase(volumeBox(i).g, dp(d, l));
      // A lamp is at least 20 cm across here, or the fog next to it sparkles.
      source = source + scattered * light.power * through * (light.point ? 1 / fmax(r2, .04f) : 1.f);
    }
    #ifdef __METAL_VERSION__
    const float opacity = 1.f - exp(-density * step);
#else
    const float opacity = -expm1(-density * step);
#endif
    result = result + energy * source * (left * opacity / density);
    left *= 1 - opacity;
  }
  energy = energy * left;
}
#endif
