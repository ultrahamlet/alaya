// Fibres (hair, fur): line segments with a radius, tested directly against the ray, and the hair
// BSDF of Chiang, Bitterli, Tappan and Burley 2016 in the form used by pbrt. Compiled only with
// -DALAYA_HAIR, which accelerator.py passes when a scene has (curves ...). CPU, CUDA and
// Metal, where metal.mm pastes this file into path.h.
//
// path.h includes this file after intersectSolids(), which it wraps into intersectScene().

#ifdef __METAL_VERSION__
constant   // Metal wants an address space on globals
#endif
constexpr int hairIndex = 2147483646;   // Hit::index of a fibre; Hit::segment is the segment

FN float hairBox(DEV const Bounds &b, F o, F inv, float end) {
  const F a = (b.lo - o) * inv, c = (b.hi - o) * inv;
  const float n = fmax(0.f, fmax(fmin(a.x, c.x), fmax(fmin(a.y, c.y), fmin(a.z, c.z))));
  const float f = fmin(end, fmin(fmax(a.x, c.x), fmin(fmax(a.y, c.y), fmax(a.z, c.z))));
  return n <= f * 1.000001f ? n : 1e30f;
}

// The builder keeps the tree at most 60 levels deep. The loops have one exit each: nvcc 12.9 -O3
// makes wrong code when rays of a warp return from inside the nested loops.
FN Hit intersectHair(Scene g, F o, F d, Hit hit, bool shadow) {
  const F inv = {recip(d.x), recip(d.y), recip(d.z)};
  int stack[64], size = 0, node = hairBox(g.hairNodes[0], o, inv, hit.dist) < 1e29f ? 0 : -1;
  while (node >= 0) {
    const Bounds b = g.hairNodes[node];
    node = -1;
    if (b.l < 0) {
      for (int i = b.first; i < b.last; i++) {
        const HairSegment q = g.hair[i];
        // Closest approach of the ray and the axis. The fibre is a ribbon turned to the ray, so
        // there is no surface to hit twice; the BSDF knows the round cross-section.
        const F e = q.b - q.a, w = o - q.a;
        const float de = dp(d, e), ee = dp(e, e), dw = dp(d, w), ew = dp(e, w), den = ee - de * de;
        const float s = den > 1e-12f * ee ? sat((ew - de * dw) / den) : 0.f;
        const float t = de * s - dw;
        const F off = w + d * t - e * s;
        const float r = q.ra + (q.rb - q.ra) * s, d2 = dp(off, off);
        if (t > 0 && t < hit.dist && d2 < r * r) {
          // A path that leaves a fibre starts inside it: ignore the segments around the origin.
          const float s0 = ee > 0 ? sat(ew / ee) : 0.f, r0 = q.ra + (q.rb - q.ra) * s0;
          const F from = w - e * s0;
          if (dp(from, from) >= 1.21f * r0 * r0) {
            hit.index = hairIndex;
            hit.segment = i;
            hit.dist = t;
            hit.u = (dp(off, cp(e, d)) > 0 ? -1.f : 1.f) * fmin(.9999f, sqrt(d2) / r);
            hit.v = s;
          }
        }
      }
      if (shadow && hit.index == hairIndex) size = 0;
    } else {
      const float x = hairBox(g.hairNodes[b.l], o, inv, hit.dist), y = hairBox(g.hairNodes[b.r], o, inv, hit.dist);
      const int near = x <= y ? b.l : b.r, far = x <= y ? b.r : b.l;
      if (fmax(x, y) < 1e29f) stack[size++] = far;
      if (fmin(x, y) < 1e29f) node = near;
    }
    while (node < 0 && size > 0) {
      const int next = stack[--size];
      if (hairBox(g.hairNodes[next], o, inv, hit.dist) < 1e29f) node = next;
    }
  }
  return hit;
}

FN Hit intersectScene(Scene g, F o, F d, float maxT, bool shadow) {
  Hit hit = intersectSolids(g, o, d, maxT, shadow);
  if (shadow && hit.index >= 0) return hit;
  return intersectHair(g, o, d, hit, shadow);
}

// ---- BSDF. x is the fibre axis, z the viewing direction without its part along the axis.
FN float hairRoot(float x) { return sqrt(fmax(0.f, x)); }
FN float hairAsin(float x) { return asin(fmax(-1.f, fmin(1.f, x))); }
FN float hairI0(float x) {
  float sum = 1, term = 1;
  for (int i = 1; i < 10; i++) { term *= x * x / (4.f * i * i); sum += term; }
  return sum;
}
FN float hairLogI0(float x) {
  return x > 12 ? x + .5f * (-1.8378771f + log(1 / x) + 1 / (8 * x)) : log(hairI0(x));
}
// Longitudinal scattering
FN float hairM(float ci, float co, float si, float so, float v) {
  const float a = ci * co / v, b = si * so / v;
  return v <= .1f ? exp(hairLogI0(a) - b - 1 / v + .6931472f + log(1 / (2 * v)))
                  : exp(-b) * hairI0(a) / (sinh(1 / v) * 2 * v);
}
// Azimuthal scattering: a logistic distribution cut to [-pi, pi]
FN float hairLogisticCDF(float x, float s) { return 1 / (1 + exp(-x / s)); }
FN float hairN(float phi, int p, float s, float go, float gt) {
  float x = phi - (2 * p * gt - 2 * go + p * 3.14159265f);
  x -= 6.2831853f * floor(x / 6.2831853f + .5f);
  const float e = exp(-fabs(x) / s);
  return e / (s * (1 + e) * (1 + e)) /
         (hairLogisticCDF(3.14159265f, s) - hairLogisticCDF(-3.14159265f, s));
}
struct HairLobes {
  F x, y, z;
  float so, co, go, gt, s, v[4], sinTilt[3], cosTilt[3];
  F ap[4];          // attenuation of R, TT, TRT and everything after
  float choose[4];  // probability of sampling each of them
};
// Absorption that gives a thick mass of hair roughly this colour.
FN F hairAbsorption(F color, float rough) {
  const float b = rough, b2 = b * b;
  const float k = 5.969f - .215f * b + 2.532f * b2 - 10.73f * b2 * b + 5.574f * b2 * b2 + .245f * b2 * b2 * b;
  const F c = {log(fmax(.002f, fmin(.99f, color.x))) / k, log(fmax(.002f, fmin(.99f, color.y))) / k,
               log(fmax(.002f, fmin(.99f, color.z))) / k};
  return c * c;
}
// h is the offset of the hit across the fibre, -1 to 1.
FN HairLobes hairLobes(F axis, F v, float h, F absorption, float rough) {
  HairLobes q;
  const float b = fmax(.05f, fmin(1.f, rough)), b2 = b * b, ior = 1.55f;
  q.x = axis;
  q.so = dp(v, axis);
  q.co = hairRoot(1 - q.so * q.so);
  F z = v - axis * q.so;
  if (dp(z, z) < 1e-10f) z = sampleAxis(axis, 0, 0);   // looking along the fibre
  q.z = norm(z);
  q.y = cp(q.z, q.x);
  q.go = hairAsin(h);
  const float bent = sqrt(ior * ior - q.so * q.so) / fmax(q.co, 1e-4f), sgt = h / bent, cgt = hairRoot(1 - sgt * sgt);
  q.gt = hairAsin(sgt);
  const float st = q.so / ior, ct = hairRoot(1 - st * st), len = -2 * cgt / ct;
  const F T = {exp(absorption.x * len), exp(absorption.y * len), exp(absorption.z * len)};
  float w = .726f * b + .812f * b2 + 3.7f * pow(b, 20.f);
  w *= w;
  q.v[0] = w;
  q.v[1] = .25f * w;
  q.v[2] = q.v[3] = 4 * w;
  q.s = .6266571f * (.265f * b + 1.194f * b2 + 5.372f * pow(b, 22.f));
  q.sinTilt[0] = .0348995f;   // the cuticle scales lean by 2 degrees
  q.cosTilt[0] = .9993908f;
  for (int i = 1; i < 3; i++) {
    q.sinTilt[i] = 2 * q.cosTilt[i - 1] * q.sinTilt[i - 1];
    q.cosTilt[i] = q.cosTilt[i - 1] * q.cosTilt[i - 1] - q.sinTilt[i - 1] * q.sinTilt[i - 1];
  }
  const float c = q.co * hairRoot(1 - h * h), g = sqrt(ior * ior - 1 + c * c);
  const float r1 = (g - c) / (g + c), r2 = (c * (g + c) - 1) / (c * (g - c) + 1), f = .5f * r1 * r1 * (1 + r2 * r2);
  q.ap[0] = F{f, f, f};
  q.ap[1] = T * ((1 - f) * (1 - f));
  q.ap[2] = q.ap[1] * T * f;
  q.ap[3] = {q.ap[2].x * f * T.x / (1 - T.x * f), q.ap[2].y * f * T.y / (1 - T.y * f), q.ap[2].z * f * T.z / (1 - T.z * f)};
  float sum = 0;
  for (int i = 0; i < 4; i++) sum += q.choose[i] = .25f * q.ap[i].x + .65f * q.ap[i].y + .1f * q.ap[i].z;
  for (int i = 0; i < 4; i++) q.choose[i] /= sum;
  return q;
}
FN void hairTilt(LOCAL const HairLobes &q, int p, LOCAL float &s, LOCAL float &c) {
  s = q.so;
  c = q.co;
  if (p < 3) {
    const int i = p == 0 ? 1 : p == 1 ? 0 : 2;
    const float a = p == 0 ? -q.sinTilt[i] : q.sinTilt[i], b = q.cosTilt[i];
    s = q.so * b + q.co * a;
    c = fabs(q.co * b - q.so * a);
  }
}
// The weight includes the cosine.
FN Eval evaluateHair(LOCAL const HairLobes &q, F l) {
  const float si = dp(l, q.x), ci = hairRoot(1 - si * si), phi = atan2(dp(l, q.y), dp(l, q.z));
  Eval r = {{0, 0, 0}, 0};
  for (int p = 0; p < 4; p++) {
    float s, c;
    hairTilt(q, p, s, c);
    const float m = hairM(ci, c, si, s, q.v[p]) * (p < 3 ? hairN(phi, p, q.s, q.go, q.gt) : .15915494f);
    r.weight = r.weight + q.ap[p] * m;
    r.pdf += q.choose[p] * m;
  }
  return r;
}
FN F sampleHair(LOCAL const HairLobes &q, LOCAL unsigned &seed) {
  float r = rand01(seed);
  int p = 0;
  while (p < 3 && r >= q.choose[p]) r -= q.choose[p++];
  float sp, cosp;
  hairTilt(q, p, sp, cosp);
  const float u = fmax(rand01(seed), 1e-5f), ct = 1 + q.v[p] * log(u + (1 - u) * exp(-2 / q.v[p]));
  const float si = -ct * sp + hairRoot(1 - ct * ct) * cos(6.2831853f * rand01(seed)) * cosp, ci = hairRoot(1 - si * si);
  float phi = 6.2831853f * rand01(seed);
  if (p < 3) {
    const float a = hairLogisticCDF(-3.14159265f, q.s), b = hairLogisticCDF(3.14159265f, q.s);
    const float x = -q.s * log(1 / fmax(a + phi * .15915494f * (b - a), 1e-7f) - 1);
    phi = 2 * p * q.gt - 2 * q.go + p * 3.14159265f + fmax(-3.14159265f, fmin(3.14159265f, x));
  }
  return norm(q.x * si + q.y * (ci * sin(phi)) + q.z * (ci * cos(phi)));
}
#if defined(ALAYA_GRAPH) || defined(D_GRAPH)   // metal.mm includes path.h without a scene
FN HairLobes hairAt(Scene g, LOCAL const Hit &hit, F v) {
  const HairSegment q = g.hair[hit.segment];
#ifdef ALAYA_DEVICE
  const DMaterial mat = dMaterial(q.material);
#else
  const GraphMat mat = palette[q.material];
#endif
  return hairLobes(norm(q.b - q.a), v, hit.u, hairAbsorption(mat.color, mat.rough) * q.tone, mat.rough);
}
#endif
