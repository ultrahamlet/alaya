"""Instances: copies share meshes and curves. `python3 test_instances.py cuda optix` also tests those backends."""
import array, os, random, subprocess, sys, tempfile, time
from pathlib import Path
from fur import grow, write_hair
from graph import Curves, read_graph, write_graph
from scene_ir import parse

ROOT = Path(__file__).resolve().parent
HEAD = """(scene (version 0.3)
 (camera (from 0 -9 4) (at 0 0 .8) (up 0 0 1) (fov 40))
 (render (height 240) (spp SPP) (depth 4) (aspect 1.5))
 (light "key" (position -3 -5 6) (color 1 1 1) (intensity 90))
 (light "sun" (direction .3 .5 -1) (color 1 .9 .8) (intensity 1))
 (material "red" (color .7 .2 .1) (roughness .3) (metallic 0))
 (material "green" (color .1 .5 .2) (roughness .5) (metallic 0))
 (material "glass" (color .8 .9 1) (roughness .1) (metallic 0) (ior 1.5))
 (object "ground" (material "green") (mesh "plane.obj"))
"""
PLANT = """ (object "body" (material "red") (mesh "body.obj") (scale .5))
 (object "fur" (material "red") (curves (file "fur.hair") (variation .2)) (scale .5))
 (object "ball" (material "glass") (offset 0 0 1.1) (radius 1) (sdf (sphere (radius .25))))
 (instance "small" (source "body") (material "green") (offset .5 0 .4) (rotate 20 0 40) (scale .2))
 (group "plant" (offset 0 2 0) (rotate 0 0 10) (children "body" "fur" "ball" "small"))
"""

def copies(n):
    r = random.Random(5)
    return ''.join(f' (instance "c{i}" (source "plant") (offset {r.uniform(-4, 4)} {r.uniform(-3, 6)} 0) (rotate {r.uniform(-15, 15)} 0 {r.uniform(0, 360)}) (scale {r.uniform(.4, 1.3)}))\n' for i in range(n))

def scene(body, spp=64): return HEAD.replace('SPP', str(spp))+body+')'

def picture(folder, text, backend, **env):
    file, out = folder/'Scene.alaya', folder/'out.pfm'
    file.write_text(text)
    run = subprocess.run([sys.executable, 'sdf_render.py', file, out], cwd=ROOT, stderr=subprocess.PIPE, text=True,
                         env={**os.environ, 'BACKEND': backend, 'ALAYA_STRICT_GPU': '1', **env})
    assert not run.returncode, run.stderr
    log = run.stderr
    return array.array('f', out.read_bytes().split(b'\n', 3)[3]), log

def refuse(body, word):
    try: read_graph(parse(scene(body)), ROOT/'x.alaya')
    except ValueError as exc: assert word in str(exc), exc
    else: raise AssertionError('accepted: '+word)

def compare(a, b):
    n = len(a)
    return sum(b)/sum(a)-1, (sum((x-y)**2 for x, y in zip(a, b))/n)**.5/(sum(a)/n)

with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
    folder = Path(tmp)
    refuse(PLANT+' (instance "a" (source "nothing"))', 'nothing')
    refuse(PLANT+' (instance "a" (source "plant") (material "red"))', 'no material')
    refuse(PLANT+' (instance "a" (source "small"))', 'object or group')
    refuse(PLANT+' (instance "a" (source "loop")) (group "loop" (children "a"))', 'cyclic')
    refuse(PLANT+' (instance "a" (source "fur") (material "glass"))', 'without ior')
    refuse(PLANT+''.join(f' (group "g{i}" (children {" ".join(chr(34)+f"g{i}{k}"+chr(34) for k in "abc")}))' +
           ''.join(f' (instance "g{i}{k}" (source "{"plant" if not i else f"g{i-1}"}"))' for k in 'abc') for i in range(30)), 'too many')
    # The same shapes with and without sharing
    g = read_graph(parse(scene(PLANT+copies(3))), folder/'x.alaya')
    shapes, parts, placed = g.split()
    assert len(parts) == 1 and len(parts[0]) == 3 and len(placed) == 4 and len(shapes) == 1+4, (len(parts), len(placed), len(shapes))
    whole = list(shapes)+[(w.compose(t), m or mat, d) for w, m, k in placed for t, mat, d in parts[k]]
    key = lambda x: (str(x[2]), x[1], *(round(v, 9) for v in (*x[0].offset, *sum(x[0].rot, ()), x[0].scale)))
    assert sorted(map(key, whole)) == sorted(map(key, g.flatten())), 'split and flatten differ'
    write_graph(g, folder/'x.alaya')
    assert read_graph(parse((folder/'x.alaya').read_text()), folder/'x.alaya') == g, 'round trip'
    p = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (0, 0, 2), (0, 0, .1)]
    f = [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)]
    (folder/'body.obj').write_text('sm\n'+''.join('v %g %g %g\n' % v for v in p)+''.join('f %d %d %d\n' % tuple(i+1 for i in t) for t in f))
    (folder/'plane.obj').write_text('v -9 -9 0.01\nv 9 -9 0.01\nv 9 9 0.01\nv -9 9 0.01\nf 1 2 3 4\n')
    write_hair(folder/'fur.hair', grow(p, f, count=4000, length=.5, radius=.012, curl=.03))
    bare = PLANT.replace(' (object "fur" (material "red") (curves (file "fur.hair") (variation .2)) (scale .5))\n', '').replace(' "fur"', '')
    for what, body in ('mesh, fibres, SDF', PLANT+copies(25)), ('mesh and SDF', bare+copies(25)), ('mesh only', bare.replace('"plant" (offset', '"q" (offset').replace(' "ball" "small"', ' "small"')+copies(25).replace('"plant"', '"body"')):
        # The random numbers are the same, so only paths that split at a fibre or an edge differ.
        for name, env in [('cpu', {}), ('cpu', {'ALAYA_SCALAR': '1'}), ('reference', {}), *((x, {}) for x in sys.argv[1:])]:
            a, _ = picture(folder, scene(body), name, ALAYA_DRAW_OUT='1', **env)
            b, log = picture(folder, scene(body), name, **env)
            assert 'copies of 1 shared' in log, log
            bias, rms = compare(a, b)
            print(f'{what}, {name}{" scalar" if env else ""}: mean {bias:+.5f}, RMS {rms:.4f}', flush=True)
            assert abs(bias) < .003 and rms < .06, 'pictures differ'
print('PASS instances')
