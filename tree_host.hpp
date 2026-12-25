// Builds the binary trees of the fibres, the shared parts and the placements on the CPU.
#pragma once
#include <future>
namespace treehost {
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
  int leaf = 3;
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
    if (e - a <= leaf) return;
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
// Puts the items into tree order.
inline vector<Bounds> build(vector<Item> &item, int leaf) {
  Builder b;
  b.leaf = leaf;
  b.item.swap(item);
  b.node.resize(2 * b.item.size());
  b.make(0, 0, int(b.item.size()), 0);
  b.node.resize(b.used);
  item.swap(b.item);
  return move(b.node);
}
}
