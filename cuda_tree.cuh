// Device-side octree build for blob fields. Mirrors BlobField::split in blob.hpp:
// same split rule, same child order (octant = x + 2y + 4z), same stable member
// order in every leaf, so the leaf lists (and the picture) match the host tree.
// Built breadth first, one level at a time, in two passes: the first counts the
// cells and references, the second fills buffers of exactly that size.
#include <thrust/device_ptr.h>
#include <thrust/scan.h>
#include <thrust/sequence.h>
#include <thrust/execution_policy.h>
#include <cub/cub.cuh>
#include <chrono>
#include <climits>
#include <iostream>

namespace gputree {
constexpr int TB = 128;

void ck(cudaError_t e) {
  if (e != cudaSuccess) throw runtime_error(cudaGetErrorString(e));
}
template <class T> T *dalloc(size_t n) {
  T *p = nullptr;
  ck(cudaMalloc(&p, (n ? n : 1) * sizeof(T)));
  return p;
}
template <class T> T hget(const T *p, size_t i) {
  T v;
  ck(cudaMemcpy(&v, p + i, sizeof(T), cudaMemcpyDeviceToHost));
  return v;
}

__device__ __forceinline__ F ballBounds(const DBall &b) {
  if (!b.rotated) return b.radii;
  float r = fmaxf(b.radii.x, fmaxf(b.radii.y, b.radii.z));
  return {r, r, r};
}

// Octant tests use only adds and compares, so they match the host bit for bit.
__global__ void countKernel(const DBall *balls, const int *refs, const int *off, const int *cnt,
                            const float4 *ch, int depth, int maxDepth, int *cc) {
  int k = blockIdx.x, n = cnt[k];
  float4 c = ch[k];
  float h = c.w * .5f;
  if (!(depth < maxDepth && n > 8 && h > 0)) return;
  __shared__ int cs[8];
  if (threadIdx.x < 8) cs[threadIdx.x] = 0;
  __syncthreads();
  int loc[8];
#pragma unroll
  for (int j = 0; j < 8; j++) loc[j] = 0;
  const int *r = refs + off[k];
  for (int i = threadIdx.x; i < n; i += TB) {
    const DBall &b = balls[r[i]];
    F rr = ballBounds(b);
#pragma unroll
    for (int j = 0; j < 8; j++) {
      float qx = b.center.x - (c.x + ((j & 1) ? h : -h));
      float qy = b.center.y - (c.y + ((j & 2) ? h : -h));
      float qz = b.center.z - (c.z + ((j & 4) ? h : -h));
      if (fabsf(qx) > h + rr.x || fabsf(qy) > h + rr.y || fabsf(qz) > h + rr.z) continue;
      loc[j]++;
    }
  }
#pragma unroll
  for (int j = 0; j < 8; j++)
    if (loc[j]) atomicAdd(&cs[j], loc[j]);
  __syncthreads();
  if (threadIdx.x < 8) cc[8 * (size_t)k + threadIdx.x] = cs[threadIdx.x];
}

__global__ void decideKernel(const int *cnt, const float4 *ch, const int *cc, int depth, int maxDepth,
                             size_t N, int *flag, long long *childRefs) {
  size_t k = blockIdx.x * (size_t)blockDim.x + threadIdx.x;
  if (k >= N) return;
  int n = cnt[k];
  float h = ch[k].w * .5f;
  bool split = false;
  long long refs = 0;
  if (depth < maxDepth && n > 8 && h > 0) {
    for (int j = 0; j < 8; j++) refs += cc[8 * k + j];
    split = refs > 0 && refs <= 4LL * n;
  }
  flag[k] = split;
  childRefs[k] = split ? refs : 0;
}

__device__ __forceinline__ float pw(float a, float e) {
  float s = __fmul_rn(a, a);
  return e == 2.f ? s : __fmul_rn(__fmul_rn(s, a), a);
}
// Leaf support test of BlobField::split, evaluated without fused multiply-add.
__device__ __forceinline__ bool tightKeep(const DBall &b, float4 c) {
  F r = ballBounds(b);
  float ux = fmaxf(0.f, fabsf(b.center.x - c.x) - c.w) / r.x;
  float uy = fmaxf(0.f, fabsf(b.center.y - c.y) - c.w) / r.y;
  float uz = fmaxf(0.f, fabsf(b.center.z - c.z) - c.w) / r.z;
  float m = __fadd_rn(__fadd_rn(pw(ux, b.exponent.x), pw(uy, b.exponent.y)), pw(uz, b.exponent.z));
  return m <= 1.00001f;
}

__global__ void leafCountKernel(const DBall *balls, const int *refs, const int *off, const int *cnt,
                                const float4 *ch, const int *flag, int *leafCnt) {
  int k = blockIdx.x;
  if (flag[k] || cnt[k] == 0) {
    if (threadIdx.x == 0) leafCnt[k] = 0;
    return;
  }
  __shared__ int total;
  if (threadIdx.x == 0) total = 0;
  __syncthreads();
  const int *r = refs + off[k];
  float4 c = ch[k];
  int mine = 0;
  for (int i = threadIdx.x; i < cnt[k]; i += TB) mine += tightKeep(balls[r[i]], c);
  if (mine) atomicAdd(&total, mine);
  __syncthreads();
  if (threadIdx.x == 0) leafCnt[k] = total;
}

__global__ void leafWriteKernel(const DBall *balls, const int *refs, const int *off, const int *cnt,
                                const float4 *ch, const int *flag, const int *cell,
                                const long long *leafOff, const int *leafCnt, long long poolPos,
                                long long nFields, int ballStart, int *pool, DCell *cells,
                                size_t cellBase) {
  int k = blockIdx.x;
  if (flag[k]) return;
  typedef cub::BlockScan<int, TB> Scan;
  __shared__ typename Scan::TempStorage tmp;
  int n = cnt[k];
  long long at = poolPos + leafOff[k];
  const int *r = refs + off[k];
  float4 c = ch[k];
  int run = 0;
  for (int base = 0; base < n; base += TB) {
    int i = base + threadIdx.x, keep = 0, id = 0;
    if (i < n) {
      id = r[i];
      keep = tightKeep(balls[id], c);
    }
    int pos, tot;
    Scan(tmp).ExclusiveSum(keep, pos, tot);
    if (keep) pool[at + run + pos] = ballStart + id;
    run += tot;
    __syncthreads();
  }
  if (threadIdx.x == 0) {
    DCell &d = cells[cellBase + cell[k]];
    d.first = -1;
    d.offset = int(nFields + at);
    d.count = leafCnt[k];
  }
}

__global__ void scatterKernel(const DBall *balls, const int *refs, const int *off, const int *cnt,
                              const float4 *ch, const int *flag, const int *rank, const long long *childBase,
                              const int *cell, const int *cc, int cellNext, int *nextRefs, int *nextOff,
                              int *nextCnt, float4 *nextCh, int *nextCell, DCell *cells, size_t cellBase) {
  int k = blockIdx.x;
  if (!flag[k]) return;
  float4 c = ch[k];
  float h = c.w * .5f;
  int rk = rank[k];
  __shared__ long long start[8];
  if (threadIdx.x == 0) {
    long long o = childBase[k];
    for (int j = 0; j < 8; j++) {
      start[j] = o;
      o += cc[8 * (size_t)k + j];
    }
  }
  __syncthreads();
  if (threadIdx.x < 8) {
    int j = threadIdx.x;
    size_t idx = 8 * (size_t)rk + j;
    float mx = c.x + ((j & 1) ? h : -h), my = c.y + ((j & 2) ? h : -h), mz = c.z + ((j & 4) ? h : -h);
    nextOff[idx] = int(start[j]);
    nextCnt[idx] = cc[8 * (size_t)k + j];
    nextCh[idx] = make_float4(mx, my, mz, h);
    nextCell[idx] = cellNext + 8 * rk + j;
    if (cells) {
      DCell &d = cells[cellBase + cellNext + 8 * (size_t)rk + j];
      d.center = {mx, my, mz};
      d.halfSize = h;
      d.first = -1;
      d.offset = 0;
      d.count = 0;
    }
  }
  if (threadIdx.x == 0 && cells) cells[cellBase + cell[k]].first = int(cellBase + cellNext + 8 * (size_t)rk);
  typedef cub::BlockScan<int, TB> Scan;
  __shared__ typename Scan::TempStorage tmp;
  int n = cnt[k];
  const int *r = refs + off[k];
  long long run[8];
  for (int j = 0; j < 8; j++) run[j] = 0;
  for (int base = 0; base < n; base += TB) {
    int i = base + threadIdx.x, id = 0;
    bool in = i < n;
    F rr{0, 0, 0}, bc{0, 0, 0};
    if (in) {
      id = r[i];
      const DBall &b = balls[id];
      rr = ballBounds(b);
      bc = b.center;
    }
    for (int j = 0; j < 8; j++) {
      int keep = 0;
      if (in) {
        float qx = bc.x - (c.x + ((j & 1) ? h : -h));
        float qy = bc.y - (c.y + ((j & 2) ? h : -h));
        float qz = bc.z - (c.z + ((j & 4) ? h : -h));
        keep = !(fabsf(qx) > h + rr.x || fabsf(qy) > h + rr.y || fabsf(qz) > h + rr.z);
      }
      int pos, tot;
      Scan(tmp).ExclusiveSum(keep, pos, tot);
      if (keep) nextRefs[start[j] + run[j] + pos] = id;
      run[j] += tot;
      __syncthreads();
    }
  }
}

struct Stats {
  size_t cells = 0, pool = 0;
};

// One field. With write=false only the totals are computed.
void buildField(const DCell &spec, const DBall *allBalls, DCell *cells, int *pool, size_t cellBase,
                size_t poolBase, size_t nFields, Stats &st, bool write) {
  const int n = spec.count, maxDepth = spec.first;
  const DBall *balls = allBalls + spec.offset;
  size_t N = 1;
  int *refs = dalloc<int>(n), *off = dalloc<int>(1), *cnt = dalloc<int>(1), *cell = dalloc<int>(1);
  float4 *ch = dalloc<float4>(1);
  thrust::sequence(thrust::device, refs, refs + n);
  {
    int z = 0;
    float4 root = make_float4(spec.center.x, spec.center.y, spec.center.z, spec.halfSize);
    ck(cudaMemcpy(off, &z, 4, cudaMemcpyHostToDevice));
    ck(cudaMemcpy(cnt, &n, 4, cudaMemcpyHostToDevice));
    ck(cudaMemcpy(cell, &z, 4, cudaMemcpyHostToDevice));
    ck(cudaMemcpy(ch, &root, sizeof(root), cudaMemcpyHostToDevice));
    if (write) {
      DCell d{spec.center, spec.halfSize, -1, 0, 0};
      ck(cudaMemcpy(cells + cellBase, &d, sizeof(d), cudaMemcpyHostToDevice));
    }
  }
  st.cells = 1;
  st.pool = 0;
  long long cellNext = 1;
  for (int depth = 0;; depth++) {
    int *cc = dalloc<int>(8 * N), *flag = dalloc<int>(N), *rank = dalloc<int>(N);
    long long *childRefs = dalloc<long long>(N), *childBase = dalloc<long long>(N);
    countKernel<<<N, TB>>>(balls, refs, off, cnt, ch, depth, maxDepth, cc);
    ck(cudaGetLastError());
    decideKernel<<<(N + 255) / 256, 256>>>(cnt, ch, cc, depth, maxDepth, N, flag, childRefs);
    ck(cudaGetLastError());
    thrust::exclusive_scan(thrust::device, flag, flag + N, rank);
    thrust::exclusive_scan(thrust::device, childRefs, childRefs + N, childBase);
    size_t S = size_t(hget(rank, N - 1)) + hget(flag, N - 1);
    long long nextTotal = hget(childBase, N - 1) + hget(childRefs, N - 1);
    if (nextTotal > INT_MAX || cellNext + 8 * (long long)S > INT_MAX)
      throw runtime_error("GPU octree index overflow");

    // Leaves of this level.
    int *leafCnt = dalloc<int>(N);
    long long *leafOff = dalloc<long long>(N);
    leafCountKernel<<<N, TB>>>(balls, refs, off, cnt, ch, flag, leafCnt);
    ck(cudaGetLastError());
    thrust::exclusive_scan(thrust::device, leafCnt, leafCnt + N, leafOff, 0LL);
    long long leaves = hget(leafOff, N - 1) + hget(leafCnt, N - 1);
    if (write) {
      leafWriteKernel<<<N, TB>>>(balls, refs, off, cnt, ch, flag, cell, leafOff, leafCnt,
                                 (long long)(poolBase + st.pool), (long long)nFields, int(spec.offset), pool,
                                 cells, cellBase);
      ck(cudaGetLastError());
    }
    st.pool += leaves;
    cudaFree(leafCnt);
    cudaFree(leafOff);
    cudaFree(childRefs);

    if (S == 0) {
      for (void *p : {(void *)cc, (void *)flag, (void *)rank, (void *)childBase}) cudaFree(p);
      break;
    }
    int *nextRefs = dalloc<int>(nextTotal), *nextOff = dalloc<int>(8 * S), *nextCnt = dalloc<int>(8 * S),
        *nextCell = dalloc<int>(8 * S);
    float4 *nextCh = dalloc<float4>(8 * S);
    scatterKernel<<<N, TB>>>(balls, refs, off, cnt, ch, flag, rank, childBase, cell, cc, int(cellNext),
                             nextRefs, nextOff, nextCnt, nextCh, nextCell, write ? cells : nullptr, cellBase);
    ck(cudaGetLastError());
    ck(cudaDeviceSynchronize());
    for (void *p : {(void *)cc, (void *)flag, (void *)rank, (void *)childBase, (void *)refs, (void *)off,
                    (void *)cnt, (void *)cell, (void *)ch})
      cudaFree(p);
    refs = nextRefs; off = nextOff; cnt = nextCnt; cell = nextCell; ch = nextCh;
    cellNext += 8 * (long long)S;
    st.cells += 8 * S;
    N = 8 * S;
  }
  for (void *p : {(void *)refs, (void *)off, (void *)cnt, (void *)cell, (void *)ch}) cudaFree(p);
}

// specs: {root center, root half, maxDepth, first ball, ball count} per field.
void build(const DBall *balls, const vector<DCell> &specs, DCell *&cellsOut, int *&idsOut) {
  auto t0 = chrono::steady_clock::now();
  vector<Stats> stats(specs.size());
  size_t cells = 0, pool = 0;
  for (size_t f = 0; f < specs.size(); f++) {
    buildField(specs[f], balls, nullptr, nullptr, 0, 0, specs.size(), stats[f], false);
    cells += stats[f].cells;
    pool += stats[f].pool;
  }
  if (cells + specs.size() > INT_MAX || pool + specs.size() > INT_MAX) throw runtime_error("GPU tree index overflow");
  ck(cudaDeviceSynchronize());
  auto t1 = chrono::steady_clock::now();
  size_t freeB, totalB;
  ck(cudaMemGetInfo(&freeB, &totalB));
  size_t need = cells * sizeof(DCell) + (pool + specs.size()) * sizeof(int);
  if (freeB < need + (size_t(1) << 30)) throw runtime_error("CUDA reserve: insufficient free VRAM for the octree");
  cellsOut = dalloc<DCell>(cells);
  idsOut = dalloc<int>(pool + specs.size());
  vector<int> prefix(specs.size());
  size_t cb = 0, pb = 0;
  for (size_t f = 0; f < specs.size(); f++) {
    prefix[f] = int(cb);
    Stats again;
    buildField(specs[f], balls, cellsOut, idsOut + specs.size(), cb, pb, specs.size(), again, true);
    cb += stats[f].cells;
    pb += stats[f].pool;
  }
  ck(cudaMemcpy(idsOut, prefix.data(), prefix.size() * sizeof(int), cudaMemcpyHostToDevice));
  ck(cudaDeviceSynchronize());
  auto t2 = chrono::steady_clock::now();
  cerr << "GPU octree " << cells << " cells, " << pool << " refs, "
       << chrono::duration<double>(t2 - t0).count() << " s (count "
       << chrono::duration<double>(t1 - t0).count() << ", fill " << chrono::duration<double>(t2 - t1).count()
       << "; " << need << " tree bytes)\n";
}
}  // namespace gputree
