// Copies of shared geometry: a tree over the placements, and one tree per shared part below it.
// Compiled only with -DALAYA_INSTANCES, which accelerator.py passes when compile_graph() wrote
// placements. The ray is moved into the space of the part, so nothing is stored per copy but its
// placement. CPU and CUDA; rt.cu does the same with OptiX instances.
//
// path.h includes this file after hair.hpp and spheres.hpp.
#ifndef ALAYA_RT_DEVICE
#ifdef ALAYA_FAST_ISECT
Hit fastTriangles(const void *bvh, F o, F d, float maxT, bool shadow);
#endif
// The loops have one exit each, for the reason given in hair.hpp.
FN Hit walkTriangles(Scene g, int root, F o, F d, Hit hit, bool shadow, int instance) {
  const F inv = {recip(d.x), recip(d.y), recip(d.z)};
  int stack[64], size = 0, node = boxEntry(g.b[root], o, inv, hit.dist) < 1e29f ? root : -1;
  while (node >= 0) {
    const Bounds b = g.b[node];
    node = -1;
    if (b.l < 0) {
      for (int i = b.first; i < b.last; i++) {
        const Primitive t = g.t[i];
        const F h = cp(d, t.f), s = o - t.a, q = cp(s, t.e);
        const float det = dp(t.e, h), k = 1.f / det, u = dp(s, h) * k, v = dp(d, q) * k, z = dp(t.f, q) * k;
        if (fabs(det) >= 1e-10f && u >= 0 && v >= 0 && u + v <= 1 && z > .00008f && z < hit.dist) {
          hit.index = i;
          hit.instance = instance;
          hit.dist = z;
          hit.u = u;
          hit.v = v;
        }
      }
      if (shadow && hit.instance == instance) size = 0;
    } else {
      const float x = boxEntry(g.b[b.l], o, inv, hit.dist), y = boxEntry(g.b[b.r], o, inv, hit.dist);
      const int near = x <= y ? b.l : b.r, far = x <= y ? b.r : b.l;
      if (fmax(x, y) < 1e29f) stack[size++] = far;
      if (fmin(x, y) < 1e29f) node = near;
    }
    while (node < 0 && size > 0) {
      const int next = stack[--size];
      if (boxEntry(g.b[next], o, inv, hit.dist) < 1e29f) node = next;
    }
  }
  return hit;
}

// One copy. The scale stays in the direction for triangles, so distances are those of the world.
// Fibres and spheres need a direction of length 1.
FN Hit intersectCopy(Scene g, int copy, F o, F d, Hit hit, bool shadow) {
  const Instance q = g.inst[copy];
  const float k = 1.f / q.scale;
  const F from = turnBack(q, o - q.offset) * k, to = turnBack(q, d);
#ifdef ALAYA_FAST_ISECT
  if (g.partTrees) {
    if (g.partTrees[q.part]) {
      Hit h = fastTriangles(g.partTrees[q.part], from, to * k, hit.dist, shadow);
      if (h.index >= 0) {
        hit = h;
        hit.index += q.firstTri;
        hit.instance = copy + 1;
      }
    }
  } else
#endif
  if (q.tri >= 0) hit = walkTriangles(g, q.tri, from, to * k, hit, shadow, copy + 1);
#ifdef ALAYA_HAIR
  if (q.hair >= 0 && !(shadow && hit.index >= 0)) {
    Hit h = hit;
    h.index = -1;
    h.dist = hit.dist * k;
    h = walkHair(g, q.hair, from, to, h, shadow);
    if (h.index == hairIndex) {
      hit = h;
      hit.dist = h.dist * q.scale;
      hit.instance = copy + 1;
    }
  }
#endif
#ifdef ALAYA_SPHERES
  if (q.ball >= 0 && !(shadow && hit.index >= 0)) {
    Hit h = hit;
    h.index = -1;
    h.dist = hit.dist * k;
    h = walkSpheres(g, q.ball, from, to, .00008f * k, h, shadow);
    if (h.index == sphereIndex) {
      hit = h;
      hit.dist = h.dist * q.scale;
      hit.instance = copy + 1;
    }
  }
#endif
  return hit;
}

FN Hit intersectInstances(Scene g, F o, F d, Hit hit, bool shadow) {
  const F inv = {recip(d.x), recip(d.y), recip(d.z)};
  int stack[64], size = 0, node = boxEntry(g.instNodes[0], o, inv, hit.dist) < 1e29f ? 0 : -1;
  while (node >= 0) {
    const Bounds b = g.instNodes[node];
    node = -1;
    if (b.l < 0) {   // a leaf holds one copy
      hit = intersectCopy(g, b.first, o, d, hit, shadow);
      if (shadow && hit.index >= 0) size = 0;
    } else {
      const float x = boxEntry(g.instNodes[b.l], o, inv, hit.dist), y = boxEntry(g.instNodes[b.r], o, inv, hit.dist);
      const int near = x <= y ? b.l : b.r, far = x <= y ? b.r : b.l;
      if (fmax(x, y) < 1e29f) stack[size++] = far;
      if (fmin(x, y) < 1e29f) node = near;
    }
    while (node < 0 && size > 0) {
      const int next = stack[--size];
      if (boxEntry(g.instNodes[next], o, inv, hit.dist) < 1e29f) node = next;
    }
  }
  return hit;
}
#endif
