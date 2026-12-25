"""Snowy forest at dusk: one fir and one teddy bear, planted many times with (instance ..).
Run ../teddy/make.py and make.py first. 1 unit = 40 cm here. python3 forest.py [trees]"""
import math, re, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
TREES = int(sys.argv[1]) if len(sys.argv) > 1 else 1500
R = np.random.default_rng(12)
S = .25                                        # the scenes of make.py use 10 cm

def hair_points(name):                         # strands of equal length from a .hair file
    raw = (HERE/name).read_bytes(); n, m = np.frombuffer(raw, '<u4', 2, 4); flags = np.frombuffer(raw, '<u4', 1, 12)[0]
    seg = np.frombuffer(raw, '<u2', n, 128) if flags & 1 else np.full(n, np.frombuffer(raw, '<u4', 1, 16)[0])
    p = np.frombuffer(raw, '<f4', 3*m, 128+(2*n if flags & 1 else 0)).reshape(-1, 3); k = int(seg[0])+1
    assert (seg == k-1).all(); return p.reshape(n, k, 3)
def obj(name, v, f, smooth=True):
    with open(HERE/name, 'w') as o:
        o.write('sm\n' if smooth else ''); np.savetxt(o, v, 'v %.5f %.5f %.5f'); np.savetxt(o, np.asarray(f)+1, 'f %d %d %d')
def ico():
    a = (1+5**.5)/2; v = np.array([(-1, a, 0), (1, a, 0), (-1, -a, 0), (1, -a, 0), (0, -1, a), (0, 1, a), (0, -1, -a), (0, 1, -a), (a, 0, -1), (a, 0, 1), (-a, 0, -1), (-a, 0, 1)], float)
    f = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    v = list(v/np.linalg.norm(v[0])); mid = {}; g = []
    def m(i, j):
        k = (min(i, j), max(i, j))
        if k not in mid: q = v[i]+v[j]; mid[k] = len(v); v.append(q/np.linalg.norm(q))
        return mid[k]
    for a, b, c in f: x, y, z = m(a, b), m(b, c), m(c, a); g += [(a, x, z), (x, b, y), (z, y, c), (x, y, z)]
    return np.array(v), np.array(g)

# ---- snow lying on the fir: flat lumps where the needles are open to the sky
tip = hair_points('needles.hair')[:, 1]; tip = tip[R.permutation(len(tip))[:400000]]
cell = np.floor(tip[:, :2]/.16).astype(int); key = (cell[:, 0]+500)*1000+cell[:, 1]+500
layer = np.zeros(len(tip), int); order = np.lexsort((-tip[:, 2], key)); prev, top, n = -1, 0, 0
for i in order:                                # the highest needles of each column, and the next open layer
    if key[i] != prev: prev, top, n = key[i], tip[i, 2], 0
    if n == 0 and top-tip[i, 2] < .10: layer[i] = 1
    elif n == 0 and top-tip[i, 2] > 1.1: n = 1
top = tip[layer == 1]; top = top[R.permutation(len(top))[:26000]]
v, f = ico(); size = R.uniform(.05, .15, (len(top), 1))*np.array([[1.25, 1.25, .60]])
P = (v[None]*(1+.18*R.normal(size=(len(top), len(v), 1)))*size[:, None]+top[:, None]+(0, 0, .015)).reshape(-1, 3)
obj('fir_snow.obj', P, (f[None]+len(v)*np.arange(len(top))[:, None, None]).reshape(-1, 3))
print(len(top), 'lumps of snow on the fir')

# ---- ground
def wave(x, y, k, s): return np.sin(x*k+s)*np.cos(y*k*1.13-s*1.7)+.5*np.sin(x*k*2.3-y*k*1.9+s*3)
def ground(x, y):
    r = np.hypot(x, y); far = np.clip((r-13)/110, 0, 1)
    return .12+.05*wave(x, y, .35, 1.3)+far*(9*np.clip(y/90, -.25, 1)+2.6*wave(x, y, .055, .4)+1.2*wave(x, y, .13, 2.2)*np.clip(r/40, 0, 1))+np.where(r < 60, .018*wave(x, y, 2.1, .2), 0)
u = np.linspace(-1, 1, 701); u = 136*np.sign(u)*(.12*np.abs(u)+.88*np.abs(u)**2.6); X, Y = np.meshgrid(u, u, indexing='ij'); n = len(u)
Z = np.maximum(ground(X, Y), .03); i = np.arange(n*n).reshape(n, n); a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
obj('forest_ground.obj', np.stack([X, Y, Z], -1).reshape(-1, 3), np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]))
# The dome stays within 150 units of everything: beyond that the renderer would add its own day sky.
t, p = np.meshgrid(np.linspace(-.06, math.pi/2, 30), np.linspace(0, 2*math.pi, 97), indexing='ij'); m = t.shape[1]; i = np.arange(t.size).reshape(t.shape)
D = np.stack([np.cos(t)*np.cos(p)*138, np.cos(t)*np.sin(p)*138, np.sin(t)*100], -1).reshape(-1, 3); a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
obj('forest_sky.obj', D, np.concatenate([np.stack([a, c, b], 1), np.stack([a, d, c], 1)]))
star = R.normal(size=(1500, 3)); star[:, 2] = np.abs(star[:, 2])*.8+.12; star /= np.linalg.norm(star, axis=1, keepdims=True); star *= (136, 136, 98); q = 10**R.uniform(-1.6, -.95, (1500, 1, 1))
obj('forest_stars.obj', (star[:, None]+v[None]*q).reshape(-1, 3), (f[None]+len(v)*np.arange(1500)[:, None, None]).reshape(-1, 3))
eye = np.concatenate([v*.135+(s*.35, -1.05, 3.20) for s in (1, -1)]); obj('bear_eyes.obj', eye, np.concatenate([f, f+len(v)])); obj('bear_nose.obj', v*(.17, .10, .12)+(0, -1.28, 2.95), f)

# ---- where the firs stand: random darts, wider apart for larger trees, with the clearing and the view kept open
CAM, AT = np.array([2.0, -21.5, 3.5]), np.array([0, 0, 3.75])
spots, grid = [], {}
for _ in range(400000):
    if len(spots) == TREES: break
    r = math.sqrt(R.uniform(11.5**2, 127**2)); a = R.uniform(0, 2*math.pi); x, y = r*math.cos(a), r*math.sin(a)
    s = S*R.uniform(.55, 1.0)*(1.15 if R.random() < .75 else 1.9)*(1+.4*min(r/90, 1)); wide = 5.0*s
    if y < -8 and abs(x) < 7.5+wide-.16*(y+8): continue
    if math.hypot(x-CAM[0], y-CAM[1]) < 7+wide: continue
    cx, cy = int(x//6), int(y//6)
    if any(math.hypot(x-q[0], y-q[1]) < .72*(wide+q[3]) for i in range(-1, 2) for j in range(-1, 2) for q in grid.get((cx+i, cy+j), ())): continue
    q = (x, y, s, wide); spots.append(q); grid.setdefault((cx, cy), []).append(q)
print(len(spots), 'firs')

text = (HERE/'Xmas.alaya').read_text()
mats = [m for m in re.findall(r'^  \(material .*\)$', text, re.M)]
skip = 'skirt skirt_fur floor_a floor_b floor_c floor_gap wall ceiling trim dusk_flat town curtain softwindow_flat lampshade needles new_needles twig bark brass'.split()
deco = [(n, l) for n, l in re.findall(r'^  (?=\(object "o (\w+)")(.*)$', text, re.M) if n not in skip]
h0 = float(ground(np.array(0.), np.array(0.)))
out = [f'''; Written by forest.py. One fir and one bear are kept in memory; every instance is only a placement.
(scene (version 0.3)
  (camera (from {CAM[0]} {CAM[1]} {CAM[2]}) (at {AT[0]} {AT[1]} {AT[2]}) (up 0 0 1) (fov 32) (aperture .05) (focus 19.5))
  (render (height 1080) (spp 200) (depth 7) (aspect 1.7777778) (clamp 8))
  (grade (auto .11) (bloom .13) (vignette .28) (saturation 1.05))
  (light "moon" (position -62 -38 84) (color .50 .68 1) (intensity 5200))
  (light "lantern" (position 5 -15 4.5) (color 1 .66 .36) (intensity 34))''']
for i, l in enumerate(re.findall(r'\(light "l(\d+)" \(position ([-\d.]+) ([-\d.]+) ([-\d.]+)\) (\(color [^)]*\)) \(intensity ([\d.]+)\)\)', text)):
    if int(l[0]) >= 5: out.append(f'  (light "tree{l[0]}" (position {float(l[1])*S:.3f} {float(l[2])*S:.3f} {float(l[3])*S+h0:.3f}) {l[4]} (intensity {float(l[5])*S*S*2.2:.3f}))')
out += mats+['  (material "ground" (color .80 .84 .90) (roughness .75) (metallic 0))', '  (material "fir snow" (color .84 .87 .92) (roughness .8) (metallic 0))',
    '  (material "sky" (color .012 .032 .105) (roughness 1) (metallic 0) (shader "glow.lisp" (power 1) (far 0) (low .34 .16 .10) (z0 2) (z1 52)))',
    '  (material "stars" (color .85 .92 1) (roughness 1) (metallic 0) (shader "glow.lisp" (power 1.6) (far 0.02)))',
    '  (object "the ground" (material "ground") (mesh "forest_ground.obj"))', '  (object "the sky" (material "sky") (mesh "forest_sky.obj"))', '  (object "the stars" (material "stars") (mesh "forest_stars.obj"))',
    '  (object "the bark" (material "bark") (mesh "bark.obj"))', '  (object "the fir snow" (material "fir snow") (mesh "fir_snow.obj"))',
    '  (object "the needles" (material "needles") (curves (file "needles.hair") (variation .55)))', '  (object "the new needles" (material "new needles") (curves (file "new_needles.hair") (variation .45)))',
    '  (object "the twig" (material "twig") (curves (file "twig.hair") (variation .3)))']
out += ['  '+l for _, l in deco]
out.append(f'  (group "ornaments" (offset 0 0 {h0:.3f}) (scale {S}) (children {" ".join(chr(34)+"o "+n+chr(34) for n, _ in deco)}))')
out.append(f'  (group "fir" (offset 0 0 {h0-.02:.3f}) (scale {S}) (children "the bark" "the fir snow" "the needles" "the new needles" "the twig"))   ; the decorated tree')
for i, (x, y, s, _) in enumerate(spots):
    out.append(f'  (instance "fir {i}" (source "fir") (offset {x:.3f} {y:.3f} {float(ground(np.array(x), np.array(y)))-.25*s:.3f}) (rotate {R.normal()*1.6:.2f} {R.normal()*1.6:.2f} {R.uniform(0, 360):.1f}) (scale {s:.4f}))')
bears = [(a, r) for a, r in zip(np.linspace(-158, -22, 9), 5.4+.5*R.uniform(-1, 1, 9)) if abs(a+90) > 9]
def bear(name, kind, a, r, s):
    x, y = r*math.cos(math.radians(a)), r*math.sin(math.radians(a)); turn = a-90+R.uniform(-14, 14)  # -y of the bear looks at the tree
    if abs(a+90) < 40: turn = R.uniform(-32, 32)                    # some look at us
    return f'  ({kind} "{name}" (offset {x:.3f} {y:.3f} {float(ground(np.array(x), np.array(y)))-.02:.3f}) (rotate 0 0 {turn:.1f}) (scale {s:.4f})'
parts = [('skin', 'tskin', '(mesh "../teddy/body.obj")'), ('pale', 'tpale', '(mesh "../teddy/pale.obj")'), ('fur', 'tfur', '(curves (file "../teddy/body.hair") (variation .35))'),
         ('pale fur', 'tpfur', '(curves (file "../teddy/pale.hair") (variation .3))'), ('eyes', 'button', '(mesh "bear_eyes.obj")'), ('nose', 'nose', '(mesh "bear_nose.obj")')]
out += [f'  (object "bear {n}" (material "{m}") {g})' for n, m, g in parts]
out.append(bear('bear', 'group', *bears[0], .30)+' (children '+' '.join(f'"bear {n}"' for n, _, _ in parts)+'))')
for i, (a, r) in enumerate(bears[1:]): out.append(bear(f'bear {i}', 'instance', a, r, R.uniform(.22, .33))+' (source "bear"))')
(HERE/'Forest.alaya').write_text('\n'.join(out)+')\n')
print('Forest.alaya')
