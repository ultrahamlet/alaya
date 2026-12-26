"""The bear of make.py with rainbow fur: python3 examples/teddy/rainbow.py [SHARE]
A material has one colour, so the strands are sorted into COLOURS objects by the height of their roots.
Writes rainbow_*.obj, rainbow_*.hair and Rainbow.alaya. SHARE < 1 grows fewer, thicker strands."""
import math
import random
import sys
from make import BODY, HERE, PALE, ellipsoids
from fur import grow, write_hair

SHARE = float(sys.argv[1]) if len(sys.argv) > 1 else 1.
COLOURS = 48
RAINBOW = [(.90, .030, .060), (.95, .20, .020), (.99, .47, .010), (.16, .66, .050), (.020, .55, .52), (.030, .17, .86), (.33, .050, .78), (.80, .060, .50)]
TOP, BOTTOM = 4.0, .10
rng = random.Random(8)


def place(p):
    """0 at the ears, 1 at the feet, with a gentle wave around the body."""
    x, y, z = p
    return (TOP-z+.10*math.sin(2.3*x+1.1*y+.5))/(TOP-BOTTOM)


def colour(t):
    t = min(max(t, 0), .9999)*(len(RAINBOW)-1)
    a, b, f = RAINBOW[int(t)], RAINBOW[int(t)+1], t-int(t)
    return [(math.sqrt(a[c])*(1-f)+math.sqrt(b[c])*f)**2 for c in range(3)]


def bin_of(t): return min(max(int(t*COLOURS), 0), COLOURS-1)


def write_obj(path, points, faces):
    used = {k: i+1 for i, k in enumerate(sorted({k for f in faces for k in f}))}
    with path.open('w') as f:
        f.write('o x\nsm 1\n')
        f.writelines('v %.5f %.5f %.5f\n' % points[k] for k in used)
        f.writelines('f %d %d %d\n' % tuple(used[k] for k in t) for t in faces)


def text(c): return ' '.join('%.4f' % x for x in c)


scene = []
points, faces = ellipsoids(BODY, BODY+PALE, 80, 144)
skin = [[] for _ in range(COLOURS)]
for f in faces: skin[bin_of(place([sum(points[k][c] for k in f)/3 for c in range(3)]))].append(f)
tuft = 12
strands = grow(points, faces, count=int(420000*SHARE), length=.27, radius=.0044*SHARE**-.5, curl=.030, turns=1.7, gravity=.30, clump=.55, spread=.30, tuft=tuft, seed=3)
fur = [[] for _ in range(COLOURS)]
for k, s in enumerate(strands):
    if k % tuft == 0: shift = rng.gauss(0, .012)       # a tuft keeps one shade, neighbours mix
    fur[bin_of(place(s[0][:3])+shift+rng.gauss(0, .006))].append(s)
for i in range(COLOURS):
    c = colour((i+.5)/COLOURS)
    if skin[i]:
        write_obj(HERE/f'rainbow_{i:02}.obj', points, skin[i])
        scene.append(f'  (material "skin {i}" (color {text([.45*x for x in c])}) (roughness .9) (metallic 0))\n  (object "body {i}" (material "skin {i}") (mesh "rainbow_{i:02}.obj"))')
    if fur[i]:
        write_hair(HERE/f'rainbow_{i:02}.hair', fur[i])
        scene.append(f'  (material "fur {i}" (color {text(c)}) (roughness .36) (metallic 0))\n  (object "strands {i}" (material "fur {i}") (curves (file "rainbow_{i:02}.hair") (variation .22)))')
points, faces = ellipsoids(PALE, BODY+PALE)
write_obj(HERE/'rainbow_pale.obj', points, faces)
write_hair(HERE/'rainbow_pale.hair', grow(points, faces, count=int(170000*SHARE), length=.13, radius=.0034*SHARE**-.5, curl=.016, turns=1.4, gravity=.25, clump=.15, spread=.30, seed=5))
# A backdrop that curves up behind the bear, so that there is no horizon.
R, Y = 9., 3.
Z = .012                                            # just above the ground of the renderer
profile = [(-30., Z), (Y, Z)]+[(Y+R*math.sin(a), Z+R-R*math.cos(a)) for a in (math.pi/2*i/40 for i in range(1, 41))]+[(Y+R, 24.)]
P = [(x, y, z) for y, z in profile for x in (-30., 30.)]
write_obj(HERE/'rainbow_backdrop.obj', P, [t for i in range(len(profile)-1) for t in ((2*i, 2*i+1, 2*i+3), (2*i, 2*i+3, 2*i+2))])
(HERE/'Rainbow.alaya').write_text('''; Written by rainbow.py, which also writes the .obj and .hair files.
(scene (version 0.3)
  (camera (from 2.3 -10.6 3.3) (at 0 -.3 1.98) (up 0 0 1) (fov 27) (aperture .04) (focus 9.9))
  (render (height 2000) (spp 512) (depth 12) (aspect .9) (clamp 8))
  (grade (auto .34) (saturation 1.18) (vignette .12) (bloom .04))
  (light "key" (position -6 -8 9) (color 1 .95 .88) (intensity 420) (rect 4 4) (at 0 0 2))
  (light "fill" (position 8 -7 4) (color 1 .97 .93) (intensity 170) (rect 4 5) (at 0 0 2))
  (light "back" (position 4.5 5.5 8.5) (color 1 .95 .88) (intensity 320) (rect 3 3) (at 0 0 2.4) (visible 0))
  (material "paleskin" (color .92 .68 .42) (roughness .9) (metallic 0))
  (material "pale fur" (color .96 .54 .27) (roughness .38) (metallic 0))
  (material "button" (color .012 .010 .010) (roughness .10) (metallic 0))
  (material "nose" (color .035 .022 .026) (roughness .30) (metallic 0))
  (material "paper" (color .80 .72 .66) (roughness .8) (metallic 0))
  (object "backdrop" (material "paper") (mesh "rainbow_backdrop.obj"))
  (object "muzzle" (material "paleskin") (mesh "rainbow_pale.obj"))
  (object "pale fur on it" (material "pale fur") (curves (file "rainbow_pale.hair") (variation .15)))
  (object "eyes" (material "button") (radius 4)
    (sdf (union (sphere (radius .135) (center .35 3.20 1.05)) (sphere (radius .135) (center -.35 3.20 1.05)))))
  (object "nose tip" (material "nose") (radius 4) (sdf (ellipsoid (radii .17 .12 .10) (center 0 2.95 1.28))))
%s)
''' % '\n'.join(scene))
print(len(strands), 'coloured strands')
