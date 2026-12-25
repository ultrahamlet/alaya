#include "geometry.hpp"
// x86-64 CPU renderers use the 8-wide BVH of fastcpu.hpp for triangle intersection
// (ALAYA_FAST_ISECT). The plain triangle pipeline also gets the wavefront integrator
// (ALAYA_FAST_WAVE, decided after path.h, as field.inc can add ALAYA_GRAPH and friends).
// ALAYA_NO_FAST (build) or ALAYA_SCALAR=1 (run) selects the scalar renderer.
#if defined(__x86_64__) && !defined(GPU) && !defined(ALAYA_DEVICE) && !defined(ALAYA_CLOUDS) && \
    !defined(ALAYA_NO_FAST)
#define ALAYA_FAST_ISECT
#endif
#include <atomic>
#include <cstdint>
#include <unordered_map>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <thread>
double axis(V a, int i) { return i == 0 ? a.x : i == 1 ? a.y : a.z; }
struct Tri {
  V a, e, f, center;
  int mat;
  int ia, ib, ic;      // source vertex indices (for smooth normals)
  V na, nb, nc;        // corner normals (face normal when flat-shaded)
};
bool g_smooth = false;
bool g_fast = false;   // decided in main; the scalar BVH is not built when set
#ifdef ALAYA_RT
const bool g_rt = true;    // OptiX builds its own trees
#else
const bool g_rt = false;
#endif
vector<Tri> tris;
struct Node {
  double lo[3] = {1e20, 1e20, 1e20}, hi[3] = {-1e20, -1e20, -1e20};
  int start, end, left = -1, right = -1;
  void add(V v) {
    for (int i = 0; i < 3; i++) {
      lo[i] = min(lo[i], axis(v, i));
      hi[i] = max(hi[i], axis(v, i));
    }
  }
};
vector<Node> nodes;
int build(int start, int end) {
  Node b;
  b.start = start;
  b.end = end;
  for (int j = start; j < end; j++) {
    auto &t = tris[j];
    b.add(t.a);
    b.add(t.a + t.e);
    b.add(t.a + t.f);
  }
  int k = nodes.size();
  nodes.push_back(b);
  if (end - start > 6) {
    int d = 0;
    for (int i = 1; i < 3; i++)
      if (b.hi[i] - b.lo[i] > b.hi[d] - b.lo[d])
        d = i;
    int mid = (start + end) / 2;
    nth_element(tris.begin() + start, tris.begin() + mid, tris.begin() + end,
                [d](const Tri &a, const Tri &b) {
                  return axis(a.center, d) < axis(b.center, d);
                });
    nodes[k].left = build(start, mid);
    nodes[k].right = build(mid, end);
  }
  return k;
}
void load(string path,bool defer=false) {
  ifstream f(path);
  vector<V> vs;
  string line;
  int m = 3;
  while (getline(f, line)) {
    istringstream s(line);
    string op;
    s >> op;
    if (op == "o") {
      string name;
      s >> name;
      if (name.size() > 1 && name[0] == 'm' && isdigit(name[1]))
        m = stoi(name.substr(1));
      if (m < 0 || m >= 10)
        throw runtime_error("material");
    }
    if (op == "v") {
      V v;
      if (!(s >> v.x >> v.y >> v.z))
        throw runtime_error("vertex");
      vs.push_back(v);
    }
    if (op == "sm")
      g_smooth = true;
    if (op == "f") {
      vector<V> poly;
      vector<int> idx;
      string w;
      while (s >> w && w[0] != '#') {
        int i = stoi(w);
        int r = i < 0 ? int(vs.size()) + i : i - 1;
        idx.push_back(r);
        poly.push_back(vs.at(r));
      }
      for (size_t i = 2; i < poly.size(); i++) {
        V a = poly[0], b = poly[i - 1], c = poly[i], n = (b - a).cross(c - a);
        if (n.dot(n) > 1e-22) {
          V fn = n.unit();
          tris.push_back({a, b - a, c - a, (a + b + c) * (1. / 3), m,
                          idx[0], idx[i - 1], idx[i], fn, fn, fn});
        }
      }
    }
  }
  if (tris.empty())
    throw runtime_error("empty mesh");
  if (g_smooth) {
    // 1) unify winding per connected shell (BFS) so mixed face orientation
    //    cannot poison normal averaging; global sign is irrelevant because
    //    shading flips normals toward the ray anyway.
    vector<V> fn(tris.size());
    for (size_t t = 0; t < tris.size(); t++)
      fn[t] = tris[t].e.cross(tris[t].f).unit();
    auto ekey = [](int x, int y) {
      return (long long)(x < y ? x : y) << 32 | (unsigned)(x < y ? y : x);
    };
    unordered_map<long long, vector<pair<int, int>>> eadj;
    for (size_t t = 0; t < tris.size(); t++) {
      int c[3] = {tris[t].ia, tris[t].ib, tris[t].ic};
      for (int k = 0; k < 3; k++) {
        int x = c[k], y = c[(k + 1) % 3];
        eadj[ekey(x, y)].push_back({int(t), x < y ? 1 : -1});
      }
    }
    vector<signed char> sgn(tris.size(), 1), done(tris.size(), 0);
    vector<int> q;
    for (size_t t0 = 0; t0 < tris.size(); t0++) {
      if (done[t0])
        continue;
      done[t0] = 1;
      q.push_back(int(t0));
      while (!q.empty()) {
        int t = q.back();
        q.pop_back();
        int c[3] = {tris[t].ia, tris[t].ib, tris[t].ic};
        for (int k = 0; k < 3; k++) {
          int x = c[k], y = c[(k + 1) % 3];
          int d1 = x < y ? 1 : -1;
          for (auto &pr : eadj[ekey(x, y)]) {
            int t2 = pr.first;
            if (done[t2])
              continue;
            done[t2] = 1;
            sgn[t2] = (signed char)(-d1 * pr.second * sgn[t]);
            q.push_back(t2);
          }
        }
      }
    }
    for (size_t t = 0; t < tris.size(); t++)
      if (sgn[t] < 0)
        fn[t] = fn[t] * (-1.0);
    // 2) crease-aware vertex normals: merge faces within 70 deg
    unordered_map<int, vector<int>> adj;
    for (size_t t = 0; t < tris.size(); t++) {
      adj[tris[t].ia].push_back(int(t));
      adj[tris[t].ib].push_back(int(t));
      adj[tris[t].ic].push_back(int(t));
    }
    for (size_t t = 0; t < tris.size(); t++) {
      int corner[3] = {tris[t].ia, tris[t].ib, tris[t].ic};
      V *dst[3] = {&tris[t].na, &tris[t].nb, &tris[t].nc};
      for (int k = 0; k < 3; k++) {
        V s{0, 0, 0};
        int cnt = 0;
        for (int g : adj[corner[k]])
          if (fn[g].dot(fn[t]) >= 0.342) {   // cos(70 deg)
            s = s + fn[g];
            cnt++;
          }
        *dst[k] = cnt ? s.unit() : fn[t];
      }
    }
  }
  if(defer) return;
  if (!g_fast && !g_rt) build(0, tris.size());
  cerr << tris.size() << " triangles\n";
}
#include "path.h"
#ifdef ALAYA_FAST_ISECT
#if !defined(ALAYA_SDF) && !defined(ALAYA_GRAPH) && !defined(D_GRAPH) && !defined(ALAYA_LISP) && \
    !defined(ALAYA_VOLUMES) && !defined(ALAYA_APERTURE) && !defined(ALAYA_DISTORTION_A) && \
    !defined(ALAYA_WAVE_BATCH) && !defined(ALAYA_HEAT_HAZE) && !defined(ALAYA_MORE_GEOMETRY)
#define ALAYA_FAST_WAVE
#endif
#include "fastcpu.hpp"
#endif
#ifdef ALAYA_HAIR
#include "hair_host.hpp"
#endif
#ifdef ALAYA_SPHERES
#include "sphere_host.hpp"
#endif
#ifdef ALAYA_INSTANCES
#include "instance_host.hpp"
#endif
#include <chrono>
#if defined(__APPLE__) || defined(__linux__)
#include <sys/resource.h>
#endif
F narrow(V a) { return {float(a.x), float(a.y), float(a.z)}; }
#ifdef GPU
void gpuRun(const vector<Primitive> &, const vector<Bounds> &, Camera,
            vector<F> &,const vector<DBall>&,const vector<DCell>&,const vector<int>&
#ifdef ALAYA_CLOUDS
            ,const vector<float>&,const vector<float>&
#endif
#ifdef ALAYA_METAL_CLOUD
            ,F
#ifndef ALAYA_MV_GPU
            ,const vector<F>&,int
#endif
#endif
#ifdef ALAYA_MV_GPU
            ,const vector<F>&,const vector<F>&,const vector<VolumeLayer>&,const vector<VolumeLight>&,const vector<float>&,F
#endif
#ifdef ALAYA_HAIR
            ,const vector<HairSegment>&,const vector<Bounds>&
#endif
#ifdef ALAYA_SPHERES
            ,const vector<Sphere>&,const vector<Bounds>&
#endif
#ifdef ALAYA_INSTANCES
            ,const vector<Part>&,const vector<Instance>&,const vector<Bounds>&
#endif
            );
static_assert(sizeof(DBall)==80 && sizeof(DCell)==28,"GPU tree layout");
#endif
int main(int argc, char **argv) try {
  if (argc < 3)
    throw runtime_error("need OBJ and output PPM");
#ifdef ALAYA_FAST_ISECT
  g_fast = __builtin_cpu_supports("avx2") && __builtin_cpu_supports("fma") &&
           !(getenv("ALAYA_SCALAR") && getenv("ALAYA_SCALAR")[0] == '1');
#endif
  auto arg = [&](int i, double def) { return argc > i ? stod(argv[i]) : def; };
  int H = arg(3, 800), W = 3 * H / 4, spp = arg(4, 16), depth = arg(9, 2);
#ifdef ALAYA_CLOUDS
  W = (H * 16 / 9) & ~1;
#endif
#ifdef ALAYA_LISP_CORE
  drl::load(getenv("DR_CORE"));
#endif
#ifdef ALAYA_ASPECT
  W = int(H * ALAYA_ASPECT + .5f);
#endif
  if (H < 32 || H > 4096 || spp < 1 || spp > 4096 || depth < 0 || depth > 12)
    throw runtime_error("settings");
#ifdef ALAYA_GRAPH
#ifdef ALAYA_INSTANCES
  // The last arguments are the shared meshes, the shared files of curves and spheres, and the placements.
#ifdef ALAYA_HAIR
  argc-=int(partHair.size());
#endif
#ifdef ALAYA_SPHERES
  argc-=int(partSpheres.size());
#endif
  argc-=int(partMeshes.size())+1;
  char **partFiles=argv+argc;
#endif
#ifdef ALAYA_HAIR
  const size_t hairFiles=hairPlacements.size();
#else
  const size_t hairFiles=0;
#endif
#ifdef ALAYA_SPHERES
  const size_t sphereFiles=spherePlacements.size();
#else
  const size_t sphereFiles=0;
#endif
#ifdef ALAYA_BULKS
  if(size_t(argc)!=13+placements.size()+ALAYA_BULKS+hairFiles+sphereFiles) throw runtime_error("bulk arguments");
  auto bulkStart=chrono::steady_clock::now();
  loadBulkFiles(argv+13+placements.size());
#else
  if(size_t(argc)!=13+placements.size()+hairFiles+sphereFiles) throw runtime_error("mesh arguments");
#endif
#ifdef ALAYA_CUDA_TREE
  // The packed argument format requires every field to use the same builder.
  const bool deviceTrees=!blobFields.empty() &&
    all_of(blobFields.begin(),blobFields.end(),[](const BlobField &f){return f.deferred;});
  if(!deviceTrees)
    for(auto &f:blobFields) if(f.deferred) f.buildHost();
#endif
#ifdef ALAYA_BULKS
  if(getenv("ALAYA_BENCH")){
    double total=chrono::duration<double>(chrono::steady_clock::now()-bulkStart).count();
    double tree=0;
    size_t n=0,nodes=0,refs=0,bytes=0;
    for(size_t i=blobFields.size()-ALAYA_BULKS;i<blobFields.size();++i){
      const auto &f=blobFields[i];
      n+=f.balls.size(); nodes+=f.cells.size(); refs+=f.pool.size();
      tree+=f.buildSeconds;
      bytes+=f.cells.capacity()*sizeof(BlobCell)+f.pool.capacity()*sizeof(int);
    }
    cerr<<"BENCH "<<n<<" "<<nodes<<" "<<refs<<" "<<bytes<<" "<<total-tree<<" "<<tree<<"\n";
  }
#endif
  vector<Tri> combined;
  auto place=[&](const char *path,const Placement &tr){
    g_smooth=false;
    tris.clear();
    load(path,true);
    auto rotate=[&](V p){
      F f=tr.rotate(narrow(p));
      return V{f.x,f.y,f.z};
    };
    V offset{tr.offset.x,tr.offset.y,tr.offset.z};
    for(auto &a:tris){
      a.a=rotate(a.a)*tr.scale+offset;
      a.e=rotate(a.e)*tr.scale;
      a.f=rotate(a.f)*tr.scale;
      a.center=rotate(a.center)*tr.scale+offset;
      a.na=rotate(a.na); a.nb=rotate(a.nb); a.nc=rotate(a.nc);
      if(tr.material>=0) a.mat=12+tr.material;
      combined.push_back(a);
    }
  };
  for(size_t i=0;i<placements.size();++i) place(argv[13+i],placements[i]);
  tris.swap(combined);
  vector<Tri>().swap(combined);
  g_smooth=true;
  if(!tris.empty() && !g_fast && !g_rt) build(0,tris.size());
#else
#ifdef ALAYA_SDF
  if(string(argv[1])!="-")
#endif
    load(argv[1]);
#endif
  vector<Primitive> t;
  vector<Bounds> b;
  auto shrink = [](const Tri &a) {
    return Primitive{narrow(a.a), narrow(a.e), narrow(a.f), a.mat, narrow(a.na), narrow(a.nb), narrow(a.nc)};
  };
  for (auto &a : tris) t.push_back(shrink(a));
  for (auto &a : nodes)
    b.push_back({narrow({a.lo[0], a.lo[1], a.lo[2]}),
                 narrow({a.hi[0], a.hi[1], a.hi[2]}), a.start, a.end, a.left,
                 a.right});
  tris.clear();
  nodes.clear();
  double yaw = arg(5, 24) * .017453293, el = arg(6, 10) * .017453293,
         span = arg(8, 39);
  V front = {sin(yaw) * cos(el), cos(yaw) * cos(el), sin(el)},
    right = Z.cross(front).unit(), up = front.cross(right);
  Camera cam = {narrow(Z * arg(7, 15.7) + front * (span * 2.2)),
                narrow(right),
                narrow(up),
                narrow(front),
                W,
                H,
                spp,
                depth,
                float(span),
                float(arg(10, -51) * .017453293),
                float(arg(11, 1)),
                g_smooth ? 1 : 0};
#ifdef ALAYA_GRAPH
  cam.eye=eyeG;
  cam.front=norm(eyeG-aimG);
  F horizontal=norm(cp(upG,cam.front));
  cam.right=horizontal*lensScale;
  cam.up=cp(cam.front,horizontal)*lensScale;
#endif
  vector<F> rgb(W * H);
#ifdef ALAYA_FAST_ISECT
  fastcpu::Bvh *wide = nullptr;
  if (g_fast && !t.empty()) {
    wide = fastcpu::buildBvh(t.data(), int(t.size()), workerCount());
    cerr << wide->seconds << " seconds BVH build, " << wide->nodes.size() << " wide nodes\n";
  }
#endif
#ifdef ALAYA_HAIR
  auto hairStart = chrono::steady_clock::now();
  vector<HairSegment> hair;
  for (size_t i = 0; i < hairFiles; ++i)
    hairhost::load(argv[argc - sphereFiles - hairFiles + i], hairPlacements[i], hairShape[i].x, hairShape[i].y, hair);
  vector<Bounds> hairNodes;
#ifdef ALAYA_INSTANCES
  if (!hairFiles) hairNodes.push_back({{-1, -1, -1}, {1, 1, 1}, 0, 0, -1, -1});   // all fibres are in shared parts
  else
#endif
  if (hair.empty()) throw runtime_error("the .hair files have no segments");
  else if (!g_rt) hairNodes = hairhost::build(hair);
  cerr << hair.size() << " hair segments, "
       << chrono::duration<double>(chrono::steady_clock::now() - hairStart).count() << " seconds load and BVH build\n";
#endif
#ifdef ALAYA_SPHERES
  auto sphereStart = chrono::steady_clock::now();
  vector<Sphere> spheres;
  for (size_t i = 0; i < sphereFiles; ++i)
    spherehost::load(argv[argc - sphereFiles + i], spherePlacements[i], sphereShape[i].width, sphereShape[i].radius, spheres);
  vector<Bounds> sphereNodes;
#ifdef ALAYA_INSTANCES
  if (!sphereFiles) sphereNodes.push_back({{-1, -1, -1}, {1, 1, 1}, 0, 0, -1, -1});   // all spheres are in shared parts
  else
#endif
  if (spheres.empty()) throw runtime_error("the files of (spheres ...) have no spheres");
  else if (!g_rt) sphereNodes = spherehost::build(spheres);
  cerr << spheres.size() << " spheres, "
       << chrono::duration<double>(chrono::steady_clock::now() - sphereStart).count() << " seconds load and BVH build\n";
#endif
#ifdef ALAYA_INSTANCES
  auto partStart = chrono::steady_clock::now();
  instancehost::Copies copies;
  size_t partFileCount = partMeshes.size();
#ifdef ALAYA_HAIR
  partFileCount += partHair.size();
#endif
#ifdef ALAYA_SPHERES
  partFileCount += partSpheres.size();
#endif
  if (b.empty() && !g_fast && !g_rt) b.push_back({{-1, -1, -1}, {1, 1, 1}, 0, 0, -1, -1});   // node 0 is world geometry
  vector<treehost::Box> partBox(partCount);
  for (int p = 0; p < partCount; p++) {
    Part q = {int(t.size()), 0, 0, 0, 0, 0, int(b.size()), 0, 0};
    vector<Primitive> own;
    for (size_t i = 0; i < partMeshes.size(); i++)
      if (partMeshOwner[i] == p) {
        combined.clear();
        place(partFiles[i], partMeshes[i]);
        for (const Tri &a : combined) own.push_back(shrink(a));
      }
    vector<treehost::Item> item(own.size());
    for (size_t i = 0; i < own.size(); i++) {
      item[i].box = instancehost::boxOf(own[i]);
      item[i].mid = (item[i].box.lo + item[i].box.hi) * .5f;
      item[i].id = int(i);
      partBox[p].add(item[i].box.lo, item[i].box.hi);
    }
    if (g_fast) {
#ifdef ALAYA_FAST_ISECT
      copies.trees.push_back(own.empty() ? nullptr : fastcpu::buildBvh(own.data(), int(own.size()), workerCount()));
#endif
    } else if (!g_rt && !own.empty()) {
      instancehost::append(b, treehost::build(item, 4), t.size());
      vector<Primitive> sorted;
      for (const auto &i : item) sorted.push_back(own[i.id]);
      own.swap(sorted);
    }
    q.tris = int(own.size());
    t.insert(t.end(), own.begin(), own.end());
#ifdef ALAYA_HAIR
    vector<HairSegment> fibres;
    for (size_t i = 0; i < partHair.size(); i++)
      if (partHairOwner[i] == p) hairhost::load(partFiles[partMeshes.size() + i], partHair[i], partHairShape[i].x, partHairShape[i].y, fibres);
    for (const HairSegment &s : fibres) {
      const F ra = {s.ra, s.ra, s.ra}, rb = {s.rb, s.rb, s.rb};
      partBox[p].add(s.a - ra, s.a + ra);
      partBox[p].add(s.b - rb, s.b + rb);
    }
    q.hair = int(hair.size());
    q.hairs = int(fibres.size());
    q.hairRoot = int(hairNodes.size());
    if (!g_rt && !fibres.empty()) instancehost::append(hairNodes, hairhost::build(fibres), hair.size());
    hair.insert(hair.end(), fibres.begin(), fibres.end());
#endif
#ifdef ALAYA_SPHERES
    vector<Sphere> balls;
    for (size_t i = 0; i < partSpheres.size(); i++)
      if (partSphereOwner[i] == p) spherehost::load(partFiles[partFileCount - partSpheres.size() + i], partSpheres[i], partSphereShape[i].width, partSphereShape[i].radius, balls);
    for (const Sphere &s : balls) {
      const treehost::Box box = spherehost::boxOf(s);
      partBox[p].add(box.lo, box.hi);
    }
    q.ball = int(spheres.size());
    q.balls = int(balls.size());
    q.ballRoot = int(sphereNodes.size());
    if (!g_rt && !balls.empty()) instancehost::append(sphereNodes, spherehost::build(balls), spheres.size());
    spheres.insert(spheres.end(), balls.begin(), balls.end());
#endif
    copies.part.push_back(q);
  }
  if (t.size() > 2147483647u || b.size() > 2147483647u) throw runtime_error("too many triangles");
  vector<Tri>().swap(tris);
  vector<Tri>().swap(combined);
  instancehost::place(copies, partFiles[partFileCount], partBox);
  cerr << copies.list.size() << " copies of " << partCount << " shared parts, " << t.size() << " triangles in memory, "
       << chrono::duration<double>(chrono::steady_clock::now() - partStart).count() << " seconds load and BVH build\n";
#endif
  auto start = chrono::steady_clock::now();
#if defined(ALAYA_FAST_ISECT) && defined(ALAYA_VOLUMES)
  bakeVolumes(workerCount());
#endif
#ifdef ALAYA_CLOUDS
  cloud::bake(Scene{t.data(),b.empty()?nullptr:b.data()});
  auto baked = chrono::steady_clock::now();
  cerr << "Cloud density and sunlight cache baked\n";
  cerr << chrono::duration<double>(baked - start).count() << " seconds volume bake\n";
#endif
#ifdef GPU
  // Empty BVH leaf for scenes made entirely of implicit surfaces.
  if(b.empty() && !g_rt){
    b.push_back({{-1,-1,-1},{1,1,1},0,0,-1,-1});
    t.push_back({});
  }
  vector<DBall> balls;
  vector<DCell> cells;
  vector<int> ids;
#ifdef ALAYA_GRAPH
  // Prefix of the index buffer maps field ordinals to octree roots.
#ifdef ALAYA_CUDA_TREE
  if(!deviceTrees)
#endif
  ids.resize(blobFields.size());
  size_t field=0;
  for(const auto &f:blobFields){
#ifdef ALAYA_CUDA_TREE
    if(deviceTrees){
      if(f.balls.size()+balls.size()>2147483647u) throw runtime_error("GPU tree index overflow");
      cells.push_back({f.cells[0].center,f.cells[0].half,f.maxDepth,int(balls.size()),int(f.balls.size())});
      for(const auto &v:f.balls)
        balls.push_back({v.center,v.radii,v.exponent,v.weight,v.axisX,v.axisY,v.axisZ,int(v.rotated)});
      continue;
    }
#endif
    if(f.cells.size()+cells.size()>2147483647u || f.pool.size()+ids.size()>2147483647u ||
       f.balls.size()+balls.size()>2147483647u) throw runtime_error("GPU tree index overflow");
    int base=int(cells.size()),offset=int(ids.size()),start=int(balls.size());
    ids[field++]=base;
    for(const auto &node:f.cells)
      cells.push_back({node.center,node.half,node.first<0?-1:node.first+base,
                       int(node.offset)+offset,node.count});
    for(int id:f.pool) ids.push_back(start+id);
    for(const auto &v:f.balls)
      balls.push_back({v.center,v.radii,v.exponent,v.weight,v.axisX,v.axisY,v.axisZ,int(v.rotated)});
  }
#ifdef ALAYA_CUDA_TREE
  if(deviceTrees) for(auto &f:blobFields) vector<Ball>().swap(f.balls);
#endif
#endif
  if(balls.empty()){balls.push_back({});cells.push_back({});ids.push_back(0);}
#ifdef ALAYA_MV_GPU
  const auto packed = cloud::packVolumes();
#endif
  gpuRun(t,b,cam,rgb,balls,cells,ids
#ifdef ALAYA_MV_GPU
         ,packed.density,packed.sunlight,F{1,1,1},packed.emission,packed.scatter,packed.layers,
         cloud::emissionLightsOrEmpty(),packed.haze,cloud::heatShiftOrZero()
#else
#ifdef ALAYA_CLOUDS
         ,cloud::density,cloud::sunlight
#endif
#ifdef ALAYA_METAL_CLOUD
         ,cloud::bakedTint()
#ifdef ALAYA_DR_VOLUME
         ,cloud::emission.empty() ? vector<F>{F{0,0,0}} : cloud::emission,int(!cloud::emission.empty())
#else
         ,vector<F>{F{0,0,0}},0
#endif
#endif
#endif
#ifdef ALAYA_HAIR
         ,hair,hairNodes
#endif
#ifdef ALAYA_SPHERES
         ,spheres,sphereNodes
#endif
#ifdef ALAYA_INSTANCES
         ,copies.part,copies.list,copies.nodes
#endif
         );
#ifdef ALAYA_WAVE_BATCH
  return 0; // batch writer commits each completed frame separately
#endif
#else
  atomic<int> row{0};
  vector<thread> pool;
#ifdef ALAYA_FAST_ISECT
  // A tile is a few neighbouring pixels of one row, about 64 paths together.
#ifdef ALAYA_FAST_WAVE
  const int tile = max(1, 64 / spp);
#else
  const int tile = max(W, 1);
#endif
  const int tilesPerRow = (W + tile - 1) / tile;
  auto worker = [&]() {
    Scene sc{t.data(), b.empty() ? nullptr : b.data()};
    sc.fast = wide;
#ifdef ALAYA_HAIR
    sc.hair = hair.data();
    sc.hairNodes = hairNodes.data();
#endif
#ifdef ALAYA_SPHERES
    sc.spheres = spheres.data();
    sc.sphereNodes = sphereNodes.data();
#endif
#ifdef ALAYA_INSTANCES
    sc.inst = copies.list.data();
    sc.instNodes = copies.nodes.data();
#ifdef ALAYA_FAST_ISECT
    sc.partTrees = g_fast ? copies.trees.data() : nullptr;
#endif
#endif
    for (;;) {
      int u = row++;
      if (u >= H * tilesPerRow)
        return;
      int y = u / tilesPerRow, x0 = u % tilesPerRow * tile, np = min(tile, W - x0);
#ifdef ALAYA_FAST_WAVE
      if (wide) {
        fastcpu::renderTile(sc, cam, y * W + x0, np, &rgb[y * W + x0]);
        continue;
      }
#endif
      for (int j = y * W + x0; j < y * W + x0 + np; j++)
        rgb[j] = renderPixel(sc, cam, j, 0, spp);
    }
  };
#else
  auto worker = [&]() {
    Scene sc{t.data(), b.empty() ? nullptr : b.data()};
#ifdef ALAYA_HAIR
    sc.hair = hair.data();
    sc.hairNodes = hairNodes.data();
#endif
#ifdef ALAYA_SPHERES
    sc.spheres = spheres.data();
    sc.sphereNodes = sphereNodes.data();
#endif
#ifdef ALAYA_INSTANCES
    sc.inst = copies.list.data();
    sc.instNodes = copies.nodes.data();
#endif
    for (;;) {
      int y = row++;
      if (y >= H)
        return;
      for (int j = y * W; j < (y + 1) * W; j++)
        rgb[j] = renderPixel(sc, cam, j, 0, spp);
    }
  };
#endif
  for (unsigned i = 0; i < workerCount(); i++)
    pool.emplace_back(worker);
  for (auto &th : pool)
    th.join();
#endif
#ifdef ALAYA_CLOUDS
  cerr << chrono::duration<double>(chrono::steady_clock::now() - baked).count()
       << " seconds render after bake\n";
#endif
  cerr << chrono::duration<double>(chrono::steady_clock::now() - start).count()
       << " seconds shading\n";
  ofstream f(argv[2], ios::binary);
  const string target = argv[2];
  if (target.size() > 4 && target.substr(target.size() - 4) == ".pfm") {
    // Linear picture for grade.cpp: little-endian floats, bottom row first.
    f << "PF\n" << W << " " << H << "\n-1.0\n";
    for (int y = H; y--;)
      for (int x = 0; x < W; x++) {
        const F p = rgb[y * W + x];
        const float v[3] = {p.x / spp, p.y / spp, p.z / spp};
        if (!isfinite(v[0]) || !isfinite(v[1]) || !isfinite(v[2]))
          throw runtime_error("nonfinite pixel");
        f.write(reinterpret_cast<const char *>(v), 12);
      }
    return !f.flush();
  }
  f << "P6\n" << W << " " << H << "\n255\n";
  for (auto pixel : rgb)
    for (float x : {pixel.x, pixel.y, pixel.z}) {
      if (!isfinite(x))
        throw runtime_error("nonfinite pixel");
      x = x / spp * arg(12, 1.05);
      x = x * (2.51f * x + .03f) / (x * (2.43f * x + .59f) + .14f);
      f.put((unsigned char)(255 * pow(sat(x), 1 / 2.2f) + .5f));
    }
#if defined(__APPLE__) || defined(__linux__)
  if(getenv("ALAYA_BENCH")){
    struct rusage usage{};
    if(getrusage(RUSAGE_SELF,&usage)==0){
      long long rss=usage.ru_maxrss;
#ifdef __linux__
      rss*=1024;
#endif
      cerr<<"RSS "<<rss<<"\n";
    }
  }
#endif
  return !f.flush();
} catch (const exception &e) {
  cerr << e.what() << "\n";
  return 2;
}
