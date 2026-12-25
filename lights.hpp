// Light sampling, shared by surfaces, fibres, volumes and DR shaders. path.h includes this file
// for scenes with (light ...) entries. Without ALAYA_AREA_LIGHTS all lights are points or directions.
struct LightRay {
  F l, power;            // direction to the light, and its intensity
  float fall, end, pdf;  // power * fall arrives; end is the distance; pdf per solid angle, 0 for a point
};
FN int lightCount() {
#ifdef D_GRAPH
  return D_LIGHTS;
#else
  return int(emitters.size());
#endif
}

#ifdef ALAYA_AREA_LIGHTS
// Solid angle of a sphere of radius r at the squared distance d2 > r^2, and 1 - cos of its half angle.
FN float sphereAngle(float r, float d2, LOCAL float &open) {
  const float s2 = r * r / d2;
  open = s2 / (1 + sqrt(fmax(0.f, 1 - s2)));
  return 6.2831853f * open;
}

// A point on an area light. The intensity is that of a point light seen from the front and far away,
// so a flat light has the radiance intensity / area and a sphere intensity / (pi r^2).
FN LightRay areaRay(AreaLight a, F c, F power, F o, float x, float y) {
  LightRay q = {{0, 0, 1}, power, 0, 0, 0};
  const F to = c - o;
  if (a.shape == 3) {
    const float r = a.u.x, d2 = dp(to, to);
    if (d2 <= r * r) return q;
    float open;
    const float angle = sphereAngle(r, d2, open);
    q.l = sampleAxis(norm(to), 1 - x * open, 6.2831853f * y);
    const float b = dp(to, q.l);
    q.end = .9999f * (b - sqrt(fmax(0.f, r * r - fmax(0.f, d2 - b * b))));
    q.fall = angle / a.area;
    q.pdf = 1 / angle;
    return q;
  }
  const float turn = 6.2831853f * y, reach = sqrt(x);
  const F p = a.shape == 1 ? to + a.u * (2 * x - 1) + a.v * (2 * y - 1) : to + a.u * (reach * cos(turn)) + a.v * (reach * sin(turn));
  const float r2 = fmax(dp(p, p), 1e-8f);
  q.l = norm(p);
  const float cosine = -dp(a.n, q.l);
  if (cosine <= 1e-6f) return q;   // behind the light
  q.fall = cosine / r2;
  q.end = .9999f * sqrt(r2);
  q.pdf = r2 / (cosine * a.area);
  return q;
}

struct LightHit { int index; float dist, pdf; F radiance; };
// The first area light on a ray. Flat lights shine and are seen from the front only.
FN LightHit hitLight(F o, F d, float end, bool camera) {
  LightHit hit = {-1, end, 0, {0, 0, 0}};
  for (int i = 0; i < lightCount(); i++) {
    const AreaLight a = areaLight(i);
    if (!a.shape || (camera && !a.visible)) continue;
#ifdef D_GRAPH
    const DLight light = dLight(i);
#else
    const Emitter light = emitters[i];
#endif
    const F to = light.v - o;
    float t = -1, pdf = 0;
    if (a.shape == 3) {
      const float r = a.u.x, d2 = dp(to, to), b = dp(to, d);
      const F off = to - d * b;
      const float h2 = r * r - dp(off, off);
      if (d2 > r * r && b > 0 && h2 > 0) {
        float open;
        t = b - sqrt(h2);
        pdf = 1 / sphereAngle(r, d2, open);
      }
    } else {
      const float cosine = -dp(a.n, d);
      if (cosine > 1e-6f) {
        const float s = -dp(a.n, to) / cosine;
        const F p = d * s - to;
        const float x = dp(p, a.u) / dp(a.u, a.u), y = dp(p, a.v) / dp(a.v, a.v);
        if (a.shape == 1 ? fabs(x) <= 1 && fabs(y) <= 1 : x * x + y * y <= 1) {
          t = s;
          pdf = s * s / (cosine * a.area);
        }
      }
    }
    if (t > .00008f && t < hit.dist) {
      hit.index = i;
      hit.dist = t;
      hit.pdf = pdf;
      hit.radiance = light.power * (1 / a.area);
    }
  }
  return hit;
}
#endif

FN LightRay lightRayAt(int i, F o, float x, float y) {
#ifdef D_GRAPH
  const DLight light = dLight(i);
#else
  const Emitter &light = emitters[i];
#endif
#ifdef ALAYA_AREA_LIGHTS
  const AreaLight area = areaLight(i);
  if (area.shape) return areaRay(area, light.v, light.power, o, x, y);
#endif
  const F delta = light.point ? light.v - o : light.v * (-1.f);
  const float r2 = fmax(dp(delta, delta), 1e-8f);
  return {norm(delta), light.power, light.point ? 1.f / r2 : 1.f, light.point ? sqrt(r2) : 1e8f, 0};
}
FN LightRay lightRay(int i, F o, LOCAL unsigned &s) {
  float x = 0, y = 0;
#ifdef ALAYA_AREA_LIGHTS
  if (areaLight(i).shape) {
    x = rand01(s);
    y = rand01(s);
  }
#endif
  return lightRayAt(i, o, x, y);
}
// Power heuristic: the share of a light sample when a bounce could have found the light as well.
FN float lightShare(float pdf, float other) {
  if (!(pdf > 0)) return 1;
  const float k = other / pdf;
  return 1 / (1 + k * k);
}
FN float bounceShare(float pdf, float light) { return pdf > 0 ? lightShare(pdf, light) : 1.f; }
