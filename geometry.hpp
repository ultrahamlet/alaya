#include <algorithm>
#include <cmath>
#include <fstream>
#include <string>
#include <vector>
using namespace std;
struct V {
  double x, y, z;
  V operator+(V b) const { return {x + b.x, y + b.y, z + b.z}; }
  V operator-(V b) const { return {x - b.x, y - b.y, z - b.z}; }
  V operator*(double t) const { return {x * t, y * t, z * t}; }
  double dot(V b) const { return x * b.x + y * b.y + z * b.z; }
  V cross(V b) const {
    return {y * b.z - z * b.y, z * b.x - x * b.z, x * b.y - y * b.x};
  }
  V unit() const { return *this * (1 / sqrt(dot(*this))); }
};
V Z{0, 0, 1};
enum { wood, dark, red, white, tile, ridge, stone, metal, gold, door };
V colors[] = {{151, 82, 48},  {78, 43, 31},    {179, 76, 43},   {255, 236, 196},
              {71, 82, 94},   {110, 124, 133}, {182, 170, 150}, {65, 86, 76},
              {207, 152, 74}, {117, 61, 36}};
