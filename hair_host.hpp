// Reads .hair files and builds the tree over their segments. Used by render.cpp with ALAYA_HAIR.
#include <cstdint>
#include <cstring>
#include "tree_host.hpp"
namespace hairhost {
// The HAIR format of Cem Yuksel (http://www.cemyuksel.com/research/hairmodels/): a 128 byte header,
// then uint16 segments per strand, float xyz points and float thickness (the diameter).
// Transparency and colour are skipped: the material gives the colour.
inline void load(const char *path, const Placement &tr, float width, float variation, vector<HairSegment> &out) {
  ifstream f(path, ios::binary);
  char head[128];
  if (!f.read(head, 128) || memcmp(head, "HAIR", 4)) throw runtime_error(string("not a .hair file: ") + path);
  uint32_t n[4];   // strands, points, which arrays follow, default segments
  float thickness;
  memcpy(n, head + 4, 16);
  memcpy(&thickness, head + 20, 4);
  if (!(n[2] & 2) || !n[0] || !n[1] || n[1] > 200000000u) throw runtime_error("the .hair file has no points");
  vector<uint16_t> count(n[0], uint16_t(n[3]));
  vector<F> point(n[1]);
  vector<float> wide(n[1], thickness);
  if (n[2] & 1) f.read(reinterpret_cast<char *>(count.data()), count.size() * 2);
  f.read(reinterpret_cast<char *>(point.data()), point.size() * 12);
  if (n[2] & 4) f.read(reinterpret_cast<char *>(wide.data()), wide.size() * 4);
  if (!f) throw runtime_error("the .hair file is too short");
  size_t at = 0;
  for (size_t s = 0; s < count.size(); at += size_t(count[s++]) + 1) {
    if (at + count[s] >= point.size()) throw runtime_error("the .hair file has fewer points than its strands need");
    const float tone = max(.05f, 1 + variation * (2 * hash3({float(s & 4095), float(s >> 12), 7}) - 1));
    for (size_t i = at; i < at + count[s]; i++) {
      HairSegment q = {tr.rotate(point[i]) * tr.scale + tr.offset, tr.rotate(point[i + 1]) * tr.scale + tr.offset,
                       .5f * wide[i] * width * tr.scale, .5f * wide[i + 1] * width * tr.scale, tone, tr.material};
      const F e = q.b - q.a;
      if (!isfinite(dp(q.a, q.a) + dp(q.b, q.b)) || !(q.ra >= 0) || !(q.rb >= 0) || !isfinite(q.ra + q.rb))
        throw runtime_error("nonfinite or negative value in the .hair file");
      if (dp(e, e) > 0 && q.ra + q.rb > 0) out.push_back(q);
    }
  }
}
// Sorts the segments into tree order.
inline vector<Bounds> build(vector<HairSegment> &hair) {
  if (hair.empty()) throw runtime_error("the .hair files have no segments");
  if (hair.size() > 500000000u) throw runtime_error("too many hair segments");
  vector<treehost::Item> item(hair.size());
  for (size_t i = 0; i < hair.size(); i++) {
    const HairSegment &q = hair[i];
    const F ra = {q.ra, q.ra, q.ra}, rb = {q.rb, q.rb, q.rb};
    item[i].box.add(q.a - ra, q.a + ra);
    item[i].box.add(q.b - rb, q.b + rb);
    item[i].mid = (q.a + q.b) * .5f;
    item[i].id = int(i);
  }
  vector<Bounds> node = treehost::build(item, 3);
  vector<HairSegment> sorted(hair.size());
  for (size_t i = 0; i < hair.size(); i++) sorted[i] = hair[item[i].id];
  hair.swap(sorted);
  return node;
}
}
