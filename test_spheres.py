"""Many spheres: tree, scene language and pictures. `python3 test_spheres.py cuda optix` also tests those backends."""
import array, os, random, subprocess, sys, tempfile
from pathlib import Path
from graph import read_graph, write_graph
from scene_ir import parse
from spheres import scatter, write_spheres

ROOT = Path(__file__).resolve().parent
CHECK = r"""
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
using namespace std;
#include "path.h"
struct Placement { F offset; float scale; int material; F rotate(F p) const { return p; } };
#include "sphere_host.hpp"
void need(bool ok, const char *what) { if (!ok) { printf("FAIL %s\n", what); exit(1); } }
int main() {
  unsigned s = 12345;
  auto r = [&] { return rand01(s) * 2 - 1; };
  vector<Sphere> ball;
  for (int i = 0; i < 5000; i++) ball.push_back({{r(), r(), r()}, .02f + .015f * r(), 0});
  const vector<Bounds> node = spherehost::build(ball);
  const Bounds all = {{-9, -9, -9}, {9, 9, 9}, 0, int(ball.size()), -1, -1};
  Scene tree{}, flat{}; tree.spheres = flat.spheres = ball.data(); tree.sphereNodes = node.data(); flat.sphereNodes = &all;
  int hits = 0;
  for (int i = 0; i < 30000; i++) {
    const F o = F{r(), r(), r()} * (i % 2 ? 2.f : 1.f), d = norm(F{r(), r(), r()} - o); const Hit none = {-1, 1e8f};
    const Hit a = walkSpheres(tree, 0, o, d, .00008f, none, false), b = walkSpheres(flat, 0, o, d, .00008f, none, false);
    need(a.index == b.index && (a.index < 0 || (a.segment == b.segment && a.dist == b.dist)), "tree");
    need((walkSpheres(tree, 0, o, d, .00008f, none, true).index >= 0) == (a.index >= 0), "shadow"); hits += a.index >= 0;
  }
  need(hits > 10000, "enough hits"); printf("tree: %d of 30000 rays hit, all as in the full test\n", hits);
  // Small and far away: a ray that starts at the gap leaves the sphere, and one inside finds the way out.
  double worst = 0;
  for (int i = 0; i < 200000; i++) {
    const Sphere q = {F{r(), r(), r()} * 100.f, .002f + .001f * r(), 0}; const float gap = sphereGap(q);
    const F n = norm(F{r(), r(), r()}), p = q.c + n * q.r; F d = norm(F{r(), r(), r()}); if (dp(d, n) < 0) d = d * -1.f;
    float t; need(!hitSphere(q, p + n * gap, d, .00008f, 1e8f, t), "leaving");
    if (dp(d, n) > .2f) { need(hitSphere(q, p - n * gap, d * -1.f, .00008f, 1e8f, t), "crossing"); const F e = p - n * gap - d * t - q.c; worst = max(worst, fabs(sqrt(dp(e, e)) / q.r - 1.)); }
  }
  printf("radius .001 to .003 at a distance of 100: error %.3f of the radius\n", worst); need(worst < .03, "precision");
}
"""
SCENE = """(scene (version 0.3)
 (camera (from 0 -7 3) (at 0 0 .9) (up 0 0 1) (fov 34)) (render (height 160) (spp {spp}) (depth 5) (aspect 1.5))
 (light "key" (position -3 -5 6) (color 1 1 1) (intensity 90))
 (light "sun" (direction .3 .5 -1) (color 1 .9 .8) (intensity 1))
 (material "floor" (color .5 .5 .5) (roughness .7) (metallic 0))
 (material "red" (color .7 .2 .1) (roughness .3) (metallic 0))
 (material "gold" (color .9 .6 .2) (roughness .2) (metallic 1))
 (material "glass" (color .8 .9 1) (roughness .1) (metallic 0) (ior 1.33))
 (object "ground" (material "floor") (mesh "plane.obj"))
{body})"""


def scene(body, spp=256): return SCENE.format(body=body, spp=spp)


def picture(folder, text, backend, **env):
    file, out = folder/'Scene.alaya', folder/'out.pfm'
    file.write_text(text)
    run = subprocess.run([sys.executable, 'sdf_render.py', file, out], cwd=ROOT, stderr=subprocess.PIPE, text=True,
                         env={**os.environ, 'BACKEND': backend, 'ALAYA_STRICT_GPU': '1', **env})
    assert not run.returncode, run.stderr
    return array.array('f', out.read_bytes().split(b'\n', 3)[3])


def compare(a, b):
    n = len(a)
    return sum(b)/sum(a)-1, (sum((x-y)**2 for x, y in zip(a, b))/n)**.5/(sum(a)/n)


def refuse(body, word):
    try: read_graph(parse(scene(body)), ROOT/'x.alaya')
    except ValueError as exc: assert word in str(exc), exc
    else: raise AssertionError('accepted: '+word)


with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
    folder = Path(tmp)
    refuse(' (object "a" (material "red") (spheres (file "a") (format xyz)))', 'need a radius')
    refuse(' (object "a" (material "red") (spheres (file "a") (radius 0)))', 'radius')
    refuse(' (object "a" (material "red") (spheres (file "a")) (radius 2))', 'exclusive')
    refuse(' (object "a" (spheres (file "a")))', 'missing material')
    (folder/'check.cpp').write_text(CHECK)
    subprocess.run(['c++', '-std=c++17', '-O2', '-pthread', '-DALAYA_SPHERES', '-I'+str(ROOT), folder/'check.cpp', '-o', folder/'check'], check=True)
    subprocess.run([folder/'check'], check=True)
    (folder/'plane.obj').write_text('v -9 -9 0.01\nv 9 -9 0.01\nv 9 9 0.01\nv -9 9 0.01\nf 1 2 3 4\n')
    r = random.Random(3)
    sets = {m: [(r.uniform(-2, 2), r.uniform(-1, 3), r.uniform(.2, 1.8), r.uniform(.06, .2)) for _ in range(12)] for m in ('red', 'gold', 'glass')}
    for m, rows in sets.items(): write_spheres(folder/f'{m}.f32', [(x/2, y/2, z/2, q/3) for x, y, z, q in rows])
    many = ''.join(f' (object "{m}s" (material "{m}") (scale 2) (spheres (file "{m}.f32") (radius 1.5)))\n' for m in sets)
    sdf = ''.join(f' (object "{m}{i}" (material "{m}") (offset {x} {y} {z}) (radius {q*1.2}) (sdf (sphere (radius {q}))))\n' for m, rows in sets.items() for i, (x, y, z, q) in enumerate(rows))
    g = read_graph(parse(scene(many)), folder/'x.alaya'); write_graph(g, folder/'x.alaya')
    assert read_graph(parse((folder/'x.alaya').read_text()), folder/'x.alaya') == g, 'round trip'
    ref = picture(folder, scene(sdf), 'cpu')
    for name, env in [('cpu', {}), ('cpu', {'ALAYA_SCALAR': '1'}), ('reference', {}), *((x, {}) for x in sys.argv[1:])]:
        bias, rms = compare(ref, picture(folder, scene(many), name, **env))
        print(f'spheres and SDF spheres, {name}: mean {bias:+.5f}, RMS {rms:.4f}', flush=True)
        assert abs(bias) < .005 and rms < .12
    # Copies of a group with spheres, shared and drawn out
    group = many+' (group "all" (children "reds" "golds" "glasss"))\n'+''.join(f' (instance "c{i}" (source "all") (offset {i-3} {2*i} 0) (rotate 0 0 {50*i}) (scale .6))\n' for i in range(5))+' (instance "c9" (source "golds") (material "red") (offset 0 1 1))\n'
    for name in ['cpu', 'reference', *sys.argv[1:]]:
        bias, rms = compare(picture(folder, scene(group, 64), name, ALAYA_DRAW_OUT='1'), picture(folder, scene(group, 64), name))
        print(f'copies, {name}: mean {bias:+.5f}, RMS {rms:.4f}', flush=True)
        assert abs(bias) < .005 and rms < .12
    # Drops on a mesh
    p, f = [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)]
    drops = scatter(p, f, 500, (.01, .03), sink=.25, gap=1)
    assert len(drops) > 100 and all(abs(z-.5*q) < 1e-6 and x >= 0 and y >= 0 and x+y <= 1 for x, y, z, q in drops)
    assert all(sum((a[k]-b[k])**2 for k in range(3)) >= (a[3]+b[3])**2*.999 for i, a in enumerate(drops) for b in drops[:i]), 'drops touch'
print('PASS spheres')
