// Shared CPU / CUDA / Metal path integrator. All buffers use scalar 32-bit
// fields.
#ifdef __METAL_VERSION__
#include <metal_stdlib>
using namespace metal;
#define DEV device
#define LOCAL thread
#define FN inline
#elif defined(__CUDACC__)
#define DEV
#define LOCAL
#ifdef ALAYA_RT_DEVICE
#define FN __device__ inline
#define FN_ONCE __device__ __noinline__   // OptiX compiles forever when these are copied to every caller
#else
#define FN __host__ __device__ inline
#define FN_ONCE __host__ __device__ __noinline__   // nvcc 12.9 makes wrong code when everything is one function
#endif
#else
#define DEV
#define LOCAL
#define FN static inline
#endif
#ifndef FN_ONCE
#define FN_ONCE FN
#endif
struct F {
  float x, y, z;
};
struct Primitive {
  F a, e, f;
  int m;
  F na, nb, nc;   // corner normals; equal to the face normal when flat
};
struct Bounds {
  F lo, hi;
  int first, last, l, r;
};
// Scalar fields only: identical strides on C++, CUDA and Metal.
struct DBall { F center,radii,exponent; float weight; F x,y,z; int rotated; };
struct DCell { F center; float halfSize; int first,offset,count; };
#ifdef ALAYA_WAVE_BATCH
struct WaveFrame { float amp,lip,freq,phase,crest,angle,detail; };
#endif
#ifdef ALAYA_MV_GPU
struct VolumeLayer { F lower, upper, inverseSize, tint; int emission, scatter; };
#endif
struct VolumeLight { F position, power; float radiusSquared; };
#ifdef ALAYA_HAIR
// Part of a fibre from a to b with the radii ra and rb. tone scales the absorption of the strand.
struct HairSegment { F a, b; float ra, rb, tone; int material; };
#endif
#ifdef ALAYA_SPHERES
struct Sphere { F c; float r; int material; };
#endif
#ifdef ALAYA_INSTANCES
// A copy of a shared part: rows of its rotation, the root nodes of the part (-1 = none), its first
// triangle, fibre and sphere, and a material slot for all of it (-1 = as in the part).
struct Instance { F x, y, z, offset; float scale; int tri, hair, ball, firstTri, firstHair, firstBall, material, part; };
struct Part { int tri, tris, hair, hairs, ball, balls, triRoot, hairRoot, ballRoot; };
#endif
#if defined(ALAYA_HAIR) || defined(ALAYA_SPHERES) || defined(ALAYA_INSTANCES)
#define ALAYA_MORE_GEOMETRY   // intersectScene() has more to test than triangles and implicit surfaces
#endif
struct Scene {
  DEV const Primitive *t;
  DEV const Bounds *b;
  DEV const DBall *balls;
  DEV const DCell *cells;
  DEV const int *ids;
#ifdef ALAYA_FAST_ISECT
  const void *fast;   // 8-wide BVH from fastcpu.hpp; null selects the scalar BVH
#endif
#ifdef ALAYA_WAVE_BATCH
  WaveFrame wave;
#endif
#ifdef ALAYA_CLOUD_GRID_DEVICE
  DEV const float *cloudDensity, *cloudSunlight;
  F cloudTint;
#ifndef ALAYA_MV_GPU
  DEV const F *cloudEmission;
  int cloudEmissionOn;
#endif
#ifdef ALAYA_MV_GPU
  DEV const F *cloudEmission, *cloudScatter;
  DEV const VolumeLayer *cloudLayers;
  DEV const VolumeLight *cloudLights;
  DEV const float *cloudHaze;
  F cloudHeatShift;
  int cloudLightCount;
#endif
#endif
#ifdef ALAYA_HAIR
  DEV const HairSegment *hair;
  DEV const Bounds *hairNodes;
#endif
#ifdef ALAYA_SPHERES
  DEV const Sphere *spheres;
  DEV const Bounds *sphereNodes;
#endif
#ifdef ALAYA_INSTANCES
  DEV const Instance *inst;
  DEV const Bounds *instNodes;
#ifdef ALAYA_FAST_ISECT
  const void *const *partTrees;   // 8-wide BVHs of the parts; null selects the scalar ones
#endif
#endif
};
struct Camera {
  F eye, right, up, front;
  int w, h, spp, depth;
  float span, azimuth, textureStrength;
  int smooth;   // interpolate corner normals when the OBJ requested it
};
FN F operator+(F a, F b) { return {a.x + b.x, a.y + b.y, a.z + b.z}; }
FN F operator-(F a, F b) { return {a.x - b.x, a.y - b.y, a.z - b.z}; }
FN F operator*(F a, F b) { return {a.x * b.x, a.y * b.y, a.z * b.z}; }
FN F operator*(F a, float b) { return {a.x * b, a.y * b, a.z * b}; }
FN float dp(F a, F b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
FN F cp(F a, F b) {
  return {a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x};
}
FN F norm(F a) { return a * (1.f / sqrt(fmax(1e-24f, dp(a, a)))); }
FN float sat(float x) { return fmin(1.f, fmax(0.f, x)); }
FN float rand01(LOCAL unsigned &s) {
  s ^= s << 13;
  s ^= s >> 17;
  s ^= s << 5;
  return float(s >> 8) * 5.96046448e-8f;
}
FN float recip(float x) { return fabs(x) < 1.e-18f ? 1.e18f : 1.f / x; }
struct Hit {
  int index;
  float dist;
  float u, v;     // barycentric weights of e and f at the hit point
#if defined(ALAYA_HAIR) || defined(ALAYA_SPHERES)
  int segment;    // number of the fibre segment or sphere
#endif
#ifdef ALAYA_INSTANCES
  int instance;   // 1 + the copy that was hit; 0 = geometry in world space
#endif
};
#ifdef ALAYA_MORE_GEOMETRY
FN float boxEntry(DEV const Bounds &b, F o, F inv, float end) {
  const F a = (b.lo - o) * inv, c = (b.hi - o) * inv;
  const float n = fmax(0.f, fmax(fmin(a.x, c.x), fmax(fmin(a.y, c.y), fmin(a.z, c.z))));
  const float f = fmin(end, fmin(fmax(a.x, c.x), fmin(fmax(a.y, c.y), fmax(a.z, c.z))));
  return n <= f * 1.000001f ? n : 1e30f;
}
#endif
#ifdef ALAYA_INSTANCES
FN F turn(Instance q, F v) { return {dp(q.x, v), dp(q.y, v), dp(q.z, v)}; }
FN F turnBack(Instance q, F v) { return q.x * v.x + q.y * v.y + q.z * v.z; }
#endif
// The triangle or fibre of a hit, in world space.
FN Primitive primitiveAt(Scene g, Hit hit) {
  Primitive t = g.t[hit.index];
#ifdef ALAYA_INSTANCES
  if (hit.instance > 0) {
    const Instance q = g.inst[hit.instance - 1];
    t.a = turn(q, t.a) * q.scale + q.offset;
    t.e = turn(q, t.e) * q.scale;
    t.f = turn(q, t.f) * q.scale;
    t.na = turn(q, t.na);
    t.nb = turn(q, t.nb);
    t.nc = turn(q, t.nc);
    if (q.material >= 0) t.m = 12 + q.material;
  }
#endif
  return t;
}
#ifdef ALAYA_HAIR
FN HairSegment segmentAt(Scene g, Hit hit) {
  HairSegment s = g.hair[hit.segment];
#ifdef ALAYA_INSTANCES
  if (hit.instance > 0) {
    const Instance q = g.inst[hit.instance - 1];
    s.a = turn(q, s.a) * q.scale + q.offset;
    s.b = turn(q, s.b) * q.scale + q.offset;
    s.ra *= q.scale;
    s.rb *= q.scale;
    if (q.material >= 0) s.material = q.material;
  }
#endif
  return s;
}
#endif
// A box filled by a DR :volume shader. slot selects the shader.
struct VolumeBox { F lo, hi, ambient; float g; int slot; };
// Size of a light. shape: 0 = point or direction, 1 = rectangle, 2 = ellipse, 3 = sphere. u and v
// reach from the centre to the edges, n is the side that shines. A sphere has its radius in u.x.
struct AreaLight { int shape; F n, u, v; float area; int visible; };
#if defined(ALAYA_LISP_CORE)
namespace drl {
float displacement(int slot,F p);
float displacementAmplitude(int slot);
float displacementStepScale(int slot);
}
#endif
#ifdef ALAYA_DEVICE
#include "device.inc"
#elif defined(ALAYA_SDF)
#include "sdf.hpp"
#endif
#ifdef ALAYA_FAST_ISECT
Hit fastIntersect(const void *bvh, F o, F d, float maxT, bool shadow);
#endif
#ifdef ALAYA_RT_DEVICE
#ifdef ALAYA_APERTURE   // the lens is a launch parameter, so films can change it
FN float rtAperture();
FN float rtFocus();
#undef ALAYA_APERTURE
#undef ALAYA_FOCUS
#define ALAYA_APERTURE rtAperture()
#define ALAYA_FOCUS rtFocus()
#endif
FN_ONCE Hit optixHit(F o, F d, float maxT, bool shadow);   // rt.cu, on the RT cores
FN Hit intersectScene(Scene g, F o, F d, float maxT, bool shadow) {
  const Hit hit = optixHit(o, d, maxT, shadow);
  return shadow && hit.index >= 0 ? hit : dTrace(g, o, d, hit, shadow);
}
#else
// Balanced median splits keep traversal depth below 48.
#ifdef ALAYA_MORE_GEOMETRY
FN Hit intersectSolids(Scene g, F o, F d, float maxT, bool shadow) {   // the rest is added below
#else
FN Hit intersectScene(Scene g, F o, F d, float maxT, bool shadow) {
#endif
#ifdef ALAYA_FAST_ISECT
  if (g.fast) return fastIntersect(g.fast, o, d, maxT, shadow);
#endif
  Hit hit = {-1, maxT};
  int stack[48];
  int size = 1;
#ifdef ALAYA_SDF
  if (!g.b) size = 0;
#endif
  stack[0] = 0;
  F inv = {recip(d.x), recip(d.y), recip(d.z)};
  while (size) {
    Bounds b = g.b[stack[--size]];
    F a = (b.lo - o) * inv, c = (b.hi - o) * inv;
    float nearT =
        fmax(0.f, fmax(fmin(a.x, c.x), fmax(fmin(a.y, c.y), fmin(a.z, c.z))));
    float farT = fmin(
        hit.dist, fmin(fmax(a.x, c.x), fmin(fmax(a.y, c.y), fmax(a.z, c.z))));
    if (farT < nearT)
      continue;
    if (b.l >= 0) {
      stack[size++] = b.l;
      stack[size++] = b.r;
      continue;
    }
    for (int i = b.first; i < b.last; i++) {
      Primitive t = g.t[i];
      F h = cp(d, t.f), s = o - t.a;
      float det = dp(t.e, h);
      if (fabs(det) < 1e-10f)
        continue;
      float u = dp(s, h) / det;
      if (u < 0 || u > 1)
        continue;
      F q = cp(s, t.e);
      float v = dp(d, q) / det;
      if (v < 0 || u + v > 1)
        continue;
      float z = dp(t.f, q) / det;
      if (z > 0.00008f && z < hit.dist) {
        hit = {i, z, u, v};
        if (shadow)
          return hit;
      }
    }
  }
#ifdef ALAYA_DEVICE
  return dTrace(g,o,d,hit,shadow);
#elif defined(ALAYA_SDF)
  return march(o,d,hit);
#else
  return hit;
#endif
}
#endif
FN float hash3(F v) {
  unsigned h = unsigned(int(v.x)) * 1597334677u ^
               unsigned(int(v.y)) * 3812015801u ^
               unsigned(int(v.z)) * 2798796415u;
  h = (h ^ (h >> 16)) * 2246822519u;
  return float((h ^ (h >> 13)) >> 8) * 5.96046448e-8f;
}
FN float noise3(F v) {
  F q = {floor(v.x), floor(v.y), floor(v.z)}, s = v - q;
  s = s * s * (F{3, 3, 3} - s * 2.f);
  float r = 0;
  for (int i = 0; i < 8; i++) {
    F b = {float(i & 1), float((i >> 1) & 1), float(i >> 2)};
    r += hash3(q + b) * (b.x ? s.x : 1 - s.x) * (b.y ? s.y : 1 - s.y) *
         (b.z ? s.z : 1 - s.z);
  }
  return r;
}
struct Mat {
  F base;
  float rough, metallic;
  float ior;   // 0 = opaque; otherwise glass with this index relative to outside
};
FN_ONCE Mat surface(int m, F p, F n, float textureStrength) {
  Mat a = {{.83f, .74f, .57f}, .79f, 0};
  float v = 0;
  if (m == 0 || m == 1 || m == 2 || m == 9) {
    a.base = m == 0   ? F{.34f, .105f, .038f}
             : m == 1 ? F{.12f, .035f, .013f}
             : m == 2 ? F{.46f, .085f, .023f}
                      : F{.19f, .055f, .014f};
    float u = m == 9 || fabs(n.z) < .18f && m == 0 ? p.x + p.y
                                                   : p.z + .04f * (p.x + p.y);
    float warp = noise3(p * 1.7f);
    v = .19f * sin(143 * u + 12 * warp) + .38f * (noise3(p * 11.f) - .5f);
    a.rough = .57f + .1f * warp;
  } else if (m == 4 || m == 5) {
    a.base = m == 4 ? F{.068f, .088f, .109f} : F{.127f, .148f, .165f};
    v = .4f * (noise3(p * 5.f) - .5f) + .27f * (noise3(p * 48.f) - .5f);
    a.rough = .48f + v * .38f;
  } else if (m == 6 || m == 10) {
    a.base = m == 6 ? F{.47f, .41f, .335f} : F{.57f, .51f, .405f};
    v = .25f * (noise3(p * 4.f) - .5f) + .38f * (noise3(p * 65.f) - .5f);
    a.rough = .91f;
  } else if (m == 7 || m == 8) {
    a.base = m == 7 ? F{.15f, .27f, .196f} : F{.93f, .56f, .16f};
    a.metallic = .9f;
    a.rough = m == 7 ? .42f : .26f;
    v = .5f * (noise3(p * 15.f) - .5f);
  }
  a.base = a.base * (1.f + textureStrength * v);
  return a;
}
FN F sampleAxis(F n, float cosine, float phi) {
  F t = norm(cp(fabs(n.z) < .95f ? F{0, 0, 1} : F{1, 0, 0}, n));
  return n * cosine + (t * cos(phi) + cp(n, t) * sin(phi)) *
                          sqrt(fmax(0.f, 1 - cosine * cosine));
}
FN float smith(float x, float a2) {
  return 2 * x / (x + sqrt(a2 + (1 - a2) * x * x));
}
// Cook-Torrance GGX and Lambert. Return BRDF * NoL and the mixture PDF.
struct Eval {
  F weight;
  float pdf;
};
FN_ONCE Eval evaluateBSDF(Mat a, F n, F v, F l, float prob) {
  F h = norm(l + v);
  float nv = fmax(.0001f, dp(n, v)), nl = sat(dp(n, l)), nh = sat(dp(n, h)),
        vh = fmax(.0001f, dp(v, h));
  float alpha = a.rough * a.rough, a2 = alpha * alpha,
        k = nh * nh * (a2 - 1) + 1;
  float D = a2 / (3.14159265f * k * k);
  F whiteRGB = {1, 1, 1},
    f0 = whiteRGB * (.04f * (1 - a.metallic)) + a.base * a.metallic;
  float x = sat(1 - vh);
  F fresnel = f0 + (whiteRGB - f0) * (x * x * x * x * x);
  F diff = (whiteRGB - fresnel) * a.base * ((1 - a.metallic) * nl * .31830989f);
  return {diff + fresnel * (D * smith(nv, a2) * smith(nl, a2) / (4 * nv)),
          prob * D * nh / (4 * vh) + (1 - prob) * nl * .31830989f};
}
#ifdef ALAYA_HAIR
#include "hair.hpp"
#endif
#ifdef ALAYA_SPHERES
#include "spheres.hpp"
#endif
#ifdef ALAYA_INSTANCES
#include "instances.hpp"
#endif
#if defined(ALAYA_MORE_GEOMETRY) && !defined(ALAYA_RT_DEVICE)
FN Hit intersectScene(Scene g, F o, F d, float maxT, bool shadow) {
  Hit hit = intersectSolids(g, o, d, maxT, shadow);
#ifdef ALAYA_HAIR
  if (!(shadow && hit.index >= 0)) hit = walkHair(g, 0, o, d, hit, shadow);
#endif
#ifdef ALAYA_SPHERES
  if (!(shadow && hit.index >= 0)) hit = walkSpheres(g, 0, o, d, .00008f, hit, shadow);
#endif
#ifdef ALAYA_INSTANCES
  if (!(shadow && hit.index >= 0)) hit = intersectInstances(g, o, d, hit, shadow);
#endif
  return hit;
}
#endif
#if defined(ALAYA_GRAPH) || defined(D_GRAPH)
#include "lights.hpp"
#endif
FN F skyLight(F d) {
  float f = sat(d.z * 1.5f);
  return F{.92f, .89f, .8f} * (1 - f) + F{.29f, .54f, .97f} * f;
}
#ifdef ALAYA_CLOUDS
#ifdef ALAYA_CLOUD_GRID_DEVICE
#ifdef ALAYA_MV_GPU
#define CLOUD_EXTRA(g) ,g.cloudDensity,g.cloudSunlight,g.cloudEmission,g.cloudScatter,g.cloudLayers,g.cloudHaze
#else
#define CLOUD_EXTRA(g) ,g.cloudDensity,g.cloudSunlight,g.cloudTint,g.cloudEmission,g.cloudEmissionOn
#endif
#else
#define CLOUD_EXTRA(g)
#endif
#include "cloud_volume.hpp"
#endif
#ifdef ALAYA_VOLUME_DIRECT_LIGHT
FN void addVolumeDirect(Scene g, F o, F n, F v, Mat a, float prob, F energy, LOCAL F &result) {
#if defined(ALAYA_MV_GPU) && defined(ALAYA_CLOUD_GRID_DEVICE)
  for (int lightIndex=0; lightIndex<g.cloudLightCount; ++lightIndex) {
    const VolumeLight light = g.cloudLights[lightIndex];
#else
  for (const auto &light : cloud::emissionLights) {
#endif
    const F delta = light.position-o;
    const float r2 = dp(delta,delta);
    if (r2 <= 1.e-8f || dp(n,delta) <= 0) continue;
    const float distance = sqrt(r2);
    const F l = delta*(1.f/distance);
    if (intersectScene(g,o,l,distance,true).index<0) {
      const F weight = evaluateBSDF(a,n,v,l,prob).weight;
      result=result+energy*weight*light.power*(1.f/(r2+light.radiusSquared));
    }
  }
}

#ifdef ALAYA_VOLUME_BOUNCE
// The secondary hit uses the same graph palette and normal conventions as the primary hit.
FN Mat volumeBounceMaterial(Scene g, Camera cam, Hit hit, F p, F d, LOCAL F &n) {
#ifdef ALAYA_CLOUD_GRID_DEVICE
  // Device SDF hits use the sentinel index, as in the primary hit path.
  if (hit.index == 2147483647) {
    n = dNormal(g,int(hit.u),p);
    if (dp(n,d)>0) n=n*(-1.f);
    const DMaterial mat = dMaterial(dObject(int(hit.u)).slot);
    return {mat.color,mat.rough,mat.metal,mat.ior};
  }
  const Primitive t = primitiveAt(g, hit);
  n = cam.smooth ? norm(t.na+(t.nb-t.na)*hit.u+(t.nc-t.na)*hit.v) : norm(cp(t.e,t.f));
  if (dp(n,d)>0) n=n*(-1.f);
  Mat a = surface(t.m,p,n,cam.textureStrength);
  if (t.m>=11) {
    const DMaterial mat = dMaterial(t.m-12);
    a = {mat.color,mat.rough,mat.metal,mat.ior};
  }
  return a;
#else
  int material;
  if (hit.index == sdfIndex) {
    n = hit.v ? blobNormal(blobFields[int(hit.u)],p) : fieldNormal(p,int(hit.u));
    material = hit.v ? blobFields[int(hit.u)].tr.material : implicits[int(hit.u)].tr.material;
  } else {
    const Primitive t = primitiveAt(g, hit);
    n = cam.smooth ? norm(t.na+(t.nb-t.na)*hit.u+(t.nc-t.na)*hit.v) : norm(cp(t.e,t.f));
    material = t.m-12;
  }
  if (dp(n,d)>0) n=n*(-1.f);
  if (material<0) return surface(hit.index==sdfIndex ? 11 : g.t[hit.index].m,p,n,cam.textureStrength);
  const GraphMat mat = palette[material];
  return {mat.color,mat.rough,mat.metal};
#endif
}

FN F bounceVolumeLight(Scene g, Camera cam, F o, F n, F v, Mat a, LOCAL unsigned &s) {
  F result{};
#if defined(ALAYA_MV_GPU) && defined(ALAYA_CLOUD_GRID_DEVICE)
  if (g.cloudLightCount==0 || a.metallic>=1.f) return result;
#else
  if (cloud::emissionLights.empty() || a.metallic>=1.f) return result;
#endif
  const float rotation = rand01(s);
  for (int j=0; j<volumeBounceSamples; ++j) {
    // Stratified cosine samples for the diffuse lobe at the receiving surface.
    const float u = (j+rand01(s))/volumeBounceSamples;
    const float angle = rotation+j*.61803399f;
    const F ray = sampleAxis(n,sqrt(u),(angle-floor(angle))*6.2831853f);
    const Hit hit = intersectScene(g,o,ray,1.e8f,false);
    if (hit.index<0) continue;
    const F p = o+ray*hit.dist;
    F secondaryNormal{};
    const Mat secondary = volumeBounceMaterial(g,cam,hit,p,ray,secondaryNormal);
    F reflected{};
    addVolumeDirect(g,p+secondaryNormal*.00045f,secondaryNormal,ray*(-1.f),
                    secondary,.13f+.72f*secondary.metallic,F{1,1,1},reflected);

    // Lambert factor and cosine PDF cancel. Keep the BSDF's Fresnel diffuse weight.
    const float x = sat(1-dp(norm(v+ray),v));
    const float schlick = x*x*x*x*x;
    const F one{1,1,1};
    const F f0 = one*(.04f*(1-a.metallic))+a.base*a.metallic;
    const F diffuse = (one-f0)*(1-schlick)*a.base*(1-a.metallic);
    result = result+reflected*diffuse;
  }
  return result*(1.f/volumeBounceSamples);
}
#endif
#endif
#if defined(ALAYA_GRAPH) || defined(D_GRAPH)
// Material of a graph hit, used for glass. Anything else is opaque.
FN Mat glassMaterial(Scene g, Hit hit) {
  Mat a = {{0, 0, 0}, 0, 0, 0};
  if (hit.index < 0) return a;
#ifdef ALAYA_HAIR
  if (hit.index == hairIndex) return a;
#endif
  int slot;
#ifdef ALAYA_SPHERES
  if (hit.index == sphereIndex) slot = sphereAt(g, hit).material;
  else
#endif
#ifdef ALAYA_DEVICE
  if (hit.index == 2147483647) slot = dObject(int(hit.u)).slot;
  else slot = primitiveAt(g, hit).m - 12;
  if (slot >= 0) {
    DMaterial mat = dMaterial(slot);
    a = {mat.color, mat.rough, mat.metal, mat.ior};
  }
#else
  if (hit.index == sdfIndex)
    slot = hit.v ? blobFields[int(hit.u)].tr.material : implicits[int(hit.u)].tr.material;
  else slot = primitiveAt(g, hit).m - 12;
  if (slot >= 0) {
    GraphMat mat = palette[slot];
    a = {mat.color, mat.rough, mat.metal, mat.ior};
  }
#endif
  return a;
}

// The normal from the winding or field, not turned toward the ray. It tells
// whether a ray is entering or leaving a solid.
FN F outwardNormal(Scene g, Hit hit, F p) {
#ifdef ALAYA_SPHERES
  if (hit.index == sphereIndex) return norm(p - sphereAt(g, hit).c);
#endif
#ifdef ALAYA_DEVICE
  if (hit.index == 2147483647) return dNormal(g, int(hit.u), p);
#else
  if (hit.index == sdfIndex)
    return hit.v ? blobNormal(blobFields[int(hit.u)],p) : fieldNormal(p, int(hit.u));
#endif
  const Primitive t = primitiveAt(g, hit);
  return norm(cp(t.e, t.f));
}

#ifdef ALAYA_SPHERES
enum { glassLimit = 64 };   // spray and dew: many drops in a row
#else
enum { glassLimit = 16 };   // Metal has no constexpr outside functions
#endif
// Light reaching o along l. Glass tints shadow rays but does not bend them. clear: nothing at all in between.
FN_ONCE F solidThrough(Scene g, F o, F l, float end, LOCAL bool &clear) {
  Hit h = intersectScene(g, o, l, end, true);
  clear = h.index < 0;
  if (clear) return {1, 1, 1};
  if (glassMaterial(g, h).ior <= 0) return {0, 0, 0};
  F through = {1, 1, 1};
  float start = 0;
  for (int k = 0; k < glassLimit; k++) {
    h = intersectScene(g, o + l * start, l, end - start, false);
    if (h.index < 0) return through;
    Mat glass = glassMaterial(g, h);
    if (glass.ior <= 0) break;
    start += h.dist;
    if (dp(outwardNormal(g, h, o + l * start), l) < 0) through = through * glass.base;
    start += .0002f;
  }
  return {0, 0, 0};
}
#ifdef ALAYA_VOLUMES
#include "scene_volume.hpp"
#endif

// The same, with the light lost in volumes on the way.
FN F shadowThrough(Scene g, F o, F l, float end, LOCAL bool &clear) {
  F through = solidThrough(g, o, l, end, clear);
#ifdef ALAYA_VOLUMES
  if (through.x > 0 || through.y > 0 || through.z > 0) through = through * volumeThrough(o, l, end);
#endif
  return through;
}
FN F shadowThrough(Scene g, F o, F l, float end) {
  bool clear;
  return shadowThrough(g, o, l, end, clear);
}
#endif
#ifdef ALAYA_LISP
#include "dr_surface.hpp"
#endif
#ifdef ALAYA_VOLUMES
#define ALAYA_VOLUME_SCATTER
#include "scene_volume.hpp"
#endif
// Light found by the ray of the last bounce. pdf is that of the ray, see lightPdf below.
FN F lastRay(Scene g, F o, F d, float pdf) {
#ifdef ALAYA_AREA_LIGHTS
  const LightHit light = hitLight(o, d, 1e8f, false);
  if (light.index >= 0)
    return pdf != 0 && intersectScene(g, o, d, .9999f * light.dist, true).index < 0 ? light.radiance * bounceShare(pdf, light.pdf) : F{0, 0, 0};
#endif
  return d.z > 0 && intersectScene(g, o, d, 150, true).index < 0 ? skyLight(d) : F{0, 0, 0};
}
FN F pathSample(Scene g, Camera cam, F d, LOCAL unsigned &s) {
  F o = cam.eye, energy = {1, 1, 1}, result = {0, 0, 0};
  F sunDir = norm(F{sin(cam.azimuth), cos(cam.azimuth), .78f});
  int glassHits = 0;   // the first glassLimit interfaces do not use up bounces
  // Density with which the last bounce chose d. -1: only mirrors and glass so far, no light was sampled
  // for this ray. 0: the lights are counted already.
  float lightPdf = -1;
  for (int bounce = 0; bounce <= cam.depth; bounce++) {
    float ground = d.z < -.0001f && o.z > 0 ? -o.z / d.z : 1e8f;
#ifdef ALAYA_CLOUDS
    ground=1.e8f;
#endif
    Hit hit = intersectScene(g, o, d, ground, false);
#ifdef ALAYA_AREA_LIGHTS
    const LightHit lamp = hitLight(o, d, hit.dist, bounce == 0 && glassHits == 0);
    if (lamp.index >= 0) hit.dist = lamp.dist;
#endif
#ifdef ALAYA_VOLUMES
    scatterVolumes(g, o, d, hit.dist, bounce ? (ALAYA_VOLUME_STEPS + 3) / 4 : ALAYA_VOLUME_STEPS, energy, result, s);
#endif
#ifdef ALAYA_AREA_LIGHTS
    if (lamp.index >= 0) {
      if (lightPdf != 0) result = result + energy * lamp.radiance * bounceShare(lightPdf, lamp.pdf);
      break;
    }
#endif
    if (bounce == 0 && hit.index < 0) {
      float y = sat(.55f + dp(d, cam.up) * 2.6f);
      F backdrop = F{1.42f, 1.18f, .86f} * (1 - y) + F{.13f, .34f, .66f} * y;
      if (ground > 5000)
        return result + energy * backdrop;
      F location = o + d * ground;
      float haze = 1 - exp(-dp(location, location) * .0024f);
      result = result + energy * backdrop * haze;
      energy = energy * (1 - haze);
      if (haze > .999f)
        return result;
    }
    if (hit.index < 0 && ground > 5000) {
      result = result + energy * skyLight(d);
      break;
    }
#if defined(ALAYA_HAIR) && (defined(ALAYA_GRAPH) || defined(D_GRAPH))
    if (hit.index == hairIndex) {
      // Light scatters all around a fibre, so there is no normal and no offset from the surface.
      const HairLobes fibre = hairAt(g, hit, d * (-1.f));
      o = o + d * hit.dist;
      for (int li = 0; li < lightCount(); li++) {
        const LightRay q = lightRay(li, o, s);
        bool clear = false;
        const F through = q.fall > 0 ? shadowThrough(g, o, q.l, q.end, clear) : F{0, 0, 0};
        if (through.x > 0 || through.y > 0 || through.z > 0) {
          const Eval e = evaluateHair(fibre, q.l);
          result = result + energy * e.weight * q.power * q.fall * through * (clear ? lightShare(q.pdf, e.pdf) : 1.f);
        }
      }
      d = sampleHair(fibre, s);
      const Eval e = evaluateHair(fibre, d);
      if (!(e.pdf > 1e-8f)) break;
      energy = energy * e.weight * (1 / e.pdf);
      lightPdf = e.pdf;
      if (bounce == cam.depth) {
        result = result + energy * lastRay(g, o, d, lightPdf);
        break;
      }
      continue;
    }
#endif
    F p = o + d * hit.dist, n = {0, 0, 1};
    int m = 10;
    float gap = .00045f;
#ifdef ALAYA_SPHERES
    if (hit.index == sphereIndex) {
      const Sphere q = sphereAt(g, hit);
      n = norm(p - q.c);
      p = q.c + n * q.r;   // more accurate than the distance along the ray
      gap = sphereGap(q);
      if (dp(n, d) > 0) n = n * (-1.f);
      m = 12 + q.material;
    } else
#endif
#ifdef ALAYA_DEVICE
    if(hit.index==2147483647){
      n=dNormal(g,int(hit.u),p);
      if(dp(n,d)>0)n=n*(-1.f);
      m=11;
    } else
#elif defined(ALAYA_SDF)
    if(hit.index==sdfIndex){
#ifdef ALAYA_GRAPH
      n=hit.v ? blobNormal(blobFields[int(hit.u)],p) : fieldNormal(p,int(hit.u));
#else
      n=fieldNormal(p);
#endif
      if(dp(n,d)>0) n=n*(-1.f);
      m=11;
    } else
#endif
    if (hit.index >= 0) {
      Primitive t = primitiveAt(g, hit);
      if (cam.smooth)
        n = norm(t.na + (t.nb - t.na) * hit.u + (t.nc - t.na) * hit.v);
      else
        n = norm(cp(t.e, t.f));
      if (dp(n, d) > 0)
        n = n * (-1.f);
      m = t.m;
    }
    Mat a = surface(m, p, n, cam.textureStrength);
#ifdef ALAYA_DEVICE
    if(m>=11){
      DMaterial mat=dMaterial(m==11?dObject(int(hit.u)).slot:m-12);
      a={mat.color,mat.rough,mat.metal,mat.ior};
    }
#elif defined(ALAYA_SDF)
#ifdef ALAYA_GRAPH
    if(m==11 || m>=12){
      int slot=m-12;
      if(m==11) slot=hit.v ? blobFields[int(hit.u)].tr.material : implicits[int(hit.u)].tr.material;
      GraphMat mat=palette[slot];
      a={mat.color,mat.rough,mat.metal,mat.ior};
    }
#else
    if(m==11) a={fieldColor,.36f,0.f};
#endif
#endif
#if defined(ALAYA_GRAPH) || defined(D_GRAPH)
    if (a.ior > 0) {
      // Smooth dielectric: reflect or refract, chosen by the Fresnel weight.
      const bool entering = dp(outwardNormal(g, hit, p), d) < 0;
      const float eta = entering ? 1.f / a.ior : a.ior;
      const float cosI = sat(-dp(d, n));
      const float k = 1 - eta * eta * (1 - cosI * cosI);
      float fresnel = 1;   // total internal reflection
      if (k > 0) {
        float f0 = (a.ior - 1) / (a.ior + 1);
        f0 *= f0;
        const float x = 1 - (eta > 1 ? sqrt(k) : cosI);
        fresnel = f0 + (1 - f0) * (x * x * x * x * x);
      }
      if (rand01(s) < fresnel) {
        o = p + n * gap;
        d = d - n * (2 * dp(d, n));
      } else {
        o = p - n * gap;
        d = norm(d * eta + n * (eta * cosI - sqrt(k)));
        if (entering) energy = energy * a.base;
      }
      if (lightPdf > 0) lightPdf = 0;   // shadow rays went straight through the glass
      if (glassHits < glassLimit) {
        glassHits++;
        bounce--;
      }
      continue;
    }
#endif
#ifdef ALAYA_LISP
    int slot = -1;
#ifdef ALAYA_DEVICE
    if (m >= 11) slot = m == 11 ? dObject(int(hit.u)).slot : m - 12;
#else
    if (m >= 12) slot = m - 12;
    else if (m == 11 && hit.index == sdfIndex)
      slot = hit.v ? blobFields[int(hit.u)].tr.material : implicits[int(hit.u)].tr.material;
#endif
    if (slot >= 0 && drl::bumpFor(slot)) {
      drl::Context bumpContext{};
      bumpContext.P[0]=bumpContext.Pg[0]=bumpContext.Po[0]=p.x;
      bumpContext.P[1]=bumpContext.Pg[1]=bumpContext.Po[1]=p.y;
      bumpContext.P[2]=bumpContext.Pg[2]=bumpContext.Po[2]=p.z;
      bumpContext.N[0]=bumpContext.Ng[0]=n.x; bumpContext.I[0]=d.x; bumpContext.E[0]=cam.eye.x;
      bumpContext.N[1]=bumpContext.Ng[1]=n.y; bumpContext.I[1]=d.y; bumpContext.E[1]=cam.eye.y;
      bumpContext.N[2]=bumpContext.Ng[2]=n.z; bumpContext.I[2]=d.z; bumpContext.E[2]=cam.eye.z;
      // Hits carry no UVs, so s and t are two world axes, chosen by the
      // dominant axis of the normal (box projection). The tangents are the
      // surface's derivatives along them. Projecting p on per-point tangents
      // instead gives s = t = 0 all over a sphere at the origin.
      const float ax=fabs(n.x), ay=fabs(n.y), az=fabs(n.z);
      F tangentU, tangentV;
      if(az>=ax && az>=ay){
        bumpContext.s=p.x; bumpContext.t=p.y;
        tangentU=F{1,0,-n.x/n.z}; tangentV=F{0,1,-n.y/n.z};
      }else if(ay>=ax){
        bumpContext.s=p.x; bumpContext.t=p.z;
        tangentU=F{1,-n.x/n.y,0}; tangentV=F{0,-n.z/n.y,1};
      }else{
        bumpContext.s=p.y; bumpContext.t=p.z;
        tangentU=F{-n.y/n.x,1,0}; tangentV=F{-n.z/n.x,0,1};
      }
      bumpContext.u=bumpContext.s;
      bumpContext.v=bumpContext.t;
      drl::bump(slot,&bumpContext,tangentU,tangentV);
      const F bumped={bumpContext.N[0],bumpContext.N[1],bumpContext.N[2]};
      const float size=dp(bumped,bumped);
      if(size>1e-12f && size<1e12f) n=norm(bumped);
    }
    if (slot >= 0 && drl::shaderFor(slot) >= 0) {
#ifdef ALAYA_AREA_LIGHTS
      const float lightX = rand01(s), lightY = rand01(s);
#else
      const float lightX = 0, lightY = 0;
#endif
      const drl::Shade sh = drl::shade(g, cam.eye, slot, p, n, d, a.base, hit.u, hit.v, lightX, lightY);
      result = result + energy * sh.direct;
      const float wd = sh.diffuse.x + sh.diffuse.y + sh.diffuse.z;
      const float wr = sh.reflect.x + sh.reflect.y + sh.reflect.z;
      if (wd + wr <= 0) break;
      const float pd = wd / (wd + wr);
      o = p + n * gap;
      if (rand01(s) < pd) {
        lightPdf = 0;
        const float u1 = rand01(s), u2 = rand01(s) * 6.2831853f;
        d = sampleAxis(n, sqrt(u1), u2);
        energy = energy * sh.diffuse * (1 / pd);
      } else {
        d = sh.mirror;
        lightPdf = -1;
        energy = energy * sh.reflect * (1 / (1 - pd));
      }
      if (dp(n, d) <= 0) break;
      if (bounce == cam.depth) {
        result = result + energy * lastRay(g, o, d, lightPdf);
        break;
      }
      continue;
    }
#endif
    F v = d * (-1.f);
    o = p + n * gap;
    float prob = .13f + .72f * a.metallic;
    float u = rand01(s), phi = rand01(s) * 6.2831853f;
#if defined(ALAYA_GRAPH) || defined(D_GRAPH)
    for (int li = 0; li < lightCount(); li++) {
      const LightRay q = lightRay(li, o, s);
      F through = {0, 0, 0};
      bool clear = false;
      if (q.fall > 0 && dp(n, q.l) > 0) through = shadowThrough(g, o, q.l, q.end, clear);
      if (through.x > 0 || through.y > 0 || through.z > 0) {
        const Eval e = evaluateBSDF(a, n, v, q.l, prob);
        result = result + energy * e.weight * q.power * q.fall * through * (clear ? lightShare(q.pdf, e.pdf) : 1.f);
      }
    }
#else
    F l = sampleAxis(sunDir, 1 - .00024f * u, phi);
    if (dp(n, l) > 0 && intersectScene(g, o, l, 150, true).index < 0) {
      result = result + energy * evaluateBSDF(a, n, v, l, prob).weight *
                            F{5.5f, 4.51f, 3.42f};
    }
#endif
#ifdef ALAYA_VOLUME_DIRECT_LIGHT
    addVolumeDirect(g,o,n,v,a,prob,energy,result);
#ifdef ALAYA_VOLUME_BOUNCE
    result=result+energy*bounceVolumeLight(g,cam,o,n,v,a,s);
#endif
#endif
#ifdef ALAYA_CLOUDS
    return result;
#endif
    u = rand01(s);
    phi = rand01(s) * 6.2831853f;
    if (rand01(s) < prob) {
      float alpha = a.rough * a.rough;
      F h = sampleAxis(n, sqrt((1 - u) / (1 + (alpha * alpha - 1) * u)), phi);
      if (dp(v, h) <= 0)
        break;
      d = h * (2 * dp(v, h)) - v;
    } else
      d = sampleAxis(n, sqrt(u), phi);
    if (dp(n, d) <= 0)
      break;
    Eval e = evaluateBSDF(a, n, v, d, prob);
    energy = energy * e.weight * (1 / fmax(e.pdf, 1e-8f));
    lightPdf = fmax(e.pdf, 1e-8f);
    if (bounce == cam.depth) {
      result = result + energy * lastRay(g, o, d, lightPdf);
      break;
    }
  }
  return result;
}
#ifdef ALAYA_CLOUDS
FN F volumeBackground(Scene g, Camera c, F d, LOCAL const Hit &hit, float distanceBefore, LOCAL unsigned &s) {
  const F sky = cloud::sky(d);
  if (hit.index<0) return sky;
  const F surface = pathSample(g,c,d,s);
  const float haze = 1-exp(-.010f*(hit.dist+distanceBefore));
  const F fill = skyLight(F{0,0,.8f})*.043f;
  return cloud::blend(surface+fill,sky*.40f,haze*.88f);
}
#endif

// (render (clamp x)): scale down a sample whose brightest channel is above x, keeping its colour.
// Near a point light inside a volume a few samples are thousands of times brighter than the rest
// and stay as white dots; this trades them for a slightly darker mean. NaN samples become black.
FN F clampSample(F s) {
#ifdef ALAYA_CLAMP
  const float top = float(ALAYA_CLAMP), m = fmax(s.x, fmax(s.y, s.z));
  if (!(m <= top)) s = m > 0 ? s * (top / m) : F{0, 0, 0};
#endif
  return s;
}
FN F renderPixel(Scene g, Camera c, int j, int begin, int end) {
#ifdef ALAYA_APERTURE
  const F eye = c.eye;
#endif
  F sum = {0, 0, 0};
  for (int k = begin; k < end; k++) {
    unsigned s =
        (unsigned(j + 1) * 2654435761u) ^ (unsigned(k + 1) * 2246822519u);
    s |= 1u;
    const float sx=rand01(s), sy=rand01(s);
    float u = ((j % c.w) + sx - .5f * c.w) / c.h;
    float v = .5f - ((j / c.w) + sy) / c.h;
#ifdef ALAYA_DISTORTION_A
    // Radius in picture heights: .5 at the middle of the top edge.
    const float r2 = u * u + v * v;
    const float bend = 1 + float(ALAYA_DISTORTION_A) * r2 + float(ALAYA_DISTORTION_B) * r2 * r2;
    u *= bend;
    v *= bend;
#endif
    F d = norm(c.right * u + c.up * v - c.front * 2.2f);
#ifdef ALAYA_APERTURE
    // Thin lens: rays from a disk meet again on the plane in focus.
    const F sharp = eye + d * (float(ALAYA_FOCUS) / -dp(d, c.front));
    const float turn = 6.2831853f * rand01(s), reach = float(ALAYA_APERTURE) * sqrt(rand01(s));
    c.eye = eye + norm(c.right) * (reach * cos(turn)) + norm(c.up) * (reach * sin(turn));
    d = norm(sharp - c.eye);
#endif
#ifdef ALAYA_CLOUDS
    const Hit hit=intersectScene(g,c.eye,d,1.e8f,false);
#ifdef ALAYA_HEAT_HAZE
    float split = 0;
    F refracted{};
#ifdef ALAYA_CLOUD_GRID_DEVICE
    const F shift = g.cloudHeatShift;
#else
    const F shift = cloud::heatShift;
#endif
    if (cloud::heatRay(c.eye,d,hit.dist,split,refracted,shift)) {
      Camera backCamera = c;
      backCamera.eye = c.eye+d*split;
      const Hit backHit = intersectScene(g,backCamera.eye,refracted,1.e8f,false);
      const F back = volumeBackground(g,backCamera,refracted,backHit,split,s);
      const F behindHeat = cloud::composite(back,backCamera.eye,refracted,backHit.dist CLOUD_EXTRA(g));
      sum = sum+clampSample(cloud::composite(behindHeat,c.eye,d,split CLOUD_EXTRA(g)));
      continue;
    }
#endif
    const F base = volumeBackground(g,c,d,hit,0,s);
    sum=sum+clampSample(cloud::composite(base,c.eye,d,hit.dist CLOUD_EXTRA(g)));
#else
    sum = sum + clampSample(pathSample(g, c, d, s));
#endif
  }
  return sum;
}
