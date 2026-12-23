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

#ifdef ALAYA_FAST_ISECT
// Optional (ALAYA_VOLUME_BAKE=<cell size>): each volume shader is sampled once on a
// regular grid and read back trilinearly. Off by default, as it approximates the shader.
struct VolumeGrid {
  vector<float> cell;   // density, albedo rgb, emission rgb
  int n[3] = {0, 0, 0};
  F lo = {0, 0, 0}, inv = {0, 0, 0};
};
inline vector<VolumeGrid> volumeGrids;   // by shader slot

FN float volumeFromGrid(const VolumeGrid &g, F p, LOCAL F &albedo, LOCAL F &emission) {
  const float fx = (p.x - g.lo.x) * g.inv.x, fy = (p.y - g.lo.y) * g.inv.y, fz = (p.z - g.lo.z) * g.inv.z;
  const int x = fmax(0.f, fmin(float(g.n[0] - 2), floor(fx)));
  const int y = fmax(0.f, fmin(float(g.n[1] - 2), floor(fy)));
  const int z = fmax(0.f, fmin(float(g.n[2] - 2), floor(fz)));
  const float tx = fx - x, ty = fy - y, tz = fz - z;
  float r[7] = {0, 0, 0, 0, 0, 0, 0};
  for (int k = 0; k < 8; k++) {
    const int dx = k & 1, dy = k >> 1 & 1, dz = k >> 2;
    const float w = (dx ? tx : 1 - tx) * (dy ? ty : 1 - ty) * (dz ? tz : 1 - tz);
    const float *c = &g.cell[7 * (size_t(z + dz) * g.n[1] * g.n[0] + size_t(y + dy) * g.n[0] + x + dx)];
    for (int j = 0; j < 7; j++) r[j] += w * c[j];
  }
  albedo = {r[1], r[2], r[3]};
  emission = {r[4], r[5], r[6]};
  return r[0];
}
#endif

// Density at p. inside is 0 on the faces of the box and 1 in the middle.
FN float volumeDensity(LOCAL const VolumeBox &box, F p, LOCAL F &albedo, LOCAL F &emission) {
  const F a = p - box.lo, b = box.hi - p, size = box.hi - box.lo;
  const float inside = 2 * fmin(fmin(a.x, b.x) / size.x, fmin(fmin(a.y, b.y) / size.y, fmin(a.z, b.z) / size.z));
  if (inside <= 0) return 0;
#ifdef ALAYA_FAST_ISECT
  if (size_t(box.slot) < volumeGrids.size() && !volumeGrids[box.slot].cell.empty())
    return volumeFromGrid(volumeGrids[box.slot], p, albedo, emission);
#endif
  return drl::volumeAt(box.slot, p, inside, a.z / size.z, albedo, emission);
}

#ifdef ALAYA_FAST_ISECT
// Called once before rendering; does nothing unless ALAYA_VOLUME_BAKE is set.
inline void bakeVolumes(unsigned threads) {
  const char *env = getenv("ALAYA_VOLUME_BAKE");
  const float want = env ? float(atof(env)) : 0.f;
  if (want <= 0) return;
  for (int i = 0; i < ALAYA_VOLUMES; i++) {
    const VolumeBox box = volumeBox(i);
    const F size = box.hi - box.lo;
    float cellSize = want;
    auto count = [&](float c) { return (size_t(size.x / c) + 2) * (size_t(size.y / c) + 2) * (size_t(size.z / c) + 2); };
    while (count(cellSize) > 60000000) cellSize *= 1.25f;
    if (size_t(box.slot) >= volumeGrids.size()) volumeGrids.resize(box.slot + 1);
    VolumeGrid &g = volumeGrids[box.slot];
    g.n[0] = int(size.x / cellSize) + 2; g.n[1] = int(size.y / cellSize) + 2; g.n[2] = int(size.z / cellSize) + 2;
    g.lo = box.lo;
    g.inv = {1 / cellSize, 1 / cellSize, 1 / cellSize};
    g.cell.assign(7 * size_t(g.n[0]) * g.n[1] * g.n[2], 0.f);
    std::atomic<int> next{0};
    auto work = [&]() {
      for (int z; (z = next++) < g.n[2];)
        for (int y = 0; y < g.n[1]; y++)
          for (int x = 0; x < g.n[0]; x++) {
            const F p = box.lo + F{x * cellSize, y * cellSize, z * cellSize};
            const F a = p - box.lo, b = box.hi - p;
            const float inside = 2 * fmin(fmin(a.x, b.x) / size.x, fmin(fmin(a.y, b.y) / size.y, fmin(a.z, b.z) / size.z));
            if (inside <= 0) continue;
            F albedo, emission;
            const float d = drl::volumeAt(box.slot, p, inside, a.z / size.z, albedo, emission);
            float *c = &g.cell[7 * (size_t(z) * g.n[1] * g.n[0] + size_t(y) * g.n[0] + x)];
            c[0] = d; c[1] = albedo.x; c[2] = albedo.y; c[3] = albedo.z;
            c[4] = emission.x; c[5] = emission.y; c[6] = emission.z;
          }
    };
    vector<thread> pool;
    for (unsigned k = 0; k < threads; k++) pool.emplace_back(work);
    for (auto &t : pool) t.join();
    cerr << "Volume " << i << " baked on a " << g.n[0] << "x" << g.n[1] << "x" << g.n[2] << " grid\n";
  }
}
#endif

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
