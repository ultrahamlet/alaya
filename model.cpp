#include "geometry.hpp"
#include <iomanip>
#include <iostream>
int side, id, vertex;
ofstream sheet("build/roof.obj"), out("build/tower.sculta");
V rot(V a) {
  for (int i = 0; i < side; i++)
    a = {-a.y, a.x, a.z};
  return a;
}
// The custom double-curved roof skin complements Sculta's solid members.
void quad(V a, V b, V c, V d, int m) {
  sheet << "o m" << m << "_skin\n";
  for (V v : {a, b, c, d}) {
    v = rot(v);
    sheet << "v " << v.x << " " << v.y << " " << v.z << "\n";
  }
  sheet << "f";
  for (int i = 0; i < 4; i++)
    sheet << " " << ++vertex;
  sheet << "\n";
}
void beam(V a, V b, double w, double h, int m, int n = 4, double end = 1) {
  a = rot(a);
  b = rot(b);
  V p = (a + b) * .5, t = b - a;
  double len = sqrt(t.dot(t)), deg = 180 / acos(-1.);
  double yaw = hypot(t.x, t.y) < 1e-9 ? 0 : atan2(t.y, t.x) * deg;
  double tilt = atan2(hypot(t.x, t.y), t.z) * deg;
  out << "m" << m << "_p" << ++id << " = ";
  if (n == 4)
    out << "box(" << h << "," << w << "," << len << ")";
  else if (end == 1)
    out << "cyl(" << w * .5 << "," << len << ",segs=" << n << ")";
  else
    out << "cone(" << w * .5 << "," << w * .5 * end << "," << len
        << ",segs=" << n << ")";
  if (tilt)
    out << " | rot(0," << tilt << ",0)";
  if (yaw)
    out << " | rot(0,0," << yaw << ")";
  out << " | move(" << p.x << "," << p.y << "," << p.z << ")\n";
}
void box(double x, double y, double z, double w, double d, double h, int m) {
  V p = rot({x, y, z});
  if (side % 2)
    swap(w, d);
  out << "m" << m << "_p" << ++id << " = box(" << w << "," << d << "," << h
      << ",at=(" << p.x << "," << p.y << "," << z << "))\n";
}
void disk(double z, double h, double r, int m, double e = 1) {
  beam({0, 0, z}, {0, 0, z + h}, 2 * r, 2 * r, m, 48, e);
}
double curve = 1;
void roof(double R, double r, double z, double H) {
  int N = ceil(R / .19);
  auto P = [&](double a, double t, double dz = 0.) {
    double y = R + (r - R) * t;
    return V{a * y, y,
             z + H * (.48 * t + .52 * t * t) +
                 R * curve * .092 * pow(a, 4) * (1 - t) + dz};
  };
  for (side = 0; side < 4; side++) {
    for (int i = -N; i < N; i++) {
      double a = double(i) / N, b = double(i + 1) / N;
      for (int j = 0; j < 10; j++) {
        double t = j * .1, s = t + .1;
        quad(P(a, t), P(a, s), P(b, s), P(b, t), tile);
        quad(P(a, t, -.16), P(b, t, -.16), P(b, s, -.16), P(a, s, -.16), dark);
        if (j < 7 || i % 2 == 0)
          beam(P(a, t), P(a, s), .085, .085, ridge, 6);
        if (j < 5)
          beam(P(a, t, -.19), P(a, s, -.19), .09, .13, wood);
      }
      beam(P(a, 0, -.1), P(b, 0, -.1), .15, .21, wood);
      beam(P(a, 0, -.025), P(b, 0, -.025), .18, .115, tile);
      beam(P(a, -.012), P(a, .02), .135, .135, ridge, 10);
    }
    for (int j = 0; j < 12; j++) {
      double t = j / 12., s = (j + 1) / 12.;
      beam(P(1, t, .12), P(1, s, .12), .26, .32, tile, 8);
      beam(P(1, t, .275), P(1, s, .275), .13, .13, ridge, 8);
    }
    beam(P(1, 0, .10), P(1, -.025, .43), .24, .24, tile, 8, .38);
  }
  side = 0;
}
void build() {
  for (int j = 0; j < 3; j++)
    box(0, 0, .15 + j * .3, 13 - j * .55, 13 - j * .55, .3, stone);
  for (side = 0; side < 4; side++) {
    for (int j = 0; j < 5; j++)
      box(0, 7.4 - j * .31, .09 * (j + 1), 4.1, .36, .18 * (j + 1), stone);
    for (int i = -2; i <= 2; i++)
      beam({i * 2.45, 4.9, .9}, {i * 2.45, 4.9, 3.65}, .29, .29, wood, 12);
    box(0, 4.9, 3.48, 10.25, .32, .28, dark);
  }
  side = 0;
  roof(5.67, 3.05, 3.65, 1.1);
  double base = .9;
  for (int l = 0; l < 5; l++) {
    double w = 3.22 - .40 * l, R = 7.35 - .88 * l,
           z = 6.4 + 3.81 * l - .065 * l * l;
    box(0, 0, (base + z) / 2, 2 * w, 2 * w, z - base, white);
    box(0, 0, base, 2 * w + 1.35, 2 * w + 1.35, .25, dark);
    for (side = 0; side < 4; side++) {
      int bays = l == 4 ? 2 : 3;
      for (int i = 0; i <= bays; i++) {
        double x = w * (2. * i / bays - 1);
        beam({x, w, base}, {x, w, z - .85}, .34, .34, wood, 12);
        for (int j = 0; j < 3; j++) {
          double y = w + .19 + j * .44, h = z - 1.22 + j * .32;
          box(x, y, h, .42, .46, .25, red);
          beam({x, y - .45, h + .06}, {x, y + .63, h + .24}, .22, .2, wood);
          box(x, y + .38, h + .16, .98, .26, .15, wood);
          for (int k : {-1, 1})
            box(x + k * .37, y + .38, h + .26, .19, .23, .11, red);
        }
      }
      for (int j = 0; j < 3; j++)
        box(0, w + .48 + j * .45, z - 1 + j * .32, 2 * w + 1.9 + j * .73, .24,
            .18, dark);
      for (double h : {base + .17, z - 1.45, z - 1.18})
        box(0, w, h, 2 * w + .55, .26, .18, red);
      double D = w * .57;
      box(0, w + .035, (base + z - 1.4) / 2, D * 2, .09, z - 1.4 - base, door);
      for (int k = -6; k <= 6; k++)
        box(k * D / 6, w + .097, (base + z - 1.4) / 2, .036, .045,
            z - 1.4 - base, dark);
      if (l) {
        double y = w + .59;
        for (double h : {.18, .43, .72})
          box(0, y, base + h, 2 * y + .33, .11, .09, red);
        for (int k = -6; k <= 6; k++)
          box(k * y / 6, y, base + .39, .075, .09, .82, wood);
      }
    }
    side = 0;
    roof(R, l == 4 ? .47 : w - .48, z, l == 4 ? 2.17 : 1.66);
    base = z + 1.63;
  }
  disk(22.6, .56, .81, metal, .66);
  disk(23, .47, .46, metal, 1.52);
  disk(23.4, 9.4, .152, metal, .5);
  for (int i = 0; i < 9; i++) {
    double z = 23.95 + i * .62, r = .94 - .043 * i;
    disk(z, .115, r, metal, .96);
    disk(z + .115, .049, r * .96, ridge, .91);
    disk(z + .17, .18, .29, metal, .61);
  }
  for (int i = 0; i < 15; i++)
    disk(29.37 + i * .144, .143, .16 + .20 * abs(sin(i * .68)), metal, .69);
  disk(31.55, .39, .14, gold, 1.65);
  disk(31.94, .31, .23, gold, .42);
  disk(32.25, .24, .12, metal, 1.55);
  disk(32.49, .31, .19, gold, .04);
}
int main(int argc, char **argv) {
  if (argc > 1)
    curve = stod(argv[1]);
  out << fixed << setprecision(7);
  sheet << fixed << setprecision(7);
  build();
  cout << id << " Sculta parts\n";
  return !(sheet.flush() && out.flush());
}
