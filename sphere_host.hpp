// Reads the files of (spheres ...) and builds the tree. Used by render.cpp with ALAYA_SPHERES.
#include "tree_host.hpp"
namespace spherehost {
// Little-endian float32 records: centre, then the radius when width is 4.
inline void load(const char *path, const Placement &tr, int width, float scale, vector<Sphere> &out) {
  ifstream f(path, ios::binary | ios::ate);
  const streamoff bytes = f ? streamoff(f.tellg()) : 0, stride = width * 4;
  if (bytes <= 0 || bytes % stride || bytes / stride > 200000000) throw runtime_error(string("need 1 to 200000000 whole records: ") + path);
  vector<float> v(size_t(bytes) / 4);
  f.seekg(0);
  if (!f.read(reinterpret_cast<char *>(v.data()), bytes)) throw runtime_error(string("cannot read ") + path);
  for (size_t i = 0; i < v.size(); i += width) {
    const Sphere q = {tr.rotate({v[i], v[i + 1], v[i + 2]}) * tr.scale + tr.offset, (width == 4 ? v[i + 3] : 1.f) * scale * tr.scale, tr.material};
    if (!isfinite(dp(q.c, q.c)) || !isfinite(q.r) || q.r < 0) throw runtime_error("nonfinite or negative value in the file of (spheres ...)");
    if (q.r > 0) out.push_back(q);
  }
}
inline treehost::Box boxOf(const Sphere &q) {
  const float r = q.r + 2e-7f * (fabsf(q.c.x) + fabsf(q.c.y) + fabsf(q.c.z));
  treehost::Box b;
  b.add(q.c - F{r, r, r}, q.c + F{r, r, r});
  return b;
}
// Sorts the spheres into tree order.
inline vector<Bounds> build(vector<Sphere> &all) {
  if (all.empty()) throw runtime_error("the files of (spheres ...) have no spheres");
  if (all.size() > 1000000000u) throw runtime_error("too many spheres");
  vector<treehost::Item> item(all.size());
  for (size_t i = 0; i < all.size(); i++) {
    item[i].box = boxOf(all[i]);
    item[i].mid = all[i].c;
    item[i].id = int(i);
  }
  vector<Bounds> node = treehost::build(item, 3);
  vector<Sphere> sorted(all.size());
  for (size_t i = 0; i < all.size(); i++) sorted[i] = all[item[i].id];
  all.swap(sorted);
  return node;
}
}
