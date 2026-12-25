// CPU-only acceleration for the plain triangle pipeline (x86-64, AVX2 + FMA).
//  1. 8-wide BVH, boxes stored as structure-of-arrays rows, built from a
//     binned-SAH binary tree that is collapsed to 8 children per node.
//  2. Wavefront integrator: the paths of a few pixels advance one bounce at a
//     time, and their rays are traced as 8-ray packets that fall back to
//     single-ray traversal once a packet has diverged.
//  3. Ray/triangle tests for 8 triangles at once; leaf blocks are SoA.
//  4. Multi-threaded BVH construction, with early exit for shadow rays.
// The shading code and the random-number order are those of pathSample() in
// path.h, so the picture matches the scalar renderer up to rounding.
#pragma once
#include <immintrin.h>
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <thread>
#include <vector>

#define FAST_AVX2 __attribute__((target("avx2,fma")))

namespace fastcpu {
constexpr uint32_t LEAF = 0x80000000u, NONE = 0xFFFFFFFFu;
constexpr float BIG = 1e15f;
constexpr int LEAF_MAX = 8;

struct alignas(32) WideNode {
  float lo[3][8], hi[3][8];
  uint32_t child[8];
};
struct alignas(32) TriBlock {
  float a[3][8], e[3][8], f[3][8];
  int id[8];
};
struct Bvh {
  std::vector<WideNode> nodes;
  std::vector<TriBlock> blocks;
  double seconds = 0;
};

struct Ref {
  float lo[3], hi[3], c[3];
  int id;
};
struct BNode {
  float lo[3], hi[3];
  int left, right, first, count;
};
static inline float area(const float *lo, const float *hi) {
  float x = hi[0] - lo[0], y = hi[1] - lo[1], z = hi[2] - lo[2];
  return 2.f * (x * y + y * z + z * x);
}

struct Builder {
  std::vector<Ref> refs;
  std::vector<BNode> bn;
  std::atomic<int> next{0};
  std::atomic<int> spare{0};

  int build(int first, int count, int depth) {
    const int k = next.fetch_add(1);
    float lo[3] = {1e30f, 1e30f, 1e30f}, hi[3] = {-1e30f, -1e30f, -1e30f};
    float clo[3] = {1e30f, 1e30f, 1e30f}, chi[3] = {-1e30f, -1e30f, -1e30f};
    for (int i = first; i < first + count; i++) {
      const Ref &r = refs[i];
      for (int a = 0; a < 3; a++) {
        lo[a] = std::min(lo[a], r.lo[a]);
        hi[a] = std::max(hi[a], r.hi[a]);
        clo[a] = std::min(clo[a], r.c[a]);
        chi[a] = std::max(chi[a], r.c[a]);
      }
    }
    BNode &n = bn[k];
    for (int a = 0; a < 3; a++) n.lo[a] = lo[a], n.hi[a] = hi[a];
    n.first = first;
    n.count = count;
    n.left = n.right = -1;
    if (count == 1) return k;
    int axis = 0;
    float ext = chi[0] - clo[0];
    for (int a = 1; a < 3; a++)
      if (chi[a] - clo[a] > ext) axis = a, ext = chi[a] - clo[a];
    int mid = -1;
    if (ext > 0 && depth < 40) {
      constexpr int NB = 16;
      int cnt[NB] = {};
      float blo[NB][3], bhi[NB][3];
      for (int b = 0; b < NB; b++)
        for (int a = 0; a < 3; a++) blo[b][a] = 1e30f, bhi[b][a] = -1e30f;
      const float scale = NB * (1.f - 1e-6f) / ext;
      auto binOf = [&](const Ref &r) {
        int b = int((r.c[axis] - clo[axis]) * scale);
        return b < 0 ? 0 : b >= NB ? NB - 1 : b;
      };
      for (int i = first; i < first + count; i++) {
        const Ref &r = refs[i];
        const int b = binOf(r);
        cnt[b]++;
        for (int a = 0; a < 3; a++) {
          blo[b][a] = std::min(blo[b][a], r.lo[a]);
          bhi[b][a] = std::max(bhi[b][a], r.hi[a]);
        }
      }
      float rArea[NB];
      int rCount[NB];
      {
        float l[3] = {1e30f, 1e30f, 1e30f}, h[3] = {-1e30f, -1e30f, -1e30f};
        int c = 0;
        for (int b = NB - 1; b >= 1; b--) {
          if (cnt[b]) {
            for (int a = 0; a < 3; a++)
              l[a] = std::min(l[a], blo[b][a]), h[a] = std::max(h[a], bhi[b][a]);
            c += cnt[b];
          }
          rCount[b] = c;
          rArea[b] = c ? area(l, h) : 0.f;
        }
      }
      const float parent = std::max(area(lo, hi), 1e-30f);
      float best = 1e30f;
      int bestSplit = -1;
      {
        float l[3] = {1e30f, 1e30f, 1e30f}, h[3] = {-1e30f, -1e30f, -1e30f};
        int c = 0;
        for (int b = 1; b < NB; b++) {
          if (cnt[b - 1]) {
            for (int a = 0; a < 3; a++)
              l[a] = std::min(l[a], blo[b - 1][a]), h[a] = std::max(h[a], bhi[b - 1][a]);
            c += cnt[b - 1];
          }
          if (c && rCount[b]) {
            const float cost = 1.f + (area(l, h) * c + rArea[b] * rCount[b]) / parent;
            if (cost < best) best = cost, bestSplit = b;
          }
        }
      }
      if (bestSplit >= 0) {
        if (count <= LEAF_MAX && float(count) <= best) return k;
        Ref *m = std::partition(refs.data() + first, refs.data() + first + count,
                                [&](const Ref &r) { return binOf(r) < bestSplit; });
        mid = int(m - refs.data());
        if (mid == first || mid == first + count) mid = -1;
      }
    }
    if (mid < 0) {
      if (ext <= 0 && count <= LEAF_MAX) return k;
      mid = first + count / 2;
      std::nth_element(refs.begin() + first, refs.begin() + mid, refs.begin() + first + count,
                       [axis](const Ref &a, const Ref &b) { return a.c[axis] < b.c[axis]; });
    }
    int L = 0, R = 0;
    const int lc = mid - first, rc = first + count - mid;
    if (count >= 20000 && spare.fetch_sub(1) > 0) {
      std::thread th([&] { L = build(first, lc, depth + 1); });
      R = build(mid, rc, depth + 1);
      th.join();
      spare.fetch_add(1);
    } else {
      if (count >= 20000) spare.fetch_add(1);
      L = build(first, lc, depth + 1);
      R = build(mid, rc, depth + 1);
    }
    bn[k].left = L;
    bn[k].right = R;
    return k;
  }
};

struct Collapser {
  Builder &b;
  Bvh &out;
  const Primitive *t;
  uint32_t leaf(const BNode &n) {
    const uint32_t idx = uint32_t(out.blocks.size());
    out.blocks.emplace_back();
    TriBlock &tb = out.blocks.back();
    for (int i = 0; i < 8; i++) {
      tb.id[i] = -1;
      for (int a = 0; a < 3; a++) tb.a[a][i] = tb.e[a][i] = tb.f[a][i] = 0.f;
    }
    for (int i = 0; i < n.count; i++) {
      const Primitive &p = t[b.refs[n.first + i].id];
      tb.id[i] = b.refs[n.first + i].id;
      tb.a[0][i] = p.a.x, tb.a[1][i] = p.a.y, tb.a[2][i] = p.a.z;
      tb.e[0][i] = p.e.x, tb.e[1][i] = p.e.y, tb.e[2][i] = p.e.z;
      tb.f[0][i] = p.f.x, tb.f[1][i] = p.f.y, tb.f[2][i] = p.f.z;
    }
    return LEAF | idx;
  }
  uint32_t wide(const int *list, int m) {
    const uint32_t w = uint32_t(out.nodes.size());
    out.nodes.emplace_back();
    uint32_t ch[8];
    for (int i = 0; i < m; i++) ch[i] = ref(list[i]);
    WideNode &nd = out.nodes[w];
    for (int i = 0; i < 8; i++) {
      if (i < m) {
        const BNode &n = b.bn[list[i]];
        for (int a = 0; a < 3; a++) {
          const float padLo = std::fabs(n.lo[a]) * 2e-6f + 1e-6f, padHi = std::fabs(n.hi[a]) * 2e-6f + 1e-6f;
          nd.lo[a][i] = n.lo[a] - padLo;
          nd.hi[a][i] = n.hi[a] + padHi;
        }
        nd.child[i] = ch[i];
      } else {
        for (int a = 0; a < 3; a++) nd.lo[a][i] = nd.hi[a][i] = BIG;
        nd.child[i] = NONE;
      }
    }
    return w;
  }
  // Up to 8 children: repeatedly open the largest inner node.
  uint32_t ref(int bi) {
    const BNode &n = b.bn[bi];
    if (n.left < 0) return leaf(n);
    int list[8], m = 0;
    list[m++] = n.left;
    list[m++] = n.right;
    while (m < 8) {
      int pick = -1;
      float pa = -1;
      for (int i = 0; i < m; i++) {
        const BNode &c = b.bn[list[i]];
        if (c.left >= 0) {
          const float a = area(c.lo, c.hi);
          if (a > pa) pa = a, pick = i;
        }
      }
      if (pick < 0) break;
      const BNode c = b.bn[list[pick]];
      list[pick] = c.left;
      list[m++] = c.right;
    }
    return wide(list, m);
  }
};

static inline Bvh *buildBvh(const Primitive *t, int n, unsigned threads) {
  const auto start = std::chrono::steady_clock::now();
  Builder b;
  b.refs.resize(n);
  for (int i = 0; i < n; i++) {
    const Primitive &p = t[i];
    const F v[3] = {p.a, {p.a.x + p.e.x, p.a.y + p.e.y, p.a.z + p.e.z},
                    {p.a.x + p.f.x, p.a.y + p.f.y, p.a.z + p.f.z}};
    Ref &r = b.refs[i];
    r.id = i;
    r.lo[0] = std::min({v[0].x, v[1].x, v[2].x}), r.hi[0] = std::max({v[0].x, v[1].x, v[2].x});
    r.lo[1] = std::min({v[0].y, v[1].y, v[2].y}), r.hi[1] = std::max({v[0].y, v[1].y, v[2].y});
    r.lo[2] = std::min({v[0].z, v[1].z, v[2].z}), r.hi[2] = std::max({v[0].z, v[1].z, v[2].z});
    for (int a = 0; a < 3; a++) r.c[a] = .5f * (r.lo[a] + r.hi[a]);
  }
  b.bn.resize(size_t(2) * n);
  b.spare = int(threads) - 1;
  b.build(0, n, 0);
  Bvh *out = new Bvh;
  out->nodes.reserve(b.next / 2 + 2);
  Collapser c{b, *out, t};
  if (b.bn[0].left < 0) {
    int root = 0;
    c.wide(&root, 1);
  } else {
    c.ref(0);
  }
  out->seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count();
  return out;
}

struct Ray {
  F o, d;
  float maxT;
};

// ---- traversal ------------------------------------------------------------
FAST_AVX2 static inline float hmin(__m256 v) {
  __m256 m = _mm256_min_ps(v, _mm256_permute2f128_ps(v, v, 1));
  m = _mm256_min_ps(m, _mm256_shuffle_ps(m, m, _MM_SHUFFLE(1, 0, 3, 2)));
  m = _mm256_min_ps(m, _mm256_shuffle_ps(m, m, _MM_SHUFFLE(2, 3, 0, 1)));
  return _mm_cvtss_f32(_mm256_castps256_ps128(m));
}

// Eight triangles against one ray. Same tests as the scalar loop in path.h.
template <bool Shadow>
FAST_AVX2 static inline bool leafTest(const TriBlock &T, __m256 ox, __m256 oy, __m256 oz, __m256 dx,
                                      __m256 dy, __m256 dz, Hit &hit) {
  const __m256 fx = _mm256_load_ps(T.f[0]), fy = _mm256_load_ps(T.f[1]), fz = _mm256_load_ps(T.f[2]);
  const __m256 ex = _mm256_load_ps(T.e[0]), ey = _mm256_load_ps(T.e[1]), ez = _mm256_load_ps(T.e[2]);
  const __m256 hx = _mm256_fmsub_ps(dy, fz, _mm256_mul_ps(dz, fy));
  const __m256 hy = _mm256_fmsub_ps(dz, fx, _mm256_mul_ps(dx, fz));
  const __m256 hz = _mm256_fmsub_ps(dx, fy, _mm256_mul_ps(dy, fx));
  const __m256 det = _mm256_fmadd_ps(ez, hz, _mm256_fmadd_ps(ey, hy, _mm256_mul_ps(ex, hx)));
  const __m256 sx = _mm256_sub_ps(ox, _mm256_load_ps(T.a[0]));
  const __m256 sy = _mm256_sub_ps(oy, _mm256_load_ps(T.a[1]));
  const __m256 sz = _mm256_sub_ps(oz, _mm256_load_ps(T.a[2]));
  const __m256 inv = _mm256_div_ps(_mm256_set1_ps(1.f), det);
  const __m256 u = _mm256_mul_ps(_mm256_fmadd_ps(sz, hz, _mm256_fmadd_ps(sy, hy, _mm256_mul_ps(sx, hx))), inv);
  const __m256 qx = _mm256_fmsub_ps(sy, ez, _mm256_mul_ps(sz, ey));
  const __m256 qy = _mm256_fmsub_ps(sz, ex, _mm256_mul_ps(sx, ez));
  const __m256 qz = _mm256_fmsub_ps(sx, ey, _mm256_mul_ps(sy, ex));
  const __m256 v = _mm256_mul_ps(_mm256_fmadd_ps(dz, qz, _mm256_fmadd_ps(dy, qy, _mm256_mul_ps(dx, qx))), inv);
  const __m256 z = _mm256_mul_ps(_mm256_fmadd_ps(fz, qz, _mm256_fmadd_ps(fy, qy, _mm256_mul_ps(fx, qx))), inv);
  const __m256 zero = _mm256_setzero_ps();
  const __m256 absDet = _mm256_andnot_ps(_mm256_set1_ps(-0.f), det);
  __m256 ok = _mm256_cmp_ps(absDet, _mm256_set1_ps(1e-10f), _CMP_GE_OQ);
  ok = _mm256_and_ps(ok, _mm256_cmp_ps(u, zero, _CMP_GE_OQ));
  ok = _mm256_and_ps(ok, _mm256_cmp_ps(u, _mm256_set1_ps(1.f), _CMP_LE_OQ));
  ok = _mm256_and_ps(ok, _mm256_cmp_ps(v, zero, _CMP_GE_OQ));
  ok = _mm256_and_ps(ok, _mm256_cmp_ps(_mm256_add_ps(u, v), _mm256_set1_ps(1.f), _CMP_LE_OQ));
  ok = _mm256_and_ps(ok, _mm256_cmp_ps(z, _mm256_set1_ps(0.00008f), _CMP_GT_OQ));
  ok = _mm256_and_ps(ok, _mm256_cmp_ps(z, _mm256_set1_ps(hit.dist), _CMP_LT_OQ));
  const int mask = _mm256_movemask_ps(ok);
  if (!mask) return false;
  alignas(32) float zs[8], us[8], vs[8];
  _mm256_store_ps(zs, z);
  _mm256_store_ps(us, u);
  _mm256_store_ps(vs, v);
  int lane = __builtin_ctz(mask);
  if (!Shadow) {
    const __m256 zsel = _mm256_blendv_ps(_mm256_set1_ps(3e38f), z, ok);
    const float zmin = hmin(zsel);
    lane = __builtin_ctz(_mm256_movemask_ps(_mm256_cmp_ps(zsel, _mm256_set1_ps(zmin), _CMP_EQ_OQ)));
  }
  hit = {T.id[lane], zs[lane], us[lane], vs[lane]};
  return true;
}

struct StackEntry {
  uint32_t ref;
  float t;
};

// One ray from node `start` (0 is the root). Updates hit; for shadow rays
// returns at the first hit.
template <bool Shadow>
FAST_AVX2 static inline void traverse(const Bvh &B, uint32_t start, const float *o, const float *iv,
                                      const float *d, Hit &hit) {
  const __m256 ox = _mm256_set1_ps(o[0]), oy = _mm256_set1_ps(o[1]), oz = _mm256_set1_ps(o[2]);
  const __m256 ix = _mm256_set1_ps(iv[0]), iy = _mm256_set1_ps(iv[1]), iz = _mm256_set1_ps(iv[2]);
  const __m256 dx = _mm256_set1_ps(d[0]), dy = _mm256_set1_ps(d[1]), dz = _mm256_set1_ps(d[2]);
  const __m256 oix = _mm256_mul_ps(ox, ix), oiy = _mm256_mul_ps(oy, iy), oiz = _mm256_mul_ps(oz, iz);
  const __m256 zero = _mm256_setzero_ps();
  StackEntry stack[512];
  int sp = 0;
  uint32_t cur = start;
  for (;;) {
    if (cur & LEAF) {
      if (leafTest<Shadow>(B.blocks[cur & ~LEAF], ox, oy, oz, dx, dy, dz, hit) && Shadow) return;
    } else {
      const WideNode &nd = B.nodes[cur];
      const __m256 t0x = _mm256_fmsub_ps(_mm256_load_ps(nd.lo[0]), ix, oix);
      const __m256 t1x = _mm256_fmsub_ps(_mm256_load_ps(nd.hi[0]), ix, oix);
      const __m256 t0y = _mm256_fmsub_ps(_mm256_load_ps(nd.lo[1]), iy, oiy);
      const __m256 t1y = _mm256_fmsub_ps(_mm256_load_ps(nd.hi[1]), iy, oiy);
      const __m256 t0z = _mm256_fmsub_ps(_mm256_load_ps(nd.lo[2]), iz, oiz);
      const __m256 t1z = _mm256_fmsub_ps(_mm256_load_ps(nd.hi[2]), iz, oiz);
      const __m256 tn = _mm256_max_ps(_mm256_max_ps(_mm256_min_ps(t0x, t1x), _mm256_min_ps(t0y, t1y)),
                                      _mm256_max_ps(_mm256_min_ps(t0z, t1z), zero));
      const __m256 tf = _mm256_min_ps(_mm256_min_ps(_mm256_max_ps(t0x, t1x), _mm256_max_ps(t0y, t1y)),
                                      _mm256_min_ps(_mm256_max_ps(t0z, t1z), _mm256_set1_ps(hit.dist)));
      int mask = _mm256_movemask_ps(_mm256_cmp_ps(tn, tf, _CMP_LE_OQ));
      if (mask) {
        if (!(mask & (mask - 1))) {
          cur = nd.child[__builtin_ctz(mask)];
          continue;
        }
        alignas(32) float tnear[8];
        _mm256_store_ps(tnear, tn);
        int lane[8];
        int n = 0;
        while (mask) {
          const int c = __builtin_ctz(mask);
          mask &= mask - 1;
          int i = n++;
          while (i > 0 && tnear[lane[i - 1]] > tnear[c]) lane[i] = lane[i - 1], i--;
          lane[i] = c;
        }
        for (int i = n - 1; i >= 1; i--) stack[sp++] = {nd.child[lane[i]], tnear[lane[i]]};
        cur = nd.child[lane[0]];
        continue;
      }
    }
    for (;;) {
      if (!sp) return;
      const StackEntry e = stack[--sp];
      if (Shadow || e.t <= hit.dist) {
        cur = e.ref;
        break;
      }
    }
  }
}

struct PacketEntry {
  uint32_t ref, mask;
  float t;
};

// Up to eight rays go down together while they share nodes. A node left with
// one ray is finished by the single-ray loop.
template <bool Shadow>
FAST_AVX2 static void tracePacket(const Bvh &B, const float (*O)[8], const float (*IV)[8], const float (*D)[8],
                                  Hit *h, unsigned active) {
  PacketEntry stack[512];
  int sp = 0;
  uint32_t cur = 0, curMask = active, done = 0;
  const __m256 zero = _mm256_setzero_ps();
  auto single = [&](uint32_t ref, int L) {
    const float o[3] = {O[0][L], O[1][L], O[2][L]}, iv[3] = {IV[0][L], IV[1][L], IV[2][L]},
                d[3] = {D[0][L], D[1][L], D[2][L]};
    traverse<Shadow>(B, ref, o, iv, d, h[L]);
    if (Shadow && h[L].index >= 0) done |= 1u << L;
  };
  for (;;) {
    curMask &= ~done;
    if (curMask) {
      if (!(curMask & (curMask - 1))) {
        single(cur, __builtin_ctz(curMask));
      } else if (cur & LEAF) {
        const TriBlock &T = B.blocks[cur & ~LEAF];
        for (unsigned m = curMask; m; m &= m - 1) {
          const int L = __builtin_ctz(m);
          if (leafTest<Shadow>(T, _mm256_set1_ps(O[0][L]), _mm256_set1_ps(O[1][L]), _mm256_set1_ps(O[2][L]),
                               _mm256_set1_ps(D[0][L]), _mm256_set1_ps(D[1][L]), _mm256_set1_ps(D[2][L]), h[L]) &&
              Shadow)
            done |= 1u << L;
        }
      } else {
        const WideNode &nd = B.nodes[cur];
        const __m256 blx = _mm256_load_ps(nd.lo[0]), bhx = _mm256_load_ps(nd.hi[0]);
        const __m256 bly = _mm256_load_ps(nd.lo[1]), bhy = _mm256_load_ps(nd.hi[1]);
        const __m256 blz = _mm256_load_ps(nd.lo[2]), bhz = _mm256_load_ps(nd.hi[2]);
        unsigned childMask[8] = {0, 0, 0, 0, 0, 0, 0, 0};
        alignas(32) float tnear[8];
        const int first = __builtin_ctz(curMask);
        for (unsigned m = curMask; m; m &= m - 1) {
          const int L = __builtin_ctz(m);
          const __m256 ix = _mm256_set1_ps(IV[0][L]), iy = _mm256_set1_ps(IV[1][L]), iz = _mm256_set1_ps(IV[2][L]);
          const __m256 oix = _mm256_set1_ps(O[0][L] * IV[0][L]), oiy = _mm256_set1_ps(O[1][L] * IV[1][L]),
                       oiz = _mm256_set1_ps(O[2][L] * IV[2][L]);
          const __m256 t0x = _mm256_fmsub_ps(blx, ix, oix), t1x = _mm256_fmsub_ps(bhx, ix, oix);
          const __m256 t0y = _mm256_fmsub_ps(bly, iy, oiy), t1y = _mm256_fmsub_ps(bhy, iy, oiy);
          const __m256 t0z = _mm256_fmsub_ps(blz, iz, oiz), t1z = _mm256_fmsub_ps(bhz, iz, oiz);
          const __m256 tn = _mm256_max_ps(_mm256_max_ps(_mm256_min_ps(t0x, t1x), _mm256_min_ps(t0y, t1y)),
                                          _mm256_max_ps(_mm256_min_ps(t0z, t1z), zero));
          const __m256 tf = _mm256_min_ps(_mm256_min_ps(_mm256_max_ps(t0x, t1x), _mm256_max_ps(t0y, t1y)),
                                          _mm256_min_ps(_mm256_max_ps(t0z, t1z), _mm256_set1_ps(h[L].dist)));
          if (L == first) _mm256_store_ps(tnear, tn);
          int hm = _mm256_movemask_ps(_mm256_cmp_ps(tn, tf, _CMP_LE_OQ));
          while (hm) {
            childMask[__builtin_ctz(hm)] |= 1u << L;
            hm &= hm - 1;
          }
        }
        int lane[8];
        int n = 0;
        for (int c = 0; c < 8; c++) {
          if (!childMask[c]) continue;
          int i = n++;
          while (i > 0 && tnear[lane[i - 1]] > tnear[c]) lane[i] = lane[i - 1], i--;
          lane[i] = c;
        }
        if (n) {
          for (int i = n - 1; i >= 1; i--) stack[sp++] = {nd.child[lane[i]], childMask[lane[i]], tnear[lane[i]]};
          cur = nd.child[lane[0]];
          curMask = childMask[lane[0]];
          continue;
        }
      }
    }
    if (!sp) return;
    const PacketEntry e = stack[--sp];
    cur = e.ref;
    curMask = e.mask;
  }
}

static inline float inverse(float x) { return recip(x); }

// Rays are traced in groups of eight in the order given, so neighbours in the
// array should be similar rays.
FAST_AVX2 static void traceMany(const Bvh &B, const Ray *rays, Hit *hits, int n, bool shadow) {
  alignas(32) float O[3][8], IV[3][8], D[3][8];
  Hit h[8];
  for (int i = 0; i < n; i += 8) {
    const int g = std::min(8, n - i);
    for (int L = 0; L < g; L++) {
      const Ray &r = rays[i + L];
      O[0][L] = r.o.x, O[1][L] = r.o.y, O[2][L] = r.o.z;
      D[0][L] = r.d.x, D[1][L] = r.d.y, D[2][L] = r.d.z;
      IV[0][L] = inverse(r.d.x), IV[1][L] = inverse(r.d.y), IV[2][L] = inverse(r.d.z);
      h[L] = {-1, r.maxT, 0.f, 0.f};
    }
    const unsigned active = (1u << g) - 1u;
    if (g == 1) {
      const float o[3] = {O[0][0], O[1][0], O[2][0]}, iv[3] = {IV[0][0], IV[1][0], IV[2][0]},
                  d[3] = {D[0][0], D[1][0], D[2][0]};
      if (shadow) traverse<true>(B, 0, o, iv, d, h[0]);
      else traverse<false>(B, 0, o, iv, d, h[0]);
    } else if (shadow) {
      tracePacket<true>(B, O, IV, D, h, active);
    } else {
      tracePacket<false>(B, O, IV, D, h, active);
    }
    for (int L = 0; L < g; L++) hits[i + L] = h[L];
  }
}

}  // namespace fastcpu

// Single ray, used by the scalar integrator hooks in path.h.
Hit fastTriangles(const void *bvh, F o, F d, float maxT, bool shadow) {
  const fastcpu::Bvh &B = *static_cast<const fastcpu::Bvh *>(bvh);
  Hit hit = {-1, maxT, 0.f, 0.f};
  const float op[3] = {o.x, o.y, o.z}, dp3[3] = {d.x, d.y, d.z},
              iv[3] = {recip(d.x), recip(d.y), recip(d.z)};
  if (shadow) fastcpu::traverse<true>(B, 0, op, iv, dp3, hit);
  else fastcpu::traverse<false>(B, 0, op, iv, dp3, hit);
  return hit;
}
Hit fastIntersect(const void *bvh, F o, F d, float maxT, bool shadow) {
  const Hit hit = fastTriangles(bvh, o, d, maxT, shadow);
#ifdef ALAYA_SDF
  if (shadow && hit.index >= 0) return hit;
  return march(o, d, hit);   // implicit surfaces stay on the scalar marcher
#else
  return hit;
#endif
}

namespace fastcpu {
struct PathState {
  F o, d, energy, result;
  unsigned s;
};
struct ShadowJob {
  int path;
  F gain;
};
struct Scratch {
  std::vector<PathState> P;
  std::vector<int> alive, next;
  std::vector<Ray> rays;
  std::vector<Hit> hits;
  std::vector<ShadowJob> jobs;
  std::vector<float> ground;
};

// Sum of the samples of np consecutive pixels (all in one row), the same
// numbers as renderPixel() would give.
#ifdef ALAYA_FAST_WAVE
static inline void renderTile(const Scene &g, const Camera &c, int j0, int np, F *sum) {
  static thread_local Scratch S;
  const Bvh &B = *static_cast<const Bvh *>(g.fast);
  const F sunDir = norm(F{sin(c.azimuth), cos(c.azimuth), .78f});
  const int chunk = std::min(c.spp, 256);
  for (int pi = 0; pi < np; pi++) sum[pi] = {0, 0, 0};
  for (int k0 = 0; k0 < c.spp; k0 += chunk) {
    const int kn = std::min(chunk, c.spp - k0), N = np * kn;
    S.P.resize(N);
    S.alive.resize(N);
    for (int pi = 0; pi < np; pi++)
      for (int kk = 0; kk < kn; kk++) {
        const int idx = pi * kn + kk, j = j0 + pi, k = k0 + kk;
        unsigned s = (unsigned(j + 1) * 2654435761u) ^ (unsigned(k + 1) * 2246822519u);
        s |= 1u;
        const float sx = rand01(s), sy = rand01(s);
        const float u = ((j % c.w) + sx - .5f * c.w) / c.h;
        const float v = .5f - ((j / c.w) + sy) / c.h;
        const F d = norm(c.right * u + c.up * v - c.front * 2.2f);
        S.P[idx] = {c.eye, d, {1, 1, 1}, {0, 0, 0}, s};
        S.alive[idx] = idx;
      }
    for (int bounce = 0; bounce <= c.depth && !S.alive.empty(); bounce++) {
      const int na = int(S.alive.size());
      S.rays.resize(na);
      S.hits.resize(na);
      S.ground.resize(na);
      for (int i = 0; i < na; i++) {
        const PathState &q = S.P[S.alive[i]];
        const float ground = q.d.z < -.0001f && q.o.z > 0 ? -q.o.z / q.d.z : 1e8f;
        S.ground[i] = ground;
        S.rays[i] = {q.o, q.d, ground};
      }
      traceMany(B, S.rays.data(), S.hits.data(), na, false);
      S.rays.resize(2 * size_t(na));  // up to a sun and a sky ray per path
      S.next.clear();
      S.jobs.clear();
      for (int i = 0; i < na; i++) {
        const int pid = S.alive[i];
        PathState &q = S.P[pid];
        const Hit hit = S.hits[i];
        const float ground = S.ground[i];
        if (bounce == 0 && hit.index < 0) {
          const float y = sat(.55f + dp(q.d, c.up) * 2.6f);
          const F backdrop = F{1.42f, 1.18f, .86f} * (1 - y) + F{.13f, .34f, .66f} * y;
          if (ground > 5000) {
            q.result = q.result + q.energy * backdrop;
            continue;
          }
          const F location = q.o + q.d * ground;
          const float haze = 1 - exp(-dp(location, location) * .0024f);
          q.result = q.result + q.energy * backdrop * haze;
          q.energy = q.energy * (1 - haze);
          if (haze > .999f) continue;
        }
        if (hit.index < 0 && ground > 5000) {
          q.result = q.result + q.energy * skyLight(q.d);
          continue;
        }
        const F p = q.o + q.d * hit.dist;
        F n = {0, 0, 1};
        int m = 10;
        if (hit.index >= 0) {
          const Primitive &t = g.t[hit.index];
          if (c.smooth)
            n = norm(t.na + (t.nb - t.na) * hit.u + (t.nc - t.na) * hit.v);
          else
            n = norm(cp(t.e, t.f));
          if (dp(n, q.d) > 0) n = n * (-1.f);
          m = t.m;
        }
        const Mat a = surface(m, p, n, c.textureStrength);
        const F v = q.d * (-1.f);
        const F o = p + n * .00045f;
        const float prob = .13f + .72f * a.metallic;
        float u = rand01(q.s), phi = rand01(q.s) * 6.2831853f;
        const F l = sampleAxis(sunDir, 1 - .00024f * u, phi);
        if (dp(n, l) > 0) {
          S.rays[S.jobs.size()] = {o, l, 150.f};
          S.jobs.push_back({pid, q.energy * evaluateBSDF(a, n, v, l, prob).weight * F{5.5f, 4.51f, 3.42f}});
        }
        u = rand01(q.s);
        phi = rand01(q.s) * 6.2831853f;
        F d;
        if (rand01(q.s) < prob) {
          const float alpha = a.rough * a.rough;
          const F h = sampleAxis(n, sqrt((1 - u) / (1 + (alpha * alpha - 1) * u)), phi);
          if (dp(v, h) <= 0) continue;
          d = h * (2 * dp(v, h)) - v;
        } else
          d = sampleAxis(n, sqrt(u), phi);
        if (dp(n, d) <= 0) continue;
        const Eval e = evaluateBSDF(a, n, v, d, prob);
        q.energy = q.energy * e.weight * (1 / fmax(e.pdf, 1e-8f));
        q.o = o;
        q.d = d;
        if (bounce == c.depth) {
          if (d.z > 0) {
            S.rays[S.jobs.size()] = {o, d, 150.f};
            S.jobs.push_back({pid, q.energy * skyLight(d)});
          }
          continue;
        }
        S.next.push_back(pid);
      }
      // Shadow rays of this bounce, all at once. jobs and rays share indices.
      const int nj = int(S.jobs.size());
      if (nj) {
        S.hits.resize(std::max<size_t>(S.hits.size(), nj));
        traceMany(B, S.rays.data(), S.hits.data(), nj, true);
        for (int i = 0; i < nj; i++)
          if (S.hits[i].index < 0) S.P[S.jobs[i].path].result = S.P[S.jobs[i].path].result + S.jobs[i].gain;
      }
      S.alive.swap(S.next);
    }
    for (int pi = 0; pi < np; pi++)
      for (int kk = 0; kk < kn; kk++) sum[pi] = sum[pi] + clampSample(S.P[pi * kn + kk].result);
  }
}
#endif  // ALAYA_FAST_WAVE
}  // namespace fastcpu
