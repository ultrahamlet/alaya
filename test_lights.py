"""Area lights: sampling, scene language and pictures. Needs SBCL and dr_sbcl. `python3 test_lights.py cuda optix` also tests those backends."""
import array, math, os, subprocess, sys, tempfile
from pathlib import Path
from fur import grow, write_hair
from graph import read_graph, write_graph
from scene_ir import parse

ROOT = Path(__file__).resolve().parent
CHECK = r"""
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
using namespace std;
#define ALAYA_DEVICE 1
#include "path.h"
void need(bool ok, const char *what) { if (!ok) { printf("FAIL %s\n", what); exit(1); } }
int main() {
  unsigned s = 4711;
  const F n = {0, 0, 1}, o = {0, 0, 0};
  // The light reaching a matte surface has a closed form for the sphere and the disk above it.
  const double want[3] = {0, 9. / (9 + .49), .8};   // times intensity / distance^2; light 0 is a rectangle
  for (int i = 0; i < 3; i++) {
    double sampled = 0, found = 0, pdf = 0; const int count = 4000000;
    for (int k = 0; k < count; k++) {
      const LightRay q = lightRay(i, o, s);
      if (q.fall > 0) sampled += q.power.x * q.fall * fmaxf(0, q.l.z) / count;
      const F d = sampleAxis(n, sqrt(rand01(s)), 6.2831853f * rand01(s));
      const LightHit h = hitLight(o, d, 1e8f, false);
      if (h.index == i) { found += h.radiance.x * 3.14159265 / count; pdf += h.pdf * 3.14159265 / d.z / count; }
      if (k < 1000 && q.fall > 0) {   // a sampled ray finds the light, with the same density and distance
        const LightHit b = hitLight(o, q.l, 1e8f, false);
        if (b.index != i) continue;   // seen past an edge of another light or missed by rounding
        need(fabs(b.pdf / q.pdf - 1) < .02f && fabs(b.dist / q.end - 1) < .02f, "density of a sampled ray");
        need(fabs(q.power.x * q.fall * q.pdf / b.radiance.x - 1) < .02f, "radiance");
      }
    }
    const double d2 = i == 1 ? 9 : i == 2 ? 16 : 0;
    printf("light %d: %.4f sampled, %.4f found by chance, density integrates to %.4f%s", i, sampled, found, pdf, i ? "" : "\n");
    if (i) printf(", exact %.4f\n", want[i] * 10 / d2);
    need(fabs(found / sampled - 1) < .02, "two ways to the same light"); need(fabs(pdf - 1) < .02, "density");
    if (i) need(fabs(sampled / (want[i] * 10 / d2) - 1) < .005, "exact value");
  }
  // On shiny surfaces the weighted sum of both ways has the same mean as each way alone.
  for (float rough : {.1f, .3f, .8f}) for (int i = 0; i < 3; i++) {
    const Mat a = {{.8f, .6f, .4f}, rough, rough < .5f ? 1.f : 0.f, 0};
    const F c = dLight(i).v, v = norm(F{-c.x + .15f, -c.y, c.z}); const float prob = .13f + .72f * a.metallic;
    double one = 0, both = 0; const int count = 3000000;
    for (int k = 0; k < count; k++) {
      const LightRay q = lightRay(i, o, s);
      if (q.fall > 0 && q.l.z > 0) {
        const Eval e = evaluateBSDF(a, n, v, q.l, prob);
        const double w = e.weight.x * q.power.x * q.fall; one += w / count; both += w * lightShare(q.pdf, e.pdf) / count;
      }
      const float u = rand01(s), phi = rand01(s) * 6.2831853f; F d;
      if (rand01(s) < prob) {
        const float al = rough * rough; const F h = sampleAxis(n, sqrt((1 - u) / (1 + (al * al - 1) * u)), phi);
        if (dp(v, h) <= 0) continue; d = h * (2 * dp(v, h)) - v;
      } else d = sampleAxis(n, sqrt(u), phi);
      if (d.z <= 0) continue;
      const Eval e = evaluateBSDF(a, n, v, d, prob); const LightHit h = hitLight(o, d, 1e8f, false);
      if (h.index == i) both += e.weight.x / e.pdf * h.radiance.x * bounceShare(e.pdf, h.pdf) / count;
    }
    printf("roughness %.1f, light %d: %.4f from the light alone, %.4f combined\n", rough, i, one, both);
    need(fabs(both / one - 1) < .02, "combined estimate");
  }
}
"""
LIGHTS = """
 (light "a" (position -3 0 2) (color 1 1 1) (intensity 10) (rect 1.6 .8) (at 0 0 0))
 (light "b" (position 0 0 3) (color 1 1 1) (intensity 10) (disk .7) (at 0 0 0))
 (light "c" (position 2.4 0 3.2) (color 1 1 1) (intensity 10) (sphere .9))"""
FOG = """(defvar evenfog-shader)
(setq evenfog-shader (make-shader evenfog :keyword :volume (((density float) 0.1))
  (enter () (setvar t density) (setvar Cl (make-color 1 1 1)) (setvar Oi (make-color 1 1 1)) (setvar Ci (make-color 0 0 0)))))
(compile-shader evenfog-shader)
(append-shader evenfog-shader)
"""
MORE = """(volume "fog" (shader "evenfog.lisp" (density .05)) (min -3 -3 .12) (max 3 3 3) (steps 12) (shadow-steps 4))
 (material "stripes" (color .85 .8 .7) (roughness .4) (metallic 0) (shader "stripes.lisp" (frequency 2.5)))
 (material "wool" (color .6 .4 .2) (roughness .4) (metallic 0))
 (object "striped" (material "stripes") (radius 3) (offset 0 1.3 .8) (sdf (sphere (radius .7))))
 (object "fur" (material "wool") (offset 0 -1.2 .1) (curves (file "fur.hair")))"""
SCENE = """(scene (version 0.3)
 (camera (from 0 -7 3) (at 0 0 .9) (up 0 0 1) (fov 34)) (render (height 120) (spp {spp}) (depth 3) (aspect 1.5)){lights}
 (material "floor" (color .5 .5 .5) (roughness .7) (metallic 0))
 (material "metal" (color .8 .6 .4) (roughness .35) (metallic 1))
 (material "glass" (color .8 .9 1) (roughness .1) (metallic 0) (ior 1.5))
 {extra}
 (object "ground" (material "floor") (radius 9) (sdf (box (half 4 .05 4) (center 0 .05 0))))
 (object "ball" (material "metal") (radius 3) (offset -1 0 .8) (sdf (sphere (radius .7))))
 (object "drop" (material "glass") (radius 3) (offset 1 0 .8) (sdf (sphere (radius .6)))))"""


def scene(lights, spp=256, extra=''): return SCENE.format(lights=lights, spp=spp, extra=extra)
def light(more, at='position 0 -1 5', name='key'): return f'(light "{name}" ({at}) (color 1 .9 .8) (intensity 60) {more})'


def picture(folder, text, backend):
    file, out = folder/'Scene.alaya', folder/'out.pfm'
    file.write_text(text)
    run = subprocess.run([sys.executable, 'sdf_render.py', file, out], cwd=ROOT, stderr=subprocess.PIPE, text=True,
                         env={**os.environ, 'BACKEND': backend, 'ALAYA_STRICT_GPU': '1'})
    assert not run.returncode, run.stderr
    return array.array('f', out.read_bytes().split(b'\n', 3)[3])


def compare(a, b, size=12, w=180):
    """Relative difference of the means, and the largest one of blocks of pixels."""
    h = len(a)//3//w
    def block(p): return [sum(p[3*(y*w+x)+c] for y in range(j, j+size) for x in range(i, i+size) for c in range(3)) for j in range(0, h-size+1, size) for i in range(0, w-size+1, size)]
    p, q = block(a), block(b)
    return sum(b)/sum(a)-1, max(abs(x-y) for x, y in zip(p, q))/(sum(p)/len(p))


def refuse(text, word):
    try: read_graph(parse(text), ROOT/'x.alaya')
    except ValueError as exc: assert word in str(exc), exc
    else: raise AssertionError('accepted: '+word)


with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
    folder = Path(tmp)
    refuse(scene(light('(rect 1 1)')), 'needs (at')
    refuse(scene(light('(rect 1) (at 0 0 0)')), 'size')
    refuse(scene(light('(disk 1) (sphere 1) (at 0 0 0)')), 'one of rect')
    refuse(scene(light('(sphere 1)', 'direction 0 0 -1')), 'needs a position')
    refuse(scene(light('(visible 0)')), 'one of rect')
    refuse(scene(light('(sphere 1) (at 0 0 0)')), 'no at')
    refuse(scene(light('(disk 1) (at 0 -1 5)')), 'at the point')
    g = read_graph(parse(scene(LIGHTS+light('(rect 2 1) (at 0 0 0) (up 1 0 0) (visible 0)'))), folder/'x.alaya')
    write_graph(g, folder/'x.alaya')
    assert read_graph(parse((folder/'x.alaya').read_text()), folder/'x.alaya') == g, 'round trip'
    from accelerator import device_code
    from sdf_render import generate, vec, num
    (folder/'device.inc').write_text(device_code(read_graph(parse(scene(LIGHTS)), folder/'x.alaya'), generate, vec, num))
    (folder/'check.cpp').write_text(CHECK)
    subprocess.run(['c++', '-std=c++17', '-O2', '-I'+str(folder), '-I'+str(ROOT), folder/'check.cpp', '-o', folder/'check'], check=True)
    subprocess.run([folder/'check'], check=True)
    # A panel is the same as many small lamps with the cosine of its side.
    def lamps(n): return ''.join(light('(disk .002) (at %g %g 0) (visible 0)' % (x, y), f'position {x} {y} 5', f'k{i}').replace('intensity 60', f'intensity {60/n/n}')
                                 for i, (x, y) in enumerate(((2.4*(i+.5)/n-1.2, 1.6*(j+.5)/n-1.8) for i in range(n) for j in range(n))))
    panel = light('(rect 2.4 1.6) (at 0 -1 0) (visible 0)')
    # Without glass and metal: those see the panel, but hardly ever a tiny lamp.
    plain = lambda t: t.replace('(material "metal") (radius', '(material "floor") (radius').replace('(material "glass") (radius', '(material "floor") (radius').replace('(roughness .7)', '(roughness 1)')
    # A black room, because the panel also hides a part of the sky and the lamps do not.
    c = [(x, y, z) for x in (-30, 30) for y in (-30, 30) for z in (-1, 30)]
    (folder/'room.obj').write_text(''.join('v %d %d %d\n' % p for p in c)+''.join('f %d %d %d %d\n' % f for f in ((1, 2, 4, 3), (5, 6, 8, 7), (1, 2, 6, 5), (3, 4, 8, 7), (2, 4, 8, 6))))
    room = '(material "black" (color 0 0 0) (roughness 1) (metallic 0)) (object "room" (material "black") (mesh "room.obj"))'
    (folder/'evenfog.lisp').write_text(FOG)
    (folder/'stripes.lisp').write_text((ROOT/'examples/lisp/stripes.lisp').read_text())
    p = [(.5, 0, .5), (-.5, 0, .5), (0, .5, .5), (0, -.5, .5), (0, 0, 1), (0, 0, 0)]
    f = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    write_hair(folder/'fur.hair', grow(p, f, count=8000, length=.3, radius=.012, curl=.03))
    for what, more, n, spp in (('surfaces', '', 14, 64), ('with fibres, a DR shader and fog', MORE, 9, 96)):
        a, b = picture(folder, plain(scene(panel, extra=room+more)), 'cpu'), picture(folder, plain(scene(lamps(n), spp, room+more)), 'cpu')
        bias, worst = compare(a, b)
        print(f'panel and {n*n} lamps, {what}: mean {bias:+.4f}, blocks {worst:.4f}', flush=True)
        assert abs(bias) < .005 and worst < .05
    # All backends, with every kind of light
    text = scene(light('(rect 2.4 1.6) (at 0 0 0)')+light('(sphere .3)', 'position -2 -2 3', 's')+light('(disk .4) (at 0 0 0)', 'position 3 1 3', 'd')+light('', 'direction .3 .5 -1', 'sun').replace('60', '.5'), 1024, MORE)
    bare = text.replace(MORE.split('\n')[0], '')   # the reference backend has no volumes
    for what, names in (text, sys.argv[1:]), (bare, ['reference']):
        a = picture(folder, what, 'cpu') if names else None
        for name in names:
            bias, worst = compare(a, picture(folder, what, name))
            print(f'cpu and {name}: mean {bias:+.4f}, blocks {worst:.4f}', flush=True)
            assert abs(bias) < .01 and worst < .08
print('PASS lights')
