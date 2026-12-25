// Reads the shared parts and their placements. Used by render.cpp with ALAYA_INSTANCES.
#include "tree_host.hpp"
namespace instancehost {
struct Copies {
  vector<Part> part;
  vector<Instance> list;
  vector<Bounds> nodes;
  vector<const void *> trees;   // fastcpu trees of the parts
};
inline void append(vector<Bounds> &all, vector<Bounds> more, size_t items) {
  const int base = int(all.size());
  for (Bounds &b : more) {
    b.first += int(items);
    b.last += int(items);
    if (b.l >= 0) b.l += base, b.r += base;
    all.push_back(b);
  }
}
inline treehost::Box boxOf(const Primitive &t) {
  treehost::Box b;
  for (const F v : {t.a, t.a + t.e, t.a + t.f}) b.add(v, v);
  return b;
}
inline treehost::Box boxOf(const Instance &q, const treehost::Box &part) {
  treehost::Box b;
  for (int i = 0; i < 8; i++) {
    const F v = turn(q, {i & 1 ? part.hi.x : part.lo.x, i & 2 ? part.hi.y : part.lo.y, i & 4 ? part.hi.z : part.lo.z}) * q.scale + q.offset;
    b.add(v, v);
  }
  const float pad = 1e-6f * (fabsf(b.lo.x) + fabsf(b.lo.y) + fabsf(b.lo.z) + fabsf(b.hi.x) + fabsf(b.hi.y) + fabsf(b.hi.z));
  return {b.lo - F{pad, pad, pad}, b.hi + F{pad, pad, pad}};
}
// The file of compile_graph(): rows of the rotation, offset, scale, material or -1, part.
inline void place(Copies &c, const char *path, const vector<treehost::Box> &box) {
  struct Record { F x, y, z, offset; float scale; int material, part; };
  static_assert(sizeof(Record) == 60, "placement layout");
  ifstream f(path, ios::binary | ios::ate);
  if (!f || f.tellg() <= 0 || f.tellg() % 60) throw runtime_error("placements");
  vector<Record> record(size_t(f.tellg()) / 60);
  if (record.size() > 60000000u) throw runtime_error("too many instances");
  f.seekg(0);
  if (!f.read(reinterpret_cast<char *>(record.data()), record.size() * 60)) throw runtime_error("placements");
  vector<Instance> list;
  vector<treehost::Item> item;
  for (const Record &r : record) {
    const Part &p = c.part.at(r.part);
    if (!p.tris && !p.hairs && !p.balls) continue;
    list.push_back({r.x, r.y, r.z, r.offset, r.scale, p.tris ? p.triRoot : -1, p.hairs ? p.hairRoot : -1, p.balls ? p.ballRoot : -1, p.tri, p.hair, p.ball, r.material, r.part});
    treehost::Item q;
    q.box = boxOf(list.back(), box[r.part]);
    q.mid = (q.box.lo + q.box.hi) * .5f;
    q.id = int(item.size());
    item.push_back(q);
  }
  if (list.empty()) throw runtime_error("the shared parts are empty");
  c.nodes = treehost::build(item, 1);
  for (const treehost::Item &q : item) c.list.push_back(list[q.id]);
}
}
