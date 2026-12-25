// Runtime for dr_sbcl surface shaders inside the path tracer.
// CUDA and Metal: the shaders are translated to C and compiled in (drshaders.inc); they
// call <name>_(context, ...) in place of SQM's stf table.
// CPU (ALAYA_LISP_CORE): shader.core is loaded at run time, as in SQM (dr_host.hpp).
#ifdef ALAYA_LISP_CORE
#include <dlfcn.h>
#include "dr_shader.h"
#include "noise.h"
extern "C" {
DRSTF stf{};
}
#endif
namespace drl {
typedef float Float;
typedef Float Vector[3];
typedef Vector Point;
typedef Vector Color;
#ifndef __METAL_VERSION__
typedef const char *String;
#endif

struct Context {
  Color Cs, Os; Point P, Pg, dPdu, dPdv, N, Ng; Float u, v, s, t; Point L; Color Cl; Point I;
  Color Ci, Oi; Point E; Float pi, ncomps; int enter; Float TEMP_FLOAT; Point TEMP_POINT0, TEMP_POINT1;
#ifndef __METAL_VERSION__
  LOCAL Float *surfaceArgs[32];
#endif
  Color constantAmbient; Float dispOut; Point Po; Float alpha;
  Float store[32][3];
  // Probe switches: lights and the two indirect terms are measured separately.
  LOCAL const Scene *scene;
  int lit, traced;
  float ambientValue, traceValue;
  F mirror;
#ifdef ALAYA_RT_DEVICE
  F lightL[D_LIGHTS + 1], lightC[D_LIGHTS + 1];   // filled by shade(), one shadow ray per light
#endif
};

FN F V(LOCAL const Float *a) { return {a[0], a[1], a[2]}; }
FN void put(LOCAL Float *o, F a) { o[0] = a.x; o[1] = a.y; o[2] = a.z; }
FN void fill(LOCAL Float *o, float a) { o[0] = o[1] = o[2] = a; }

FN float _SQ_xcomp(LOCAL const Float *p) { return p[0]; }
FN float _SQ_ycomp(LOCAL const Float *p) { return p[1]; }
FN float _SQ_zcomp(LOCAL const Float *p) { return p[2]; }
FN float _SQ_comp(LOCAL const Float *c, float i) { return c[int(i) < 0 ? 0 : int(i) > 2 ? 2 : int(i)]; }
FN float _SQ_sqrt(float x) { return sqrt(x < 0 ? 0 : x); }
FN float _SQ_log(float x) { return x > 0 ? log(x) : -1e10f; }
FN float _SQ_mod(float x, float y) { return y != 0 ? fmod(x, y) : 0; }
FN float _SQ_abs(float x) { return fabs(x); }
FN float _SQ_sign(float x) { return x > 0 ? 1.f : x < 0 ? -1.f : 0.f; }
FN float _SQ_clamp(float x, float lo, float hi) { return x < lo ? lo : x > hi ? hi : x; }
FN float _SQ_ceiling(float x) { return ceil(x); }
FN float _SQ_step(float e, float x) { return x < e ? 0.f : 1.f; }
FN float _SQ_smoothstep(float a, float b, float x) {
  float t = sat((x - a) / (b - a));
  return t * t * (3 - 2 * t);
}
FN float _SQ_radians(float x) { return x * .0174532925f; }
FN float _SQ_degrees(float x) { return x * 57.2957795f; }
FN float _SQ_dot(LOCAL const Float *a, LOCAL const Float *b) { return dp(V(a), V(b)); }
FN float _SQ_length(LOCAL const Float *a) { return sqrt(dp(V(a), V(a))); }

#define DR_MATH1(name, f) FN float name##_(LOCAL Context *, float x) { return f; }
DR_MATH1(sin, sin(x)) DR_MATH1(cos, cos(x)) DR_MATH1(tan, tan(x))
DR_MATH1(asin, asin(_SQ_clamp(x, -1, 1))) DR_MATH1(acos, acos(_SQ_clamp(x, -1, 1)))
DR_MATH1(atan, atan(x)) DR_MATH1(exp, exp(x)) DR_MATH1(log, _SQ_log(x)) DR_MATH1(sqrt, _SQ_sqrt(x))
DR_MATH1(abs, fabs(x)) DR_MATH1(sign, _SQ_sign(x)) DR_MATH1(floor, floor(x)) DR_MATH1(ceiling, ceil(x))
DR_MATH1(round, floor(x + .5f)) DR_MATH1(radians, _SQ_radians(x)) DR_MATH1(degrees, _SQ_degrees(x))
#undef DR_MATH1
FN float pow_(LOCAL Context *, float x, float y) { return pow(x, y); }
FN float atan2_(LOCAL Context *, float y, float x) { return atan2(y, x); }
FN float mod_(LOCAL Context *, float x, float y) { return _SQ_mod(x, y); }
FN float min_(LOCAL Context *, float x, float y) { return x < y ? x : y; }
FN float max_(LOCAL Context *, float x, float y) { return x > y ? x : y; }
FN float clamp_(LOCAL Context *, float x, float a, float b) { return _SQ_clamp(x, a, b); }
FN float step_(LOCAL Context *, float e, float x) { return _SQ_step(e, x); }
FN float smoothstep_(LOCAL Context *, float a, float b, float x) { return _SQ_smoothstep(a, b, x); }

FN void makecolor_(LOCAL Context *, LOCAL Float *o, float x, float y, float z) { put(o, {x, y, z}); }
FN float xcomp_(LOCAL Context *, LOCAL const Float *p) { return p[0]; }
FN float ycomp_(LOCAL Context *, LOCAL const Float *p) { return p[1]; }
FN float zcomp_(LOCAL Context *, LOCAL const Float *p) { return p[2]; }
FN void setxcomp_(LOCAL Context *, LOCAL Float *p, float v) { p[0] = v; }
FN void setycomp_(LOCAL Context *, LOCAL Float *p, float v) { p[1] = v; }
FN void setzcomp_(LOCAL Context *, LOCAL Float *p, float v) { p[2] = v; }
FN float comp_(LOCAL Context *, LOCAL const Float *c, float i) { return _SQ_comp(c, i); }
FN void setcomp_(LOCAL Context *, LOCAL Float *c, float i, float v) { if (i >= 0 && i < 3) c[int(i)] = v; }
FN float dot_(LOCAL Context *, LOCAL const Float *a, LOCAL const Float *b) { return dp(V(a), V(b)); }
FN void cross_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *a, LOCAL const Float *b) { put(o, cp(V(a), V(b))); }
FN float length_(LOCAL Context *, LOCAL const Float *a) { return _SQ_length(a); }
FN float distance_(LOCAL Context *, LOCAL const Float *a, LOCAL const Float *b) { F d = V(a) - V(b); return sqrt(dp(d, d)); }
FN void normalize_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *a) { put(o, norm(V(a))); }
FN void faceforward_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *n, LOCAL const Float *i) {
  put(o, dp(V(n), V(i)) > 0 ? V(n) * -1.f : V(n));
}
FN void reflect_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *i, LOCAL const Float *n) {
  put(o, V(i) - V(n) * (2 * dp(V(i), V(n))));
}
FN void refract_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *i, LOCAL const Float *n, float eta) {
  const float c = dp(V(i), V(n)), k = 1 - eta * eta * (1 - c * c);
  put(o, k < 0 ? F{0, 0, 0} : V(i) * eta - V(n) * (eta * c + sqrt(k)));
}
FN void mix_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *a, LOCAL const Float *b, float w) { put(o, V(a) + (V(b) - V(a)) * w); }
// Every coordinate space is world space here.
#ifndef __METAL_VERSION__
FN void transform_(LOCAL Context *, LOCAL Float *o, String, LOCAL const Float *p) { put(o, V(p)); }
#endif
FN void camera_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *p) { put(o, V(p)); }
FN void world_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *p) { put(o, V(p)); }
FN void object_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *p) { put(o, V(p)); }
FN float depth_(LOCAL Context *sgv, LOCAL const Float *p) { F d = V(p) - V(sgv->E); return sqrt(dp(d, d)); }

// Ken Perlin's reference noise with the permutation SQM uses, so patterns
// match SQM. vnoise and vfbm are approximations on CUDA.
#ifdef __METAL_VERSION__
constant unsigned char perlinTable[256] =
#else
FN int perm(int i) {
  static const unsigned char perlinTable[256] =
#endif
 {151,160,137,91,90,15,131,13,201,95,96,53,194,233,7,225,140,36,103,30,69,142,8,99,37,240,21,10,23,190,6,148,247,120,234,75,0,26,197,62,94,252,219,203,117,35,11,32,57,177,33,88,237,149,56,87,174,20,125,136,171,168,68,175,74,165,71,134,139,48,27,166,77,146,158,231,83,111,229,122,60,211,133,230,220,105,92,41,55,46,245,40,244,102,143,54,65,25,63,161,1,216,80,73,209,76,132,187,208,89,18,169,200,196,135,130,116,188,159,86,164,100,109,198,173,186,3,64,52,217,226,250,124,123,5,202,38,147,118,126,255,82,85,212,207,206,59,227,47,16,58,17,182,189,28,42,223,183,170,213,119,248,152,2,44,154,163,70,221,153,101,155,167,43,172,9,129,22,39,253,19,98,108,110,79,113,224,232,178,185,112,104,218,246,97,228,251,34,242,193,238,210,144,12,191,179,162,241,81,51,145,235,249,14,239,107,49,192,214,31,181,199,106,157,184,84,204,176,115,121,50,45,127,4,150,254,138,236,205,93,222,114,67,29,24,72,243,141,128,195,78,66,215,61,156,180};
#ifdef __METAL_VERSION__
FN int perm(int i) {
#endif
  return perlinTable[i & 255];
}
FN float fade(float t) { return t * t * t * (t * (t * 6 - 15) + 10); }
FN float lerp1(float t, float a, float b) { return a + t * (b - a); }
#ifdef ALAYA_FAST_ISECT
// The same sums as the branchy version below, from a table of the +-1/0 weights.
struct GradTable {
  float w[16][3];
  GradTable() {
    for (int hh = 0; hh < 16; hh++) {
      for (int k = 0; k < 3; k++) w[hh][k] = 0;
      const int u = hh < 8 ? 0 : 1, v = hh < 4 ? 1 : (hh == 12 || hh == 14 ? 0 : 2);
      w[hh][u] += (hh & 1) ? -1.f : 1.f;
      w[hh][v] += (hh & 2) ? -1.f : 1.f;
    }
  }
};
FN float grad(int h, float x, float y, float z) {
  static const GradTable t;
  const float *w = t.w[h & 15];
  return w[0] * x + w[1] * y + w[2] * z;
}
FN float floorFast(float x) { const float f = float(int(x)); return f > x ? f - 1 : f; }
#else
FN float floorFast(float x) { return floor(x); }
FN float grad(int h, float x, float y, float z) {
  const int hh = h & 15;
  const float u = hh < 8 ? x : y, v = hh < 4 ? y : (hh == 12 || hh == 14 ? x : z);
  return ((hh & 1) ? -u : u) + ((hh & 2) ? -v : v);
}
#endif
FN_ONCE float perlin(float x, float y, float z) {
  const float fx = floorFast(x), fy = floorFast(y), fz = floorFast(z);
  const int X = int(fx) & 255, Y = int(fy) & 255, Z = int(fz) & 255;
  x -= fx; y -= fy; z -= fz;
  const float u = fade(x), v = fade(y), w = fade(z);
  const int A = perm(X) + Y, AA = perm(A) + Z, AB = perm(A + 1) + Z;
  const int B = perm(X + 1) + Y, BA = perm(B) + Z, BB = perm(B + 1) + Z;
  return lerp1(w,
      lerp1(v, lerp1(u, grad(perm(AA), x, y, z), grad(perm(BA), x - 1, y, z)),
               lerp1(u, grad(perm(AB), x, y - 1, z), grad(perm(BB), x - 1, y - 1, z))),
      lerp1(v, lerp1(u, grad(perm(AA + 1), x, y, z - 1), grad(perm(BA + 1), x - 1, y, z - 1)),
               lerp1(u, grad(perm(AB + 1), x, y - 1, z - 1), grad(perm(BB + 1), x - 1, y - 1, z - 1))));
}
FN float noiseAt(F p) { return .5f * (1 + perlin(p.x, p.y, p.z)); }
FN float fnoisef_(LOCAL Context *, float x) { return .5f * (1 + perlin(x, .5f, .5f)); }
FN float fnoisep_(LOCAL Context *, LOCAL const Float *p) { return noiseAt(V(p)); }
FN void pnoisef_(LOCAL Context *, LOCAL Float *o, float x) {
  put(o, {.5f * (1 + perlin(x, .5f, .5f)), .5f * (1 + perlin(x + 31.7f, .5f, .5f)),
          .5f * (1 + perlin(x + 67.3f, .5f, .5f))});
}
FN void cnoisef_(LOCAL Context *sgv, LOCAL Float *o, float x) { pnoisef_(sgv, o, x); }
FN void pnoisep_(LOCAL Context *, LOCAL Float *o, LOCAL const Float *p) {
  put(o, {noiseAt(V(p)), noiseAt(V(p) + F{17.3f, 0, 0}), noiseAt(V(p) + F{0, 31.7f, 0})});
}
FN void cnoisep_(LOCAL Context *sgv, LOCAL Float *o, LOCAL const Float *p) { pnoisep_(sgv, o, p); }
FN int octaveCount(float n) {
  const int k = n >= 1 ? int(n) : 5;
  return k < 1 ? 1 : k > 12 ? 12 : k;
}
FN float turbulence_(LOCAL Context *, LOCAL const Float *p, float n) {
  float sum = 0, f = 1, amp = 1;
  for (int i = 0, k = octaveCount(n); i < k; i++, f *= 2, amp *= .5f)
    sum += amp * fabs(perlin(p[0] * f, p[1] * f, p[2] * f));
  return sum;
}
FN float vnoise_(LOCAL Context *, LOCAL const Float *p) { return noiseAt(V(p)); }
FN float vfbm_(LOCAL Context *, LOCAL const Float *p, float n) {
  F q = V(p);
  float sum = 0, amp = .5f;
  for (int i = 0, k = octaveCount(n); i < k; i++, amp *= .5f, q = q * 2.02f) sum += amp * noiseAt(q);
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
FN_ONCE void findLight(LOCAL const Context *sgv, int i, LOCAL F &l, LOCAL F &cl) {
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
  cl = shadowThrough(*sgv->scene, o, l, light.point ? sqrt(r2) : 1e8f) * light.power *
       ((light.point ? 1.f / r2 : 1.f) * .31830989f);
}
#ifdef ALAYA_RT_DEVICE
FN void lightAt(LOCAL const Context *sgv, int i, LOCAL F &l, LOCAL F &cl) {
  l = sgv->lightL[i];
  cl = sgv->lightC[i];
}
#else
FN void lightAt(LOCAL const Context *sgv, int i, LOCAL F &l, LOCAL F &cl) { findLight(sgv, i, l, cl); }
#endif
FN void ambient_(LOCAL Context *sgv, LOCAL Float *o) { fill(o, sgv->ambientValue); }
FN void diffuse_(LOCAL Context *sgv, LOCAL Float *o, LOCAL const Float *n) {
  F sum = {0, 0, 0};
  for (int i = 0; sgv->lit && i < lightTotal(); i++) {
    F l, cl;
    lightAt(sgv, i, l, cl);
    sum = sum + cl * fmax(0.f, dp(V(n), l));
  }
  put(o, sum);
}
FN void specular_(LOCAL Context *sgv, LOCAL Float *o, LOCAL const Float *n, LOCAL const Float *view, float roughness) {
  F sum = {0, 0, 0};
  const float power = 1 / fmax(roughness, 1e-4f);
  for (int i = 0; sgv->lit && i < lightTotal(); i++) {
    F l, cl;
    lightAt(sgv, i, l, cl);
    if (dp(V(n), l) > 0) sum = sum + cl * pow(fmax(0.f, dp(V(n), norm(l + V(view)))), power);
  }
  put(o, sum);
}
FN void phong_(LOCAL Context *sgv, LOCAL Float *o, LOCAL const Float *n, LOCAL const Float *view, float size) {
  specular_(sgv, o, n, view, 1 / fmax(size, 1e-4f));
}
FN float lightcount_(LOCAL Context *sgv) { return sgv->lit ? float(lightTotal()) : 0.f; }
FN float lightsel_(LOCAL Context *sgv, float j) {
  F l, cl;
  lightAt(sgv, int(j), l, cl);
  put(sgv->L, l);
  put(sgv->Cl, cl);
  return fmax(cl.x, fmax(cl.y, cl.z)) > 0 ? 1.f : 0.f;
}
FN void trace_(LOCAL Context *sgv, LOCAL Float *o, LOCAL const Float *, LOCAL const Float *direction, LOCAL Float *) {
  sgv->mirror = norm(V(direction));
  sgv->traced = 1;
  fill(o, sgv->traceValue);
}
FN float shadow_(LOCAL Context *, LOCAL const Float *) { return 1; }
FN float occlusion_(LOCAL Context *, LOCAL const Float *, LOCAL const Float *, float, float, float) { return 1; }
FN float curvature_(LOCAL Context *, float) { return 0; }

#ifdef ALAYA_LISP_CORE
#include "dr_host.hpp"
#else
#include "drshaders.inc"
#endif

struct Shade {
  F direct, diffuse, reflect, mirror;
};

FN F safe(LOCAL const Float *c, float limit) {
  F a = V(c);
  a.x = a.x > 0 ? fmin(a.x, limit) : 0;
  a.y = a.y > 0 ? fmin(a.y, limit) : 0;
  a.z = a.z > 0 ? fmin(a.z, limit) : 0;
  return a;
}

// Surface shaders are linear in ambient() and trace(), so their weights are
// read by switching one term on at a time.
FN Shade shade(LOCAL const Scene &g, F eye, int slot, F p, F n, F d, F color, float u, float v) {
  Context c = {};
  c.scene = &g;
#ifndef __METAL_VERSION__
  for (int i = 0; i < 32; i++) c.surfaceArgs[i] = c.store[i];
#endif
#ifdef ALAYA_RT_DEVICE
  put(c.P, p); put(c.Ng, n);
  #pragma unroll 1
  for (int i = 0; usesLights(slot) && i < D_LIGHTS; i++) findLight(&c, i, c.lightL[i], c.lightC[i]);
#endif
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

#ifdef ALAYA_VOLUMES
// Density per unit length of a :volume shader at p. v is 0 on the faces of its
// box and 1 in the middle, u is the height in the box. The shader sets t, Cl
// (scattering colour) and Ci (emission).
FN float volumeAt(int slot, F p, float inside, float height, LOCAL F &albedo, LOCAL F &emission) {
  Context c = {};
#ifndef __METAL_VERSION__
  for (int i = 0; i < 32; i++) c.surfaceArgs[i] = c.store[i];
#endif
  put(c.P, p); put(c.Pg, p); put(c.Po, p);
  fill(c.Cl, 1); fill(c.Oi, 1);
  c.u = height; c.v = inside;
  c.pi = 3.14159265f; c.ncomps = 3; c.enter = 1; c.alpha = 1;
  runVolume(slot, &c);
  albedo = safe(c.Cl, 1);
  emission = safe(c.Ci, 1e4f);
  return c.t > 0 ? fmin(c.t, 1e4f) : 0.f;
}
#endif
}
