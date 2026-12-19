// Develop a linear picture: exposure, bloom, vignette, tone curve, colour fringe and grain.
// Runs after the renderer, so every backend shares it and a picture can be graded again
// without being rendered again. grade.py compiles and calls it.
//   grade in.pfm out.ppm base exposure auto red green blue bloom vignette saturation fringe grain despeckle seed
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
using namespace std;

struct Picture {
  int w = 0, h = 0;
  vector<float> a;                                  // rows from the top, RGB
  float &at(int x, int y, int c) { return a[(size_t(y) * w + x) * 3 + c]; }
  float at(int x, int y, int c) const { return a[(size_t(y) * w + x) * 3 + c]; }
};

Picture read(const string &path) {
  ifstream f(path, ios::binary);
  string magic;
  Picture p;
  double scale = 0;
  f >> magic >> p.w >> p.h >> scale;
  f.get();
  if (!f || magic != "PF" || scale >= 0 || p.w < 1 || p.h < 1 || p.w > 32768 || p.h > 16384)
    throw runtime_error("expected a little-endian colour PFM");
  p.a.resize(size_t(p.w) * p.h * 3);
  for (int y = p.h; y--;)                           // PFM stores the bottom row first
    f.read(reinterpret_cast<char *>(&p.at(0, y, 0)), streamsize(p.w) * 12);
  if (!f) throw runtime_error("short PFM");
  for (float v : p.a) if (!isfinite(v)) throw runtime_error("nonfinite pixel");
  return p;
}

template <class T> void rows(int n, T &&work) {
  atomic<int> next{0};
  vector<thread> pool;
  for (unsigned i = 0, m = max(1u, thread::hardware_concurrency()); i < m; i++)
    pool.emplace_back([&] { for (int y; (y = next++) < n;) work(y); });
  for (auto &t : pool) t.join();
}

int mirror(int i, int n) {
  if (n == 1) return 0;
  i = abs(i) % (2 * n - 2);
  return i < n ? i : 2 * n - 2 - i;
}

Picture blur(const Picture &p, double sigma) {
  const int r = max(1, int(ceil(4 * sigma)));
  vector<float> k(2 * r + 1);
  double sum = 0;
  for (int i = -r; i <= r; i++) sum += exp(-.5 * i * i / (sigma * sigma));
  for (int i = -r; i <= r; i++) k[i + r] = float(exp(-.5 * i * i / (sigma * sigma)) / sum);
  Picture a = p, b = p;
  rows(p.h, [&](int y) {
    vector<float> line(size_t(p.w + 2 * r) * 3), out(size_t(p.w) * 3, 0.f);
    for (int x = -r; x < p.w + r; x++)
      for (int c = 0; c < 3; c++) line[size_t(x + r) * 3 + c] = p.at(mirror(x, p.w), y, c);
    for (int i = 0; i <= 2 * r; i++) {
      const float w = k[i], *q = &line[size_t(i) * 3];
      for (int x = 0; x < p.w * 3; x++) out[x] += w * q[x];
    }
    copy(out.begin(), out.end(), &a.at(0, y, 0));
  });
  rows(p.h, [&](int y) {
    vector<float> out(size_t(p.w) * 3, 0.f);
    for (int i = -r; i <= r; i++) {
      const float w = k[i + r], *q = &a.at(0, mirror(y + i, p.h), 0);
      for (int x = 0; x < p.w * 3; x++) out[x] += w * q[x];
    }
    copy(out.begin(), out.end(), &b.at(0, y, 0));
  });
  return b;
}

float sat(float x) { return x < 0 ? 0 : x > 1 ? 1 : x; }

int main(int argc, char **argv) try {
  if (argc != 16) throw runtime_error("grade.py passes 15 arguments");
  auto arg = [&](int i) { return stod(argv[i]); };
  const double base = arg(3), stops = arg(4), key = arg(5);
  const double balance[3] = {arg(6), arg(7), arg(8)};
  const float bloom = float(arg(9)), vignette = float(arg(10)), saturation = float(arg(11));
  const double fringe = arg(12);
  const float grain = float(arg(13)), despeckle = float(arg(14));
  const unsigned seed = unsigned(stoul(argv[15]));
  Picture p = read(argv[1]);
  const int w = p.w, h = p.h;
  auto radius2 = [&](int x, int y) {                // 1 at the middle of the top edge
    const double a = (x - w / 2.) / (h / 2.), b = (y - h / 2.) / (h / 2.);
    return float(a * a + b * b);
  };

  if (despeckle > 0) {                              // a lone bright pixel takes the local median
    const Picture q = p;
    rows(h, [&](int y) {
      for (int x = 0; x < w; x++) {
        float m[3], brightest = 0, usual = 0;
        for (int c = 0; c < 3; c++) {
          float v[9];
          int n = 0;
          for (int j = -1; j <= 1; j++)
            for (int i = -1; i <= 1; i++)
              v[n++] = q.at(min(max(x + i, 0), w - 1), min(max(y + j, 0), h - 1), c);
          nth_element(v, v + 4, v + 9);
          m[c] = v[4];
          usual = max(usual, m[c]);
          brightest = max(brightest, q.at(x, y, c));
        }
        if (brightest > despeckle * usual + .5f && usual < 4)
          for (int c = 0; c < 3; c++) p.at(x, y, c) = m[c];
      }
    });
  }
  double gain = base * pow(2., stops);
  if (key > 0) {                                    // centre-weighted log average
    double sum = 0, weight = 0;
    for (int y = 0; y < h; y++)
      for (int x = 0; x < w; x++) {
        const double l = .2126 * p.at(x, y, 0) + .7152 * p.at(x, y, 1) + .0722 * p.at(x, y, 2);
        const double k = exp(-.5 * radius2(x, y));
        sum += k * log(min(max(l, .004), 4.));
        weight += k;
      }
    gain *= key / exp(sum / weight);
    cerr << "Auto exposure " << log2(gain / base) << " stops\n";
  }
  for (int c = 0; c < 3; c++) {
    const double g = gain * balance[c];
    for (size_t i = c; i < p.a.size(); i += 3) p.a[i] = float(p.a[i] * g);
  }
  if (bloom > 0) {
    Picture bright = p, glow = p;
    for (float &v : bright.a) v = min(v, 60.f);
    fill(glow.a.begin(), glow.a.end(), 0.f);
    for (auto g : {pair<double, float>{3, .5f}, {12, .28f}, {45, .14f}, {130, .08f}}) {
      const Picture one = blur(bright, g.first * h / 1080.);
      for (size_t i = 0; i < one.a.size(); i++) glow.a[i] += g.second * one.a[i];
    }
    for (size_t i = 0; i < p.a.size(); i++) p.a[i] = p.a[i] * (1 - bloom) + glow.a[i] * bloom;
  }
  rows(h, [&](int y) {
    for (int x = 0; x < w; x++) {
      float *v = &p.at(x, y, 0);
      const float fall = vignette > 0 ? 1 / pow(1 + vignette * radius2(x, y), 1.3f) : 1;
      for (int c = 0; c < 3; c++) {
        float t = v[c];
        if (vignette > 0) t *= fall;
        t = t * (2.51f * t + .03f) / (t * (2.43f * t + .59f) + .14f);
        v[c] = saturation != 1 ? sat(t) : t;
      }
      if (saturation != 1) {
        const float g = .2126f * v[0] + .7152f * v[1] + .0722f * v[2];
        for (int c = 0; c < 3; c++) v[c] = g + (v[c] - g) * saturation;
      }
      for (int c = 0; c < 3; c++) v[c] = pow(sat(v[c]), 1 / 2.2f);
    }
  });
  if (fringe > 0) {                                 // red slightly larger, blue slightly smaller
    const Picture q = p;
    rows(h, [&](int y) {
      for (int c : {0, 2}) {
        const double k = c ? 1 - fringe : 1 + fringe;
        const double v = min(max((y - (1 - k) * h / 2) / k, 0.), h - 1.);
        const int j = int(v), j1 = min(j + 1, h - 1);
        const float fv = float(v - j);
        for (int x = 0; x < w; x++) {
          const double u = min(max((x - (1 - k) * w / 2) / k, 0.), w - 1.);
          const int i = int(u), i1 = min(i + 1, w - 1);
          const float fu = float(u - i);
          p.at(x, y, c) = (q.at(i, j, c) * (1 - fu) + q.at(i1, j, c) * fu) * (1 - fv)
                        + (q.at(i, j1, c) * (1 - fu) + q.at(i1, j1, c) * fu) * fv;
        }
      }
    });
  }
  if (grain > 0) {
    Picture n = p;
    rows(h, [&](int y) {                            // own generator: the same grain on every machine
      auto mix = [](uint64_t z) {
        z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull;
        z = (z ^ z >> 27) * 0x94D049BB133111EBull;
        return z ^ z >> 31;
      };
      // Mix the start too, or each row would repeat the one above, shifted: streaks.
      uint64_t s = mix((uint64_t(seed) << 32 | unsigned(y)) + 0x9E3779B97F4A7C15ull);
      auto unit = [&] { return (double(mix(s += 0x9E3779B97F4A7C15ull) >> 11) + .5) * 0x1p-53; };
      for (int x = 0; x < w * 3; x++)
        (&n.at(0, y, 0))[x] = float(sqrt(-2 * log(unit())) * cos(6.283185307179586 * unit()));
    });
    n = blur(n, .65);
    for (size_t i = 0; i < p.a.size(); i += 3) {
      const float grey = (n.a[i] + n.a[i + 1] + n.a[i + 2]) / 3;
      for (int c = 0; c < 3; c++)
        p.a[i + c] += (.6f * grey * 1.7f + .4f * n.a[i + c]) * grain * (1.15f - .6f * p.a[i + c]);
    }
  }
  ofstream f(argv[2], ios::binary);
  f << "P6\n" << w << " " << h << "\n255\n";
  vector<char> out(p.a.size());
  for (size_t i = 0; i < out.size(); i++) out[i] = char((unsigned char)(255 * sat(p.a[i]) + .5f));
  f.write(out.data(), streamsize(out.size()));
  return !f.flush();
} catch (const exception &e) {
  cerr << e.what() << "\n";
  return 2;
}
