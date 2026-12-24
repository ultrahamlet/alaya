// Reads .hair files and builds the tree over their segments. Used by render.cpp with ALAYA_HAIR.
#include <cstdint>
#include <cstring>
#include <future>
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
struct Box {
  F lo{1e30f, 1e30f, 1e30f}, hi{-1e30f, -1e30f, -1e30f};
  void add(F a, F b) {
    lo = {min(lo.x, a.x), min(lo.y, a.y), min(lo.z, a.z)};
    hi = {max(hi.x, b.x), max(hi.y, b.y), max(hi.z, b.z)};
  }
  float area() const {
    const F e = hi - lo;
    return e.x < 0 ? 0 : e.x * e.y + e.y * e.z + e.z * e.x;
  }
};
struct Item { Box box; F mid; int id; };
// Binned surface area heuristic. Median splits below level 32 bound the depth.
struct Builder {
  vector<Item> item;
  vector<Bounds> node;
  atomic<int> used{1};
  int split(int a, int e, int level) {
    Box c;
    for (int i = a; i < e; i++) c.add(item[i].mid, item[i].mid);
    const F size = c.hi - c.lo;
    const int bins = 16;
    auto get = [](const F &v, int k) { return k == 0 ? v.x : k == 1 ? v.y : v.z; };
    auto bin = [&](const Item &q, int k) {
      return min(bins - 1, int((get(q.mid, k) - get(c.lo, k)) / get(size, k) * bins));
    };
    float best = 1e30f;
    int axis = -1, cut = 0;
    if (level < 32)
      for (int k = 0; k < 3; k++) {
        if (!(get(size, k) > 0)) continue;
        Box box[bins];
        int num[bins] = {};
        for (int i = a; i < e; i++) {
          const int b = bin(item[i], k);
          box[b].add(item[i].box.lo, item[i].box.hi);
          num[b]++;
        }
        float right[bins];
        int below[bins];
        Box sum;
        for (int b = bins - 1, n = 0; b > 0; b--) {
          sum.add(box[b].lo, box[b].hi);
          below[b] = n += num[b];
          right[b] = sum.area() * n;
        }
        sum = Box();
        for (int b = 0, n = 0; b < bins - 1; b++) {
          sum.add(box[b].lo, box[b].hi);
          n += num[b];
          if (n && below[b + 1] && sum.area() * n + right[b + 1] < best) {
            best = sum.area() * n + right[b + 1];
            axis = k;
            cut = b;
          }
        }
      }
    if (axis >= 0)
      return int(partition(item.begin() + a, item.begin() + e, [&](const Item &q) { return bin(q, axis) <= cut; }) - item.begin());
    axis = size.x >= size.y && size.x >= size.z ? 0 : size.y >= size.z ? 1 : 2;
    nth_element(item.begin() + a, item.begin() + (a + e) / 2, item.begin() + e,
                [&](const Item &p, const Item &q) { return get(p.mid, axis) < get(q.mid, axis); });
    return (a + e) / 2;
  }
  void make(int id, int a, int e, int level) {
    Box b;
    for (int i = a; i < e; i++) b.add(item[i].box.lo, item[i].box.hi);
    node[id] = {b.lo, b.hi, a, e, -1, -1};
    if (e - a <= 3) return;
    const int m = split(a, e, level), child = used.fetch_add(2);
    node[id].l = child;
    node[id].r = child + 1;
    if (level < 6 && e - a > 20000) {
      auto job = async(launch::async, [=] { make(child, a, m, level + 1); });
      make(child + 1, m, e, level + 1);
      job.get();
    } else {
      make(child, a, m, level + 1);
      make(child + 1, m, e, level + 1);
    }
  }
};
// Sorts the segments into tree order.
inline vector<Bounds> build(vector<HairSegment> &hair) {
  if (hair.empty()) throw runtime_error("the .hair files have no segments");
  if (hair.size() > 500000000u) throw runtime_error("too many hair segments");
  Builder b;
  b.item.resize(hair.size());
  b.node.resize(2 * hair.size());
  for (size_t i = 0; i < hair.size(); i++) {
    const HairSegment &q = hair[i];
    const F ra = {q.ra, q.ra, q.ra}, rb = {q.rb, q.rb, q.rb};
    b.item[i].box.add(q.a - ra, q.a + ra);
    b.item[i].box.add(q.b - rb, q.b + rb);
    b.item[i].mid = (q.a + q.b) * .5f;
    b.item[i].id = int(i);
  }
  b.make(0, 0, int(hair.size()), 0);
  b.node.resize(b.used);
  vector<HairSegment> sorted(hair.size());
  for (size_t i = 0; i < hair.size(); i++) sorted[i] = hair[b.item[i].id];
  hair.swap(sorted);
  return move(b.node);
}
}
