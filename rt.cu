// OptiX device programs: the path tracer of path.h with rays traced on the RT cores.
// BACKEND=optix builds this file to OptiX IR; rt_host.hpp loads it. Triangles use the built-in
// intersection, fibres and spheres the tests of hair.hpp and spheres.hpp, and implicit surfaces stay in dTrace().
#include <cmath>
#include <optix.h>
using namespace std;
#define ALAYA_DEVICE 1
#include "path.h"
#include "rt_params.h"
extern "C" __constant__ RtParams params;
FN float rtAperture() { return params.aperture; }
FN float rtFocus() { return params.focus; }

FN_ONCE Hit optixHit(F o, F d, float maxT, bool shadow) {
  Hit hit = {-1, maxT};
  if (!params.handle || !(maxT > rtNear)) return hit;
  optixTraverse(params.handle, make_float3(o.x, o.y, o.z), make_float3(d.x, d.y, d.z), rtNear, maxT, 0.f, 255,
                OPTIX_RAY_FLAG_DISABLE_ANYHIT | (shadow ? OPTIX_RAY_FLAG_TERMINATE_ON_FIRST_HIT : 0), 0, 1, 0);
  if (optixHitObjectIsHit()) {
    hit.index = optixHitObjectGetPrimitiveIndex();
    hit.dist = optixHitObjectGetRayTmax();
    hit.u = __uint_as_float(optixHitObjectGetAttribute_0());
    hit.v = __uint_as_float(optixHitObjectGetAttribute_1());
    const unsigned id = optixHitObjectGetInstanceId();
#ifdef ALAYA_INSTANCES
    if (id > 3) {
      const Instance q = params.scene.inst[id / 4 - 1];
      hit.instance = id / 4;
      hit.index += id % 4 == rtHair ? q.firstHair : id % 4 == rtSpheres ? q.firstBall : q.firstTri;
    }
#endif
#ifdef ALAYA_HAIR
    if (id % 4 == rtHair) {
      hit.segment = hit.index;
      hit.index = hairIndex;
    }
#endif
#ifdef ALAYA_SPHERES
    if (id % 4 == rtSpheres) {
      hit.segment = hit.index;
      hit.index = sphereIndex;
    }
#endif
  }
  return hit;
}

extern "C" __global__ void __raygen__path() {
  const int j = int(optixGetLaunchIndex().x);
  const F val = renderPixel(params.scene, params.camera, j, params.seed + params.start, params.seed + params.stop);
  params.rgb[j] = params.start ? params.rgb[j] + val : val;
}
extern "C" __global__ void __miss__none() {}

// Guides for the denoiser: mean colour and normal of the first hits, and the motion of the pixel.
FN F guideRay(Camera &c, float x, float y, unsigned &s, bool lens) {
  F d = norm(c.right * ((x - .5f * c.w) / c.h) + c.up * (.5f - y / c.h) - c.front * 2.2f);
#ifdef ALAYA_APERTURE
  if (lens) {
    const F sharp = c.eye + d * (params.focus / -dp(d, c.front));
    const float turn = 6.2831853f * rand01(s), reach = params.aperture * sqrt(rand01(s));
    c.eye = c.eye + norm(c.right) * (reach * cos(turn)) + norm(c.up) * (reach * sin(turn));
    d = norm(sharp - c.eye);
  }
#endif
  return d;
}
extern "C" __global__ void __raygen__guide() {
  const Camera cam = params.camera, old = params.before;
  const Scene g = params.scene;
  const int j = int(optixGetLaunchIndex().x), px = j % cam.w, py = j / cam.w;
  unsigned s = (unsigned(j + 1) * 2654435761u) ^ (unsigned(params.seed + 7) * 2246822519u) | 1u;
  F color = {0, 0, 0}, normal = {0, 0, 0};
  const int count = 16;
  #pragma unroll 1
  for (int k = 0; k <= count; k++) {
    const bool middle = k == count;   // the last ray is sharp and gives the motion
    Camera c = cam;
    const float jx = middle ? .5f : rand01(s), jy = middle ? .5f : rand01(s);
    const F d = guideRay(c, px + jx, py + jy, s, !middle), o = c.eye;
    const float ground = d.z < -.0001f && o.z > 0 ? -o.z / d.z : 1e8f;
    const Hit hit = intersectScene(g, o, d, ground, false);
    const F p = o + d * fmin(hit.dist, 1e4f);
    if (middle) {
      params.distance[j] = fmin(hit.dist, 1e4f);
      const F q = p - old.eye;
      const float depth = -dp(q, old.front), k2 = 2.2f / (fmax(depth, 1e-4f) * dp(old.right, old.right));
      params.flow[j] = {px + .5f - (dp(q, old.right) * k2 * old.h + .5f * old.w), py + .5f - (.5f - dp(q, old.up) * k2) * old.h, 0};
      break;
    }
    F n = {0, 0, 1}, a = {.6f, .6f, .6f};
#ifdef ALAYA_AREA_LIGHTS
    if (hitLight(o, d, hit.dist, true).index >= 0) { a = {1, 1, 1}; n = d * -1.f; } else
#endif
    if (hit.index < 0) ;
#ifdef ALAYA_HAIR
    else if (hit.index == hairIndex) {
      const HairSegment q = segmentAt(g, hit);
      const F axis = norm(q.b - q.a);
      a = dMaterial(q.material).color;
      n = norm(axis * dp(d, axis) - d);
    }
#endif
    else {
      int slot;
#ifdef ALAYA_SPHERES
      if (hit.index == sphereIndex) { const Sphere q = sphereAt(g, hit); n = norm(p - q.c); slot = q.material; }
      else
#endif
      if (hit.index == 2147483647) { n = dNormal(g, int(hit.u), p); slot = dObject(int(hit.u)).slot; }
      else {
        const Primitive t = primitiveAt(g, hit);
        n = cam.smooth ? norm(t.na + (t.nb - t.na) * hit.u + (t.nc - t.na) * hit.v) : norm(cp(t.e, t.f));
        slot = t.m - 12;
      }
      if (dp(n, d) > 0) n = n * -1.f;
      if (slot >= 0) { const DMaterial m = dMaterial(slot); a = m.ior > 0 ? F{1, 1, 1} : m.color; }
    }
    color = color + F{sat(a.x), sat(a.y), sat(a.z)};
    normal = normal + F{dp(n, norm(cam.right)), dp(n, norm(cam.up)), dp(n, cam.front)};
  }
  params.albedo[j] = color * (1.f / count);
  params.normal[j] = normal * (1.f / count);
}

#ifdef ALAYA_HAIR
extern "C" __global__ void __intersection__hair() {
  float t, u, v;
#ifdef ALAYA_INSTANCES
  // The object ray carries the scale of the copy; the ribbon test wants a direction of length 1.
  const float3 p = optixGetObjectRayOrigin(), q = optixGetObjectRayDirection();
  const F to = {q.x, q.y, q.z};
  const float size = sqrt(dp(to, to));
  const unsigned id = optixGetInstanceId();
  const int first = id > 3 ? params.scene.inst[id / 4 - 1].firstHair : 0;
  if (hitSegment(params.scene.hair[first + optixGetPrimitiveIndex()], F{p.x, p.y, p.z}, to * (1.f / size), optixGetRayTmax() * size, t, u, v))
    optixReportIntersection(t / size, 0, __float_as_uint(u), __float_as_uint(v));
#else
  // The only instance has the identity transform, so world and object rays are equal.
  const float3 o = optixGetWorldRayOrigin(), d = optixGetWorldRayDirection();
  if (hitSegment(params.scene.hair[optixGetPrimitiveIndex()], F{o.x, o.y, o.z}, F{d.x, d.y, d.z}, optixGetRayTmax(), t, u, v))
    optixReportIntersection(t, 0, __float_as_uint(u), __float_as_uint(v));
#endif
}
#endif

#ifdef ALAYA_SPHERES
extern "C" __global__ void __intersection__sphere() {
  float t;
#ifdef ALAYA_INSTANCES
  const float3 p = optixGetObjectRayOrigin(), q = optixGetObjectRayDirection();
  const F to = {q.x, q.y, q.z};
  const float size = sqrt(dp(to, to));
  const unsigned id = optixGetInstanceId();
  const int first = id > 3 ? params.scene.inst[id / 4 - 1].firstBall : 0;
#else
  const float3 p = optixGetWorldRayOrigin(), q = optixGetWorldRayDirection();
  const F to = {q.x, q.y, q.z};
  const float size = 1;
  const int first = 0;
#endif
  if (hitSphere(params.scene.spheres[first + optixGetPrimitiveIndex()], F{p.x, p.y, p.z}, to * (1.f / size), optixGetRayTmin() * size, optixGetRayTmax() * size, t))
    optixReportIntersection(t / size, 0, 0u, 0u);
}
#endif
