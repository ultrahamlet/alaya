"""A long-haired orangutan plush: python3 examples/orangutan/make.py [SHARE]   (numpy and scikit-image)
Writes the .obj, .hair and .f32 files and Orangutan.alaya. SHARE < 1 grows fewer, thicker strands.
The strands are bent by their weight step by step and pushed out of the body, so long ones hang and drape."""
import math, struct, sys
from pathlib import Path
import numpy as np
from skimage.measure import marching_cubes
HERE = Path(__file__).resolve().parent
SHARE = float(sys.argv[1]) if len(sys.argv) > 1 else 1.
R = np.random.default_rng(4)
A = lambda *v: np.array(v, 'f4')

# --- the body: z up, looking along -y, sitting on z = 0. ('e', centre, radii) or ('c', from, to, radius, radius) ---
FURRY = [('e', (0, .05, 1.20), (.92, .78, 1.18)), ('e', (0, -.02, 2.0), (.80, .62, .55)), ('e', (0, -.10, 2.98), (.74, .66, .74)),
         ('c', (.62, 0, 2.18), (1.30, -.10, 2.42), .33, .27), ('c', (1.30, -.10, 2.42), (1.52, -.30, 3.30), .27, .19),      # raised arm
         ('c', (-.62, 0, 2.18), (-1.34, -.05, 1.35), .33, .28), ('c', (-1.34, -.05, 1.35), (-1.52, -.55, .52), .28, .19),    # resting arm
         ('c', (.48, -.25, .50), (.92, -1.02, .62), .42, .34), ('c', (.92, -1.02, .62), (.86, -1.38, .42), .34, .24),
         ('c', (-.48, -.25, .50), (-.92, -1.02, .62), .42, .34), ('c', (-.92, -1.02, .62), (-.86, -1.38, .42), .34, .24)]
SKIN = [('e', (0, -.60, 2.98), (.47, .22, .42)), ('e', (.19, -.66, 3.14), (.25, .19, .25)), ('e', (-.19, -.66, 3.14), (.25, .19, .25)),
        ('e', (0, -.80, 2.72), (.44, .36, .31)), ('e', (.77, -.16, 3.02), (.17, .09, .21)), ('e', (-.77, -.16, 3.02), (.17, .09, .21))]
SKIN += [('e', (1.55, -.36, 3.60), (.20, .11, .23)), ('c', (1.42, -.40, 3.52), (1.17, -.50, 3.66), .070, .058)]
for k in range(4):
    u = (k-1.5)*.118; top = .30-.035*abs(k-1.6)
    SKIN += [('c', (1.57+u, -.37, 3.74), (1.60+u*1.45, -.42, 3.78+top*.62), .050, .048), ('c', (1.60+u*1.45, -.42, 3.78+top*.62), (1.61+u*1.6, -.55, 3.80+top), .048, .044)]
    SKIN += [('c', (-1.55+u, -.82, .22), (-1.56+u*1.4, -1.10, .16), .050, .048), ('c', (-1.56+u*1.4, -1.10, .16), (-1.57+u*1.6, -1.30, .075), .048, .044)]
SKIN += [('e', (-1.54, -.70, .27), (.21, .24, .13)), ('c', (-1.40, -.72, .22), (-1.20, -.92, .085), .068, .056)]
for s in (1, -1):                               # feet are a second pair of hands, soles to the front
    SKIN += [('e', (.86*s, -1.58, .42), (.25, .13, .33)), ('c', (.70*s, -1.62, .40), (.50*s, -1.76, .58), .080, .066)]
    for k in range(4):
        u = (k-1.5)*.132; SKIN += [('c', (.88*s+u, -1.60, .66), (.89*s+u*1.35, -1.72, .90-.02*(k-1.5)**2), .056, .050)]


def part(q, p):
    if q[0] == 'e':
        v, r = p-A(*q[1]), A(*q[2]); a = np.linalg.norm(v/r, axis=-1); return a*(a-1)/np.maximum(np.linalg.norm(v/r**2, axis=-1), 1e-6)
    a, b = A(*q[1]), A(*q[2])-A(*q[1]); v = p-a; h = (v@b/(b@b)).clip(0, 1); return np.linalg.norm(v-h[..., None]*b, axis=-1)-(q[3]+(q[4]-q[3])*h)
def union(parts, p, k):
    d = part(parts[0], p)
    for q in parts[1:]:
        e = part(q, p); h = (.5+.5*(d-e)/k).clip(0, 1); d = d+(e-d)*h-k*h*(1-h)
    return d
def furry(p): return union(FURRY, p, .14)
def skin(p): return union(SKIN, p, .030)
def both(p): return np.minimum(furry(p), skin(p))
def slope(f, p, e=.004):
    g = sum(np.float32(s)[None]*f(p+e*A(*s))[:, None] for s in ((1, -1, -1), (-1, -1, 1), (-1, 1, -1), (1, 1, 1))); return g/np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
def unit(v): return v/np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)
def ramp(a, b, x): t = ((x-a)/(b-a)).clip(0, 1); return t*t*(3-2*t)

def surface(f, name, step=.02):
    lo, hi = A(-2.1, -2.1, -.1), A(2.2, 1.1, 4.4); axes = [np.arange(a, b, step, 'f4') for a, b in zip(lo, hi)]
    vol = np.stack([f(np.stack(np.meshgrid([x], axes[1], axes[2], indexing='ij'), -1)[0]) for x in axes[0]])
    v, t, _, _ = marching_cubes(vol, 0, spacing=(step,)*3); v = (v+lo).astype('f4')
    n = np.cross(v[t[:, 1]]-v[t[:, 0]], v[t[:, 2]]-v[t[:, 0]])
    if (n*slope(f, v[t].mean(1))).sum() < 0: t, n = t[:, ::-1], -n
    with (HERE/f'{name}.obj').open('w') as o:
        o.write('o x\nsm 1\n'); o.writelines('v %.5f %.5f %.5f\n' % tuple(p) for p in v); o.writelines('f %d %d %d\n' % tuple(q) for q in t+1)
    return v, t, np.linalg.norm(n, axis=1)
def roots(mesh, n, f, other):
    """Random points of a mesh with its normals, away from what the other surface hides."""
    v, t, area = mesh; i = np.searchsorted(np.cumsum(area), R.random(n)*area.sum()).clip(0, len(t)-1); a, b = R.random((2, n, 1)).astype('f4'); s = np.sqrt(a)
    p = v[t[i, 0]]*(1-s)+v[t[i, 1]]*s*(1-b)+v[t[i, 2]]*s*b; p = p[other(p) > -.004]; return p, slope(f, p)

def write(name, path, radius):
    """path: (strands, points, 3), radius: (strands, points). HAIR files store the diameter."""
    n, m, _ = path.shape
    with (HERE/f'{name}.hair').open('wb') as o:
        o.write(struct.pack('<4s4I5f88s', b'HAIR', n, n*m, 1 | 2 | 4, 0, 0, 0, 1, 1, 1, b'Alaya orangutan')); o.write(np.full(n, m-1, '<u2').tobytes()); o.write(path.astype('<f4').tobytes()); o.write((2*radius).astype('<f4').tobytes())
    print(f'{name:10} {n:9,} strands')

def drape(p, n, length, segments, spread, weight, comb=0., tuft=1, clump=0., wave=0.):
    """Strands of one tuft share a direction and a wave and close up toward the tip."""
    k = len(p)//tuft*tuft; p, n, length = p[:k], n[:k], length[:k]; comb = comb[:k] if np.ndim(comb) else comb; g = k//tuft
    own = lambda s, c: (np.repeat(R.normal(size=(g, c)), tuft, 0)*.8+R.normal(size=(k, c))*.45).astype('f4')*s
    v = unit(n+comb+own(spread, 3)); step = (length/segments)[:, None]; path = [p]; phase = np.repeat(R.random((g, 1))*6.283, tuft, 0)+R.normal(size=(k, 1))*.5
    side = unit(np.cross(n, A(.3, .2, 1))); turns = np.repeat(R.uniform(.7, 1.6, (g, 1)), tuft, 0)
    for i in range(1, segments+1):
        s = i/segments; v = unit(v+A(0, 0, -1)*weight*step*(1+1.5*s)+side*(np.cos(phase+turns*6.283*s)*wave*step*6).astype('f4')); q = path[-1]+v*step
        for _ in range(2):
            d = both(q)-(.012+.05*min(s*3, 1)*.6); d = np.minimum(d, 0); hit = np.nonzero(d < 0)[0]
            if len(hit): q[hit] -= d[hit, None]*slope(both, q[hit])
        q[:, 2] = np.maximum(q[:, 2], .012+.03*R.random(k)); v = unit(q-path[-1]); path.append(q)
    path = np.stack(path, 1)
    if tuft > 1:
        lead = path.reshape(g, tuft, segments+1, 3)[:, :1]; w = (clump*np.linspace(0, 1, segments+1)**1.3)[None, None, :, None]; path = (path.reshape(g, tuft, segments+1, 3)*(1-w)+lead*w).reshape(k, segments+1, 3)
    return path
def tufted(p, n, tuft, reach):
    """Groups random roots into tufts of neighbours."""
    cell = np.floor(p/reach).astype(int); o = np.lexsort((cell[:, 2], cell[:, 1], cell[:, 0])); return p[o], n[o]

body, bare = surface(furry, 'body'), surface(skin, 'skin', .0125)
# long hair
p, n = roots(body, int(400000*SHARE), furry, skin); p, n = tufted(p, n, 14, .055); d = skin(p); away = slope(skin, p)
base = np.where(p[:, 2] > 2.62, .62, .92); arm = np.abs(p[:, 0]) > 1.0; base = np.where(arm & (p[:, 2] > 1.0), .95, base); base = np.where((p[:, 2] < .95) & (p[:, 1] < -.6), .50, base)
length = (base*(.20+.80*ramp(.02, .55, d))*R.uniform(.72, 1.12, len(p))).astype('f4')
comb = away*(1.5*(1-ramp(.0, .35, d)))[:, None]+A(0, .25, .0)*((p[:, 2] > 3.0) & (np.abs(p[:, 0]) < .8))[:, None]
# the sides of the head: long locks that frame the face; only the face shortens and parts them, not the ears
side = ramp(.26, .50, np.abs(p[:, 0]))*ramp(2.50, 2.72, p[:, 2])*(np.abs(p[:, 0]) < .86); face = lambda q: union(SKIN[:4], q, .030); e = face(p)
length = (length*(1-side)+side*1.45*(.50+.50*ramp(.02, .30, e))*R.uniform(.75, 1.1, len(p))).astype('f4')
locks = slope(face, p)*(1.3*(1-ramp(.0, .35, e)))[:, None]+np.sign(p[:, :1])*A(.55, 0, 0)
comb = comb*(1-side[:, None])+locks*side[:, None]
hair = drape(p, n, length, 16, .30, 3.4, comb.astype('f4'), 14, .66, .20); thick = np.linspace(1, 0, 17)**.5*.8+.2
shade = np.repeat(R.random(len(hair)//14), 14)*.75+R.random(len(hair))*.25
COLOURS = [(.27, .032, .006), (.44, .060, .008), (.60, .100, .011), (.76, .170, .020)]; cut = [0, .22, .55, .84, 1.01]
for i in range(4):
    k = (shade >= cut[i]) & (shade < cut[i+1]); write(f'hair{i}', hair[k], np.broadcast_to(.0046*SHARE**-.5*thick, (k.sum(), 17)))
# short velvet on the face, the hands and the feet
p, n = roots(bare, int(420000*SHARE), skin, furry); velvet = drape(p, n, (.034*R.uniform(.7, 1.2, len(p))).astype('f4'), 3, .45, 1.)
write('velvet', velvet, np.broadcast_to(.0021*SHARE**-.5*A(1, .9, .7, .4), velvet.shape[:2]))

def front(x, z):
    """y of the face at (x, z), seen from the front."""
    y = np.full(np.shape(x), -1.6, 'f4')
    for _ in range(80): y = y+.8*skin(np.stack([x, y, z], -1).astype('f4'))
    return y
x = np.array([.185, -.185]); z = np.full(2, 3.10); y = front(x, z); eye = np.stack([x, y-.022, z, np.full(2, .128)], -1); eye.astype('<f4').tofile(HERE/'eyes.f32')
pupil = eye+(0, -.068, .004, -.054); pupil.astype('<f4').tofile(HERE/'pupils.f32')
x = np.array([.060, -.060]); z = np.full(2, 2.885); np.stack([x, front(x, z)-.018, z, np.full(2, .046)], -1).astype('<f4').tofile(HERE/'nostrils.f32')
x = np.linspace(-.25, .25, 150); z = 2.63+1.2*x**2; np.stack([x, front(x, z)-.046, z, np.full(150, .017)], -1).astype('<f4').tofile(HERE/'mouth.f32')      # a stitched smile
# a backdrop that curves up, just above the ground of the renderer
r, y0, z0 = 9., 3., .006; prof = [(-30., z0), (y0, z0)]+[(y0+r*math.sin(a), z0+r-r*math.cos(a)) for a in np.linspace(0, math.pi/2, 41)[1:]]+[(y0+r, 24.)]
with (HERE/'backdrop.obj').open('w') as o:
    o.write('o x\nsm 1\n'); o.writelines(f'v {x} {y:.5f} {z:.5f}\n' for y, z in prof for x in (-30, 30)); o.writelines(f'f {2*i+1} {2*i+2} {2*i+4}\nf {2*i+1} {2*i+4} {2*i+3}\n' for i in range(len(prof)-1))
fur = '\n'.join(f'''  (material "hair {i}" (color {c[0]} {c[1]} {c[2]}) (roughness .30) (metallic 0))
  (object "long hair {i}" (material "hair {i}") (curves (file "hair{i}.hair") (variation .25)))''' for i, c in enumerate(COLOURS))
(HERE/'Orangutan.alaya').write_text(f'''; Written by make.py, which also writes the .obj, .hair and .f32 files.
(scene (version 0.3)
  (camera (from 1.5 -12.2 2.9) (at .08 -.3 2.02) (up 0 0 1) (fov 25.5) (aperture .04) (focus 11.2))
  (render (height 2000) (spp 768) (depth 12) (aspect .9) (clamp 8))
  (grade (auto .24) (saturation 1.08) (vignette .14) (bloom .04))
  (light "key" (position -6 -8 9) (color 1 .94 .86) (intensity 480) (rect 4 4) (at 0 0 2))
  (light "fill" (position 8 -8 4) (color .90 .95 1) (intensity 150) (rect 4 5) (at 0 0 2))
  (light "back" (position 5 5.5 8.5) (color 1 .92 .80) (intensity 480) (rect 3 3) (at 0 0 2.4) (visible 0))
  (material "under hair" (color .16 .035 .008) (roughness .9) (metallic 0))
  (material "felt" (color .34 .17 .095) (roughness .9) (metallic 0))
  (material "velvet" (color .60 .29 .155) (roughness .42) (metallic 0))
  (material "iris" (color .13 .045 .012) (roughness .07) (metallic 0))
  (material "black" (color .006 .005 .005) (roughness .07) (metallic 0))
  (material "nostril" (color .035 .018 .012) (roughness .5) (metallic 0))
  (material "thread" (color .07 .025 .012) (roughness .5) (metallic 0))
  (material "paper" (color .50 .53 .50) (roughness .8) (metallic 0))
  (object "backdrop" (material "paper") (mesh "backdrop.obj"))
  (object "body" (material "under hair") (mesh "body.obj"))
  (object "face and hands" (material "felt") (mesh "skin.obj"))
  (object "velvet pile" (material "velvet") (curves (file "velvet.hair") (variation .2)))
  (object "mouth" (material "thread") (spheres (file "mouth.f32")))
  (object "eyes" (material "iris") (spheres (file "eyes.f32")))
  (object "pupils" (material "black") (spheres (file "pupils.f32")))
  (object "nostrils" (material "nostril") (spheres (file "nostrils.f32")))
{fur})
''')
