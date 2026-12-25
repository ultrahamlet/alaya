// Spheres by the million: snow, spray, dew, beads. Compiled only with -DALAYA_SPHERES, which
// accelerator.py passes when a scene has (spheres ...). A sphere is a centre and a radius; the
// material is that of the object. CPU and CUDA; rt.cu does the same with OptiX.
//
// path.h includes this file before instances.hpp.

constexpr int sphereIndex = 2147483645;   // Hit::index of a sphere; Hit::segment is its number

// d has length 1. The distance is taken from the point closest to the centre, which keeps small
// spheres round far from the origin.
FN bool hitSphere(Sphere q, F o, F d, float near, float end, LOCAL float &t) {
  const F to = q.c - o;
  const float b = dp(to, d);
  const F off = to - d * b;
  const float h2 = q.r * q.r - dp(off, off);
  if (!(h2 > 0)) return false;
  const float h = sqrt(h2);
  t = b - h > near ? b - h : b + h;
  return t > near && t < end;
}

#ifndef ALAYA_RT_DEVICE
// The loops have one exit each, for the reason given in hair.hpp.
FN Hit walkSpheres(Scene g, int root, F o, F d, float near, Hit hit, bool shadow) {
  const F inv = {recip(d.x), recip(d.y), recip(d.z)};
  int stack[64], size = 0, node = boxEntry(g.sphereNodes[root], o, inv, hit.dist) < 1e29f ? root : -1;
  while (node >= 0) {
    const Bounds b = g.sphereNodes[node];
    node = -1;
    if (b.l < 0) {
      for (int i = b.first; i < b.last; i++) {
        float t;
        if (hitSphere(g.spheres[i], o, d, near, hit.dist, t)) {
          hit.index = sphereIndex;
          hit.segment = i;
          hit.dist = t;
          hit.u = hit.v = 0;
        }
      }
      if (shadow && hit.index == sphereIndex) size = 0;
    } else {
      const float x = boxEntry(g.sphereNodes[b.l], o, inv, hit.dist), y = boxEntry(g.sphereNodes[b.r], o, inv, hit.dist);
      const int first = x <= y ? b.l : b.r, second = x <= y ? b.r : b.l;
      if (fmax(x, y) < 1e29f) stack[size++] = second;
      if (fmin(x, y) < 1e29f) node = first;
    }
    while (node < 0 && size > 0) {
      const int next = stack[--size];
      if (boxEntry(g.sphereNodes[next], o, inv, hit.dist) < 1e29f) node = next;
    }
  }
  return hit;
}
#endif
FN Sphere sphereAt(Scene g, Hit hit) {   // in world space
  Sphere s = g.spheres[hit.segment];
#ifdef ALAYA_INSTANCES
  if (hit.instance > 0) {
    const Instance q = g.inst[hit.instance - 1];
    s.c = turn(q, s.c) * q.scale + q.offset;
    s.r *= q.scale;
    if (q.material >= 0) s.material = q.material;
  }
#endif
  return s;
}
// How far the next ray starts from the surface: less than usual on small spheres.
FN float sphereGap(Sphere q) {
  return fmin(.00045f, fmax(.02f * q.r, 2e-6f * (fabs(q.c.x) + fabs(q.c.y) + fabs(q.c.z))));
}
