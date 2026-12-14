// Runtime for dr_sbcl surface shaders inside the path tracer (CPU and CUDA).
// The generated shader code calls <name>_(context, ...) in place of SQM's stf table.
namespace drl {
typedef float Float;
typedef Float Vector[3];
typedef Vector Point;
typedef Vector Color;
typedef const char *String;

struct Context {
  Color Cs, Os; Point P, Pg, dPdu, dPdv, N, Ng; Float u, v, s, t; Point L; Color Cl; Point I;
  Color Ci, Oi; Point E; Float pi, ncomps; int enter; Float TEMP_FLOAT; Point TEMP_POINT0, TEMP_POINT1;
  Float *surfaceArgs[32]; Color constantAmbient; Float dispOut; Point Po; Float alpha;
  Float store[32][3];
  // Probe switches: lights and the two indirect terms are measured separately.
  const Scene *scene;
  int lit, traced;
  float ambientValue, traceValue;
  F mirror;
};

FN F V(const Float *a) { return {a[0], a[1], a[2]}; }
FN void put(Float *o, F a) { o[0] = a.x; o[1] = a.y; o[2] = a.z; }
FN void fill(Float *o, float a) { o[0] = o[1] = o[2] = a; }

FN float _SQ_xcomp(const Float *p) { return p[0]; }
FN float _SQ_ycomp(const Float *p) { return p[1]; }
FN float _SQ_zcomp(const Float *p) { return p[2]; }
FN float _SQ_comp(const Float *c, float i) { return c[int(i) < 0 ? 0 : int(i) > 2 ? 2 : int(i)]; }
FN float _SQ_sqrt(float x) { return sqrtf(x < 0 ? 0 : x); }
FN float _SQ_log(float x) { return x > 0 ? logf(x) : -1e10f; }
FN float _SQ_mod(float x, float y) { return y != 0 ? fmodf(x, y) : 0; }
FN float _SQ_abs(float x) { return fabsf(x); }
FN float _SQ_sign(float x) { return x > 0 ? 1.f : x < 0 ? -1.f : 0.f; }
FN float _SQ_clamp(float x, float lo, float hi) { return x < lo ? lo : x > hi ? hi : x; }
FN float _SQ_ceiling(float x) { return ceilf(x); }
FN float _SQ_step(float e, float x) { return x < e ? 0.f : 1.f; }
FN float _SQ_smoothstep(float a, float b, float x) {
  float t = sat((x - a) / (b - a));
  return t * t * (3 - 2 * t);
}
FN float _SQ_radians(float x) { return x * .0174532925f; }
FN float _SQ_degrees(float x) { return x * 57.2957795f; }
FN float _SQ_dot(const Float *a, const Float *b) { return dp(V(a), V(b)); }
FN float _SQ_length(const Float *a) { return sqrtf(dp(V(a), V(a))); }

#define DR_MATH1(name, f) FN float name##_(Context *, float x) { return f; }
DR_MATH1(sin, sinf(x)) DR_MATH1(cos, cosf(x)) DR_MATH1(tan, tanf(x))
DR_MATH1(asin, asinf(_SQ_clamp(x, -1, 1))) DR_MATH1(acos, acosf(_SQ_clamp(x, -1, 1)))
DR_MATH1(atan, atanf(x)) DR_MATH1(exp, expf(x)) DR_MATH1(log, _SQ_log(x)) DR_MATH1(sqrt, _SQ_sqrt(x))
DR_MATH1(abs, fabsf(x)) DR_MATH1(sign, _SQ_sign(x)) DR_MATH1(floor, floorf(x)) DR_MATH1(ceiling, ceilf(x))
DR_MATH1(round, floorf(x + .5f)) DR_MATH1(radians, _SQ_radians(x)) DR_MATH1(degrees, _SQ_degrees(x))
#undef DR_MATH1
FN float pow_(Context *, float x, float y) { return powf(x, y); }
FN float atan2_(Context *, float y, float x) { return atan2f(y, x); }
FN float mod_(Context *, float x, float y) { return _SQ_mod(x, y); }
FN float min_(Context *, float x, float y) { return x < y ? x : y; }
FN float max_(Context *, float x, float y) { return x > y ? x : y; }
FN float clamp_(Context *, float x, float a, float b) { return _SQ_clamp(x, a, b); }
FN float step_(Context *, float e, float x) { return _SQ_step(e, x); }
FN float smoothstep_(Context *, float a, float b, float x) { return _SQ_smoothstep(a, b, x); }

FN void makecolor_(Context *, Float *o, float x, float y, float z) { put(o, {x, y, z}); }
FN float xcomp_(Context *, const Float *p) { return p[0]; }
FN float ycomp_(Context *, const Float *p) { return p[1]; }
FN float zcomp_(Context *, const Float *p) { return p[2]; }
FN void setxcomp_(Context *, Float *p, float v) { p[0] = v; }
FN void setycomp_(Context *, Float *p, float v) { p[1] = v; }
FN void setzcomp_(Context *, Float *p, float v) { p[2] = v; }
FN float comp_(Context *, const Float *c, float i) { return _SQ_comp(c, i); }
FN void setcomp_(Context *, Float *c, float i, float v) { if (i >= 0 && i < 3) c[int(i)] = v; }
FN float dot_(Context *, const Float *a, const Float *b) { return dp(V(a), V(b)); }
FN void cross_(Context *, Float *o, const Float *a, const Float *b) { put(o, cp(V(a), V(b))); }
FN float length_(Context *, const Float *a) { return _SQ_length(a); }
FN float distance_(Context *, const Float *a, const Float *b) { F d = V(a) - V(b); return sqrtf(dp(d, d)); }
FN void normalize_(Context *, Float *o, const Float *a) { put(o, norm(V(a))); }
FN void faceforward_(Context *, Float *o, const Float *n, const Float *i) {
  put(o, dp(V(n), V(i)) > 0 ? V(n) * -1.f : V(n));
}
FN void reflect_(Context *, Float *o, const Float *i, const Float *n) {
  put(o, V(i) - V(n) * (2 * dp(V(i), V(n))));
}
FN void refract_(Context *, Float *o, const Float *i, const Float *n, float eta) {
  const float c = dp(V(i), V(n)), k = 1 - eta * eta * (1 - c * c);
  put(o, k < 0 ? F{0, 0, 0} : V(i) * eta - V(n) * (eta * c + sqrtf(k)));
}
FN void mix_(Context *, Float *o, const Float *a, const Float *b, float w) { put(o, V(a) + (V(b) - V(a)) * w); }
// Every coordinate space is world space here.
FN void transform_(Context *, Float *o, String, const Float *p) { put(o, V(p)); }
FN void camera_(Context *, Float *o, const Float *p) { put(o, V(p)); }
FN void world_(Context *, Float *o, const Float *p) { put(o, V(p)); }
FN void object_(Context *, Float *o, const Float *p) { put(o, V(p)); }
FN float depth_(Context *sgv, const Float *p) { F d = V(p) - V(sgv->E); return sqrtf(dp(d, d)); }

// Gradient noise in [0, 1], like RenderMan's noise(). Not SQM's exact field.
FN float lattice(int x, int y, int z, float a, float b, float c) {
  unsigned h = unsigned(x) * 0x8da6b343u ^ unsigned(y) * 0xd8163841u ^ unsigned(z) * 0xcb1ab31fu;
  h ^= h >> 13; h *= 0x7feb352du; h ^= h >> 16;
  const int g = h & 15;
  const float u = g < 8 ? a : b, v = g < 4 ? b : g == 12 || g == 14 ? a : c;
  return (g & 1 ? -u : u) + (g & 2 ? -v : v);
}
FN float fade(float t) { return t * t * t * (t * (t * 6 - 15) + 10); }
FN float lerp1(float a, float b, float t) { return a + (b - a) * t; }
FN float noiseAt(F p) {
  const float fx = floorf(p.x), fy = floorf(p.y), fz = floorf(p.z);
  const int x = int(fx), y = int(fy), z = int(fz);
  const float a = p.x - fx, b = p.y - fy, c = p.z - fz, u = fade(a), v = fade(b), w = fade(c);
  const float n = lerp1(
      lerp1(lerp1(lattice(x, y, z, a, b, c), lattice(x + 1, y, z, a - 1, b, c), u),
            lerp1(lattice(x, y + 1, z, a, b - 1, c), lattice(x + 1, y + 1, z, a - 1, b - 1, c), u), v),
      lerp1(lerp1(lattice(x, y, z + 1, a, b, c - 1), lattice(x + 1, y, z + 1, a - 1, b, c - 1), u),
            lerp1(lattice(x, y + 1, z + 1, a, b - 1, c - 1), lattice(x + 1, y + 1, z + 1, a - 1, b - 1, c - 1), u), v),
      w);
  return sat(.5f + .5f * n);
}
FN F noise3At(F p) { return {noiseAt(p), noiseAt(p + F{19.1f, 7.3f, 3.7f}), noiseAt(p + F{5.2f, 13.9f, 11.4f})}; }
FN float fnoisef_(Context *, float x) { return noiseAt({x, .37f, .71f}); }
FN float fnoisep_(Context *, const Float *p) { return noiseAt(V(p)); }
FN float vnoise_(Context *, const Float *p) { return noiseAt(V(p)); }
FN void pnoisef_(Context *, Float *o, float x) { put(o, noise3At({x, .37f, .71f})); }
FN void cnoisef_(Context *, Float *o, float x) { put(o, noise3At({x, .37f, .71f})); }
FN void pnoisep_(Context *, Float *o, const Float *p) { put(o, noise3At(V(p))); }
FN void cnoisep_(Context *, Float *o, const Float *p) { put(o, noise3At(V(p))); }
FN float fbm(F p, int octaves) {
  float sum = 0, amp = .5f;
  for (int i = 0; i < octaves && i < 12; i++, amp *= .5f, p = p * 2.f) sum += amp * noiseAt(p);
  return sum;
}
FN float vfbm_(Context *, const Float *p, float n) { return fbm(V(p), int(n) < 1 ? 1 : int(n)); }
FN float turbulence_(Context *, const Float *p, float n) {
  F q = V(p);
  float sum = 0, amp = 1;
  for (int i = 0; i < int(n) && i < 12; i++, amp *= .5f, q = q * 2.f) sum += amp * fabsf(2 * noiseAt(q) - 1);
  return sum;
}

// Lights: the scene's point and directional lights, with Alaya's falloff and 1/pi.
FN int lightTotal() {
#ifdef ALAYA_DEVICE
  return D_LIGHTS;
#else
  return int(emitters.size());
#endif
}
FN void lightAt(const Context *sgv, int i, F &l, F &cl) {
#ifdef ALAYA_DEVICE
  const DLight light = dLight(i);
#else
  const Emitter &light = emitters[i];
#endif
  const F p = V(sgv->P), n = V(sgv->Ng), o = p + n * .00045f;
  const F delta = light.point ? light.v - o : light.v * (-1.f);
  const float r2 = fmax(dp(delta, delta), 1e-8f);
  l = norm(delta);
  cl = {0, 0, 0};
  if (dp(n, l) <= 0) return;
  cl = shadowThrough(*sgv->scene, o, l, light.point ? sqrtf(r2) : 1e8f) * light.power *
       ((light.point ? 1.f / r2 : 1.f) * .31830989f);
}
FN void ambient_(Context *sgv, Float *o) { fill(o, sgv->ambientValue); }
FN void diffuse_(Context *sgv, Float *o, const Float *n) {
  F sum = {0, 0, 0};
  for (int i = 0; sgv->lit && i < lightTotal(); i++) {
    F l, cl;
    lightAt(sgv, i, l, cl);
    sum = sum + cl * fmax(0.f, dp(V(n), l));
  }
  put(o, sum);
}
FN void specular_(Context *sgv, Float *o, const Float *n, const Float *view, float roughness) {
  F sum = {0, 0, 0};
  const float power = 1 / fmax(roughness, 1e-4f);
  for (int i = 0; sgv->lit && i < lightTotal(); i++) {
    F l, cl;
    lightAt(sgv, i, l, cl);
    if (dp(V(n), l) > 0) sum = sum + cl * powf(fmax(0.f, dp(V(n), norm(l + V(view)))), power);
  }
  put(o, sum);
}
FN void phong_(Context *sgv, Float *o, const Float *n, const Float *view, float size) {
  specular_(sgv, o, n, view, 1 / fmax(size, 1e-4f));
}
FN float lightcount_(Context *sgv) { return sgv->lit ? float(lightTotal()) : 0.f; }
FN float lightsel_(Context *sgv, float j) {
  F l, cl;
  lightAt(sgv, int(j), l, cl);
  put(sgv->L, l);
  put(sgv->Cl, cl);
  return fmax(cl.x, fmax(cl.y, cl.z)) > 0 ? 1.f : 0.f;
}
FN void trace_(Context *sgv, Float *o, const Float *, const Float *direction, Float *) {
  sgv->mirror = norm(V(direction));
  sgv->traced = 1;
  fill(o, sgv->traceValue);
}
FN float shadow_(Context *, const Float *) { return 1; }
FN float occlusion_(Context *, const Float *, const Float *, float, float, float) { return 1; }
FN float curvature_(Context *, float) { return 0; }

#include "drshaders.inc"

struct Shade {
  F direct, diffuse, reflect, mirror;
};

FN F safe(const Float *c, float limit) {
  F a = V(c);
  a.x = a.x > 0 ? fmin(a.x, limit) : 0;
  a.y = a.y > 0 ? fmin(a.y, limit) : 0;
  a.z = a.z > 0 ? fmin(a.z, limit) : 0;
  return a;
}

// Surface shaders are linear in ambient() and trace(), so their weights are
// read by switching one term on at a time.
FN Shade shade(const Scene &g, F eye, int slot, F p, F n, F d, F color, float u, float v) {
  Context c = {};
  c.scene = &g;
  for (int i = 0; i < 32; i++) c.surfaceArgs[i] = c.store[i];
  Shade out = {};
  F emitted = {0, 0, 0};
  bool mirrors = false;
  for (int pass = 0; pass < 4; pass++) {   // emitted, lit, ambient, mirror
    if (pass == 3 && !mirrors) break;
    put(c.P, p); put(c.Pg, p); put(c.Po, p); put(c.N, n); put(c.Ng, n); put(c.I, d); put(c.E, eye);
    put(c.Cs, color); fill(c.Os, 1); fill(c.Ci, 0); fill(c.Oi, 1);
    c.u = c.s = u; c.v = c.t = v;
    c.pi = 3.14159265f; c.ncomps = 3; c.enter = 1; c.alpha = 1;
    c.lit = pass == 1; c.ambientValue = pass == 2; c.traceValue = pass == 3; c.traced = 0;
    run(slot, &c);
    mirrors = mirrors || c.traced;
    if (c.traced) out.mirror = c.mirror;
    if (pass == 0) emitted = safe(c.Ci, 1e4f);
    else if (pass == 1) out.direct = safe(c.Ci, 1e4f);
    else {
      F weight = safe(c.Ci, 1e4f) - emitted;
      Float w[3] = {weight.x, weight.y, weight.z};
      (pass == 2 ? out.diffuse : out.reflect) = safe(w, 1);
    }
  }
  return out;
}
}
