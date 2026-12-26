"""Fibres: BSDF, intersection, file format and scene language. `python3 test_hair.py cuda` or `metal` also compares that GPU with the CPU."""
import array
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from fur import grow, write_hair
from graph import read_graph, write_graph
from scene_ir import parse

ROOT = Path(__file__).resolve().parent

CHECK = r"""
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <atomic>
#include <string>
#include <stdexcept>
#include <vector>
using namespace std;
#define ALAYA_DEVICE 1
#include "path.h"
struct Placement { F offset; float scale; int material; F rotate(F p) const { return p; } };
#include "hair_host.hpp"
void need(bool ok, const char *what) { if (!ok) { printf("FAIL %s\n", what); exit(1); } }
int main() {
  unsigned s = 12345;
  const F x = {0, 0, 1};
  for (float rough : {.12f, .3f, .7f}) for (float tilt : {0.f, .6f}) for (float h : {-.8f, 0.f, .5f}) {
    const F v = norm(F{1, 0, tilt});
    const HairLobes clear = hairLobes(x, v, h, F{0, 0, 0}, rough), dark = hairLobes(x, v, h, F{.4f, 1.f, 2.f}, rough);
    const int n = 400000;
    double pdf = 0, white = 0, uniform = 0, chosen = 0;
    for (int i = 0; i < n; i++) {
      F l = sampleHair(clear, s); { const Eval e = evaluateHair(clear, l); white += e.weight.y / e.pdf / n; }
      l = sampleHair(dark, s); { const Eval e = evaluateHair(dark, l); chosen += e.weight.y / e.pdf / n; }
    }
    // A regular grid with equal solid angles, so that narrow lobes integrate without noise
    for (int i = 0; i < 700; i++) for (int j = 0; j < 1000; j++) {
      const F l = sampleAxis(x, (2 * i + 1) / 700.f - 1, 6.2831853f * (j + .5f) / 1000);
      pdf += evaluateHair(clear, l).pdf * 12.566371 / 700000; uniform += evaluateHair(dark, l).weight.y * 12.566371 / 700000;
    }
    printf("rough %.2f tilt %.1f h %4.1f: pdf %.4f, white furnace %.4f, absorbing %.4f on a grid, %.4f sampled\n", rough, tilt, h, pdf, white, uniform, chosen);
    need(fabs(pdf - 1) < .01, "pdf integral"); need(fabs(white - 1) < .01, "white furnace"); need(fabs(uniform - chosen) < .01 * chosen + .001, "sampling");
  }
  // The reflection of a round fibre leaves on the side that was hit.
  for (float h : {-.6f, .6f}) {
    HairSegment seg = {{0, 0, -1}, {0, 0, 1}, 1, 1, 1, 0}; Bounds box = {{-1, -1, -2}, {1, 1, 2}, 0, 1, -1, -1};
    Scene g{}; g.hair = &seg; g.hairNodes = &box; const F d = {-1, 0, 0};
    const Hit hit = intersectHair(g, F{5, h, 0}, d, Hit{-1, 1e8f, 0, 0, 0}, false); need(hit.index == hairIndex, "hit");
    const F normal = {sqrt(1 - h * h), h, 0}, want = d - normal * (2 * dp(d, normal));
    HairLobes q = hairLobes(x, d * -1.f, hit.u, F{50, 50, 50}, .1f);
    float best = 0; F at{};
    for (int i = 0; i < 3600; i++) { const F l = {cosf(i * .0017453f), sinf(i * .0017453f), 0}; const float w = evaluateHair(q, l).weight.y; if (w > best) { best = w; at = l; } }
    need(dp(at, want) > .99f, "reflection direction");
  }
  // The tree finds the same hits as a test of every segment.
  vector<HairSegment> hair;
  auto r = [&] { return rand01(s) * 2 - 1; };
  for (int i = 0; i < 3000; i++) { F a = {r(), r(), r()}; hair.push_back({a, a + F{r(), r(), r()} * .2f, .004f + .003f * r(), .004f, 1, 0}); }
  const vector<Bounds> node = hairhost::build(hair);
  const Bounds all = {{-9, -9, -9}, {9, 9, 9}, 0, int(hair.size()), -1, -1};
  Scene tree{}, flat{}; tree.hair = flat.hair = hair.data(); tree.hairNodes = node.data(); flat.hairNodes = &all;
  int hits = 0;
  for (int i = 0; i < 20000; i++) {
    const F o = F{r(), r(), r()} * 2.f, d = norm(F{r(), r(), r()} - o); const Hit none = {-1, 1e8f, 0, 0, 0};
    const Hit a = intersectHair(tree, o, d, none, false), b = intersectHair(flat, o, d, none, false);
    need(a.index == b.index && (a.index < 0 || (a.segment == b.segment && a.dist == b.dist)), "tree");
    need((intersectHair(tree, o, d, none, true).index >= 0) == (a.index >= 0), "shadow"); hits += a.index >= 0;
  }
  need(hits > 2000, "enough hits"); printf("tree: %d of 20000 rays hit, all as in the full test\n", hits);
}
"""

SCENE = """(scene (version 0.3)
 (camera (from 0 -6 2) (at 0 0 1) (up 0 0 1) (fov 30))
 (render (height 160) (spp 256) (depth 6) (aspect 1))
 (light "key" (position -3 -5 5) (color 1 1 1) (intensity 60))
 (light "sun" (direction .3 .5 -1) (color 1 .9 .8) (intensity 1))
 (material "red" (color .7 .2 .1) (roughness .3) (metallic 0){extra})
 (material "skin" (color .4 .3 .2) (roughness .8) (metallic 0))
 (object "ball" (material "skin") (radius 3) (sdf (sphere (radius .7) (center 0 1 0))))
 (object "fur" (material "red") {geometry}))"""


def build(folder):
    (folder/'device.inc').write_text("#define D_GRAPH 1\n#define D_LIGHTS 0\nstruct DLight { F v, power; int point; };\nFN DLight dLight(int){return {};}\n"
                                     "struct DMaterial { F color; float rough, metal, ior; };\nFN DMaterial dMaterial(int){return {};}\n"
                                     "FN Hit dTrace(Scene,F,F,Hit h,bool){return h;}\n"
                                     "struct DObject{int slot;};FN DObject dObject(int){return {};}FN F dNormal(Scene,int,F){return {};}\n")
    (folder/'check.cpp').write_text(CHECK)
    subprocess.run(['c++', '-std=c++17', '-O2', '-pthread', '-DALAYA_HAIR', '-I'+str(folder), '-iquote', ROOT, folder/'check.cpp', '-o', folder/'check'], check=True)
    subprocess.run([folder/'check'], check=True)


def picture(folder, text, backend):
    file, out = folder/'Scene.alaya', folder/'out.pfm'
    file.write_text(text)
    subprocess.run([sys.executable, 'sdf_render.py', file, out], cwd=ROOT, check=True, stderr=subprocess.DEVNULL,
                   env={**os.environ, 'BACKEND': backend, 'ALAYA_STRICT_GPU': '1'})
    return array.array('f', out.read_bytes().split(b'\n', 3)[3])


def refuse(text, word):
    try: read_graph(parse(text), ROOT/'x.alaya')
    except ValueError as exc: assert word in str(exc), exc
    else: raise AssertionError('accepted: '+word)


def scene(geometry='(curves (file "fur.hair") (variation .2))', extra=''):
    return SCENE.replace('{geometry}', geometry).replace('{extra}', extra)


with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
    folder = Path(tmp)
    build(folder)
    refuse(scene('(curves (file "a") (width 0))'), 'width')
    refuse(scene('(curves (file "a")) (radius 2)'), 'exclusive')
    refuse(scene(extra=' (ior 1.5)'), 'without ior')
    refuse(scene().replace('0.3)', '0.2)', 1), 'v0.3')
    file = folder/'Scene.alaya'
    g = read_graph(parse(scene()), file)
    write_graph(g, file)
    assert read_graph(parse(file.read_text()), file) == g, 'round trip'
    # A ball of fur from an octahedron
    p = [(.7, 0, 1), (-.7, 0, 1), (0, .7, 1), (0, -.7, 1), (0, 0, 1.7), (0, 0, .3)]
    f = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    write_hair(folder/'fur.hair', grow(p, f, count=20000, length=.4, radius=.005, curl=.03))
    cpu = picture(folder, scene(), 'cpu')
    bare = picture(folder, scene('(radius 1) (sdf (sphere (radius .01)))'), 'cpu')
    assert sum(abs(a-b) for a, b in zip(cpu, bare)) > .02*sum(cpu), 'the fur is visible'
    others = ['reference']+[k for k in ('cuda', 'metal') if k in sys.argv]
    for name in others:
        other = picture(folder, scene(), name)
        mean = [sum(q[c::3])/len(q)*3 for q in (cpu, other) for c in range(3)]
        rms = (sum((a-b)**2 for a, b in zip(cpu, other))/len(cpu))**.5
        print(name, 'mean', *('%.4f' % m for m in mean), 'RMS difference %.4f' % rms)
        assert all(abs(a-b) < .01*a for a, b in zip(mean[:3], mean[3:])), name
    for gpu in others[1:]:
        # A diverged warp must not add samples twice, nor bands of pixels overlap: that gives bright dashes on the smooth floor.
        large = scene().replace('(height 160) (spp 256)', '(height 640) (spp 256)')
        q = picture(folder, large, gpu)
        n, rows = 640, 640
        grey = [sum(q[(rows-1-y)*n*3+x*3:(rows-1-y)*n*3+x*3+3]) for y in range(rows) for x in range(n)]   # .pfm is bottom up
        dashes = 0
        for i in range(3*n, (rows-3)*n, 32):
            bright = 0
            for j in range(i, i+32):
                near = sorted(grey[j+k*n] for k in (-3, -2, -1, 1, 2, 3))
                bright += grey[j] > near[-1]+3*(near[-1]-near[0])+.01*near[-1]
            dashes += bright >= 6
        print(gpu, 'dashes:', dashes)
        assert dashes == 0, 'samples added twice'
print('PASS hair')
