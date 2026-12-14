#!/usr/bin/env python3
"""Generate a large tropical fish tank: one OBJ per material and Aquarium.alaya.

The renderer only writes 3:4 portrait frames, so the camera lies on its side
(up = +X). Rotate the result 90 degrees clockwise to get a 4:3 picture.
"""
import math
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
rng = random.Random(7)
MATERIALS, meshes = {}, {}
# materials with an index of refraction; water-filled tank, so bubbles are < 1
GLASS = {"pane": 1.5, "bubble": .75}


def material(name, rgb, rough=.6, metal=0):
    MATERIALS[name] = (rgb, rough, metal)
    meshes[name] = ([], [])
    return name


for name, rgb, rough, metal in [
    ("frame", (.012, .012, .015), .3, 0), ("cabinet", (.09, .035, .012), .45, 0),
    ("brass", (.8, .55, .2), .25, 1), ("room", (.022, .028, .05), .9, 0),
    ("sand1", (.72, .55, .30), .9, 0), ("sand2", (.45, .30, .16), .9, 0),
    ("sand3", (.80, .74, .62), .9, 0), ("rock", (.10, .085, .085), .9, 0),
    ("rock2", (.17, .12, .09), .9, 0), ("wood", (.13, .055, .018), .8, 0),
    ("leaf1", (.04, .30, .05), .5, 0), ("leaf2", (.16, .42, .02), .5, 0),
    ("leafred", (.42, .04, .05), .5, 0), ("coralred", (.80, .05, .03), .55, 0),
    ("coralpink", (.90, .18, .34), .55, 0), ("coralpurple", (.28, .06, .55), .55, 0),
    ("coralgold", (.90, .48, .02), .55, 0), ("anemone", (.45, .80, .35), .4, 0),
    ("orange", (.95, .20, .005), .38, 0), ("white", (.86, .86, .84), .38, 0),
    ("black", (.008, .008, .01), .25, 0), ("blue", (.008, .07, .72), .32, .15),
    ("yellow", (.95, .66, .005), .38, 0), ("silver", (.62, .66, .72), .22, .75),
    ("neon", (.0, .75, .95), .22, .5), ("red", (.75, .015, .01), .35, 0),
    ("bubble", (1, 1, 1), .02, 0), ("pane", (.96, .99, .98), .02, 0),
]:
    material(name, rgb, rough, metal)


def add(mat, verts, faces):
    vs, fs = meshes[mat]
    base = len(vs)
    vs.extend(verts)
    fs.extend([[base + i for i in f] for f in faces])


def box(mat, x0, x1, y0, y1, z0, z1):
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    add(mat, v, [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4),
                 (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)])


def loft(mat, rings):
    n = len(rings[0])
    add(mat, [p for r in rings for p in r],
        [(j*n+i, j*n+(i+1) % n, (j+1)*n+(i+1) % n, (j+1)*n+i)
         for j in range(len(rings)-1) for i in range(n)])


def ball(mat, c, rx, ry=None, rz=None, n=16, m=10, lump=0.):
    ry, rz = ry or rx, rz or rx
    rings = []
    for j in range(m+1):
        a = math.pi*(j/m-.5)
        ring = []
        for i in range(n):
            b = 2*math.pi*i/n
            k = 1 + (rng.uniform(-lump, lump) if 0 < j < m else 0)
            ring.append((c[0]+k*rx*math.cos(a)*math.cos(b),
                         c[1]+k*ry*math.cos(a)*math.sin(b), c[2]+k*rz*math.sin(a)))
        rings.append(ring)
    loft(mat, rings)


def tube(mat, points, radii, n=8):
    """Smooth tube through a list of points."""
    rings = []
    for k, p in enumerate(points):
        a, b = points[max(k-1, 0)], points[min(k+1, len(points)-1)]
        d = [b[i]-a[i] for i in range(3)]
        m = math.sqrt(sum(x*x for x in d)) or 1
        d = [x/m for x in d]
        t = (0, 1, 0) if abs(d[1]) < .9 else (1, 0, 0)
        u = [d[1]*t[2]-d[2]*t[1], d[2]*t[0]-d[0]*t[2], d[0]*t[1]-d[1]*t[0]]
        m = math.sqrt(sum(x*x for x in u))
        u = [x/m for x in u]
        v = [d[1]*u[2]-d[2]*u[1], d[2]*u[0]-d[0]*u[2], d[0]*u[1]-d[1]*u[0]]
        rings.append([tuple(p[i]+radii[k]*(math.cos(2*math.pi*j/n)*u[i]+math.sin(2*math.pi*j/n)*v[i])
                            for i in range(3)) for j in range(n)])
    loft(mat, rings)
    ball(mat, points[-1], radii[-1], n=8, m=5)


# ---------------------------------------------------------------- room and tank
W, FRONT, BACK, Z0, Z1 = 3.1, -1.0, 1.0, 1.0, 4.35
box("room", -7, 7, 1.5, 1.6, 0, 8)
box("cabinet", -W-.06, W+.06, FRONT-.06, BACK+.06, 0, Z0-.08)
for i in range(4):
    a = -W+i*W/2
    box("cabinet", a+.08, a+W/2-.08, FRONT-.10, FRONT-.05, .12, Z0-.22)
    hx = a+W/2-.2 if i % 2 == 0 else a+.2
    tube("brass", [(hx, FRONT-.14, .38), (hx, FRONT-.14, .62)], [.018, .018])
for z0, z1 in ((Z0-.08, Z0+.06), (Z1, Z1+.14)):
    box("frame", -W-.08, W+.08, FRONT-.08, FRONT+.02, z0, z1)
    for x in (-W-.08, W):
        box("frame", x, x+.08, FRONT, BACK+.08, z0, z1)
for x in (-W-.08, W+.01):
    for y in (FRONT-.08, BACK):
        box("frame", x, x+.07, y, y+.07, Z0, Z1)
box("frame", -W-.1, W+.1, FRONT-.1, BACK+.1, Z1+.14, Z1+.34)

# front glass: a closed slab, so refraction goes in and out
box("pane", -W, W, FRONT-.06, FRONT-.04, Z0+.06, Z1)

# water: a back panel shading from deep navy to bright turquoise at the surface
BANDS = 48
for i in range(BANDS):
    t = (i/(BANDS-1))**1.7
    name = material(f"water{i:02d}", (round(.002+.02*t, 4), round(.018+.34*t, 4),
                                      round(.075+.52*t, 4)), .95)
    box(name, -W, W, BACK, BACK+.05, Z0+(Z1-Z0)*i/BANDS, Z0+(Z1-Z0)*(i+1)/BANDS)


def floor(x, y):
    return Z0 + .20 + .16*(y+1)/2 + .09*math.sin(1.7*x+.5) * math.cos(1.3*y)


nx, ny = 90, 30
add("sand1", [(-W+2*W*i/nx, FRONT+2*j/ny, floor(-W+2*W*i/nx, FRONT+2*j/ny))
              for j in range(ny+1) for i in range(nx+1)],
    [(j*(nx+1)+i, j*(nx+1)+i+1, (j+1)*(nx+1)+i+1, (j+1)*(nx+1)+i)
     for j in range(ny) for i in range(nx)])
# close the front of the bed right up to its surface
edge = [-W+2*W*i/nx for i in range(nx+1)]
add("sand2", [(x, FRONT, Z0) for x in edge]+[(x, FRONT, floor(x, FRONT)) for x in edge],
    [(i, i+1, nx+2+i, nx+1+i) for i in range(nx)])
for _ in range(2600):
    x, y = rng.uniform(-W+.03, W-.03), rng.uniform(FRONT+.03, BACK-.03)
    r = rng.uniform(.016, .038)
    ball(rng.choice(["sand1", "sand2", "sand3"]), (x, y, floor(x, y)), r, r, r*.7, n=7, m=4)
# front face of the gravel bed
for _ in range(900):
    x = rng.uniform(-W+.03, W-.03)
    z = rng.uniform(Z0+.04, floor(x, FRONT))
    ball(rng.choice(["sand1", "sand2", "sand3"]), (x, FRONT+.02, z), rng.uniform(.018, .035), n=7, m=4)

# ---------------------------------------------------------------- hardscape
for x, y, rx, ry, rz in [(-2.35, .45, .62, .45, .75), (-1.75, .55, .42, .35, .46), (-2.7, 0, .36, .3, .34),
                         (2.25, .45, .72, .45, .58), (1.62, .25, .40, .32, .30), (2.75, .1, .34, .35, .80),
                         (.25, .6, .55, .32, .30), (-.3, .5, .30, .25, .20)]:
    ball(rng.choice(["rock", "rock2"]), (x, y, floor(x, y)+rz*.35), rx, ry, rz, n=28, m=18, lump=.09)


def limb(mat, p, direction, r, length, depth):
    pts, q, d = [p], p, list(direction)
    for _ in range(3):
        d = [d[0]+rng.uniform(-.25, .25), d[1]+rng.uniform(-.15, .15), d[2]+.12]
        m = math.sqrt(sum(v*v for v in d))
        d = [v/m for v in d]
        q = tuple(q[i]+d[i]*length/3 for i in range(3))
        pts.append(q)
    tube(mat, pts, [r, r*.9, r*.8, r*.68])
    if depth:
        for side in (-1, 1):
            nd = (d[0]+side*rng.uniform(.4, .8), d[1]+rng.uniform(-.3, .3), d[2]+rng.uniform(0, .4))
            limb(mat, pts[rng.choice((2, 3))], nd, r*.68, length*.78, depth-1)


def coral(mat, x, y, size, z=None):
    z = floor(x, y) if z is None else z
    for dx in (-.35, 0, .35):
        limb(mat, (x+dx*size*.3, y, z), (dx, 0, 1), .06*size, .42*size, 3)


coral("coralred", -2.30, .15, 1.15, 1.75)
coral("coralpink", 1.55, .05, .85)
coral("coralpurple", 2.45, -.05, 1.0, 1.55)
coral("coralgold", -1.45, .45, .75)
# brain corals
for mat, x, y, r in (("coralgold", 1.05, -.35, .22), ("coralpurple", -.95, .25, .2)):
    ball(mat, (x, y, floor(x, y)+r*.4), r, r, r*.75, n=40, m=24, lump=.07)
# driftwood arch
arch = [(-.9, .55, floor(-.9, .55)), (-.55, .45, 1.85), (-.05, .35, 2.12), (.45, .4, 1.95),
        (.85, .5, 1.65), (1.2, .55, floor(1.2, .55))]
tube("wood", arch, [.15, .12, .10, .09, .075, .06], n=14)
for a, b, c in [(1, (-.8, .5, 2.35), (-.85, .55, 2.7)), (2, (.15, .3, 2.45), (.45, .3, 2.62)),
                (3, (.75, .25, 2.1), (1.05, .2, 2.3))]:
    tube("wood", [arch[a], b, c], [.07, .045, .02])


def blade(mat, x, y, height, width, sway, phase):
    z = floor(x, y)-.03
    verts = []
    for k in range(13):
        t = k/12
        cx = x + sway*t*t + .06*math.sin(5*t+phase)*t
        cy = y + .07*math.sin(4*t+phase*1.7)*t
        a = phase + 2.2*t
        w = width*(1-t**3)*.5 + .003
        verts += [(cx-w*math.cos(a), cy-w*math.sin(a), z+height*t),
                  (cx+w*math.cos(a), cy+w*math.sin(a), z+height*t)]
    add(mat, verts, [(2*k, 2*k+1, 2*k+3, 2*k+2) for k in range(12)])


for cx, cy, count, hmin, hmax, mat in [(-2.75, .7, 26, 1.4, 2.6, "leaf1"), (2.85, .65, 30, 1.6, 2.8, "leaf1"),
                                       (1.0, .75, 16, .8, 1.7, "leaf2"), (-1.25, .75, 14, .9, 1.8, "leaf2"),
                                       (-.4, .8, 9, .6, 1.1, "leafred"), (1.9, -.55, 10, .25, .55, "leaf2"),
                                       (-1.9, -.6, 12, .2, .5, "leaf1")]:
    for _ in range(count):
        blade(mat, cx+rng.uniform(-.28, .28), cy+rng.uniform(-.14, .14),
              rng.uniform(hmin, hmax), rng.uniform(.06, .10), rng.uniform(-.3, .3), rng.uniform(0, 6.3))

# anemone where the clownfish live
AX, AY = .35, -.30
ball("coralpink", (AX, AY, floor(AX, AY)+.08), .30, .24, .14)
for _ in range(150):
    a, r = rng.uniform(0, 6.283), math.sqrt(rng.random())*.27
    p = (AX+r*math.cos(a), AY+r*.8*math.sin(a), floor(AX, AY)+.18-r*r*.6)
    lean = (r*math.cos(a)*.9, r*math.sin(a)*.6)
    length = rng.uniform(.18, .34)
    phase = rng.uniform(0, 6.3)
    pts = [(p[0]+lean[0]*t+.04*math.sin(4*t+phase)*t, p[1]+lean[1]*t, p[2]+length*t) for t in (0, .33, .66, 1)]
    tube("anemone", pts, [.017, .015, .013, .016], n=6)

# ---------------------------------------------------------------- fish
def outline(t):
    """Body half-height from tail (t=0) to nose (t=1), as a fraction of the maximum."""
    pts = [(0, .17), (.1, .24), (.25, .55), (.45, .93), (.62, 1.0), (.78, .86), (.9, .60), (.97, .34), (1, .06)]
    for (a, va), (b, vb) in zip(pts, pts[1:]):
        if t <= b:
            return va+(vb-va)*(t-a)/(b-a)
    return .06


def fish(pos, length, heading, pitch, depth, thick, body, bands=(), fin=None, tail=None,
         tall=0., stripe=None, belly=None):
    """heading: degrees about Z, 0 = facing +X. depth/thick are fractions of length."""
    ch, sh = math.cos(math.radians(heading)), math.sin(math.radians(heading))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))

    def at(f, side, up):
        f, up = f*cp-up*sp, f*sp+up*cp
        return (pos[0]+f*ch-side*sh, pos[1]+f*sh+side*ch, pos[2]+up)

    H, B = depth*length/2, thick*length/2
    N, M = 48, 28

    def surface(t, a, lift=1.0):
        h = outline(t)
        return at((t-.5)*length, lift*B*h**.8*math.cos(a), lift*H*h*math.sin(a))

    for j in range(N):
        t0, t1 = j/N, (j+1)/N
        for i in range(M):
            a0, a1 = 2*math.pi*i/M, 2*math.pi*(i+1)/M
            mid, angle = (t0+t1)/2, (a0+a1)/2
            mat = body
            for lo, hi, colour in bands:
                if lo <= mid < hi:
                    mat = colour
            if stripe and .18 < mid < .86 and .05 < math.sin(angle) < .45:
                mat = stripe
            if belly and math.sin(angle) < -.35 and mid < .6:
                mat = belly
            add(mat, [surface(t0, a0), surface(t0, a1), surface(t1, a1), surface(t1, a0)], [(0, 1, 2, 3)])
    fin, tail = fin or body, tail or fin or body

    def sheet(mat, pts):
        for _ in range(3):  # round the corners of the fin outline
            pts = [(a[0]*w+b[0]*(1-w), a[1]*w+b[1]*(1-w))
                   for a, b in zip(pts, pts[1:]+pts[:1]) for w in (.75, .25)]
        add(mat, [at(f*length, 0, u*length) for f, u in pts], [tuple(range(len(pts)))])

    half = depth/2
    sheet(tail, [(-.46, .03), (-.56, .14*(1+depth)), (-.70, .17*(1+depth)), (-.64, 0),
                 (-.70, -.17*(1+depth)), (-.56, -.14*(1+depth)), (-.46, -.03)])
    for s in (1, -1):
        sheet(fin, [(.18, s*half*.95), (.04, s*(half+.11+tall)), (-.14-tall*.6, s*(half+.10+tall*1.4)),
                    (-.20, s*(half*.66)), (-.34, s*half*.30), (-.10, s*half*.6)])
    for s in (1, -1):
        add(fin, [at(.14*length, s*B*.9, -.02*length), at(-.02*length, s*(B+.11*length), -.09*length),
                  at(-.05*length, s*(B+.07*length), .01*length)], [(0, 1, 2)])
        t = .86
        e = at((t-.5)*length, s*B*outline(t)**.8*.93, H*outline(t)*.22)
        ball("white", e, length*.040, n=14, m=9)
        ball("black", at((t-.5)*length+.006*length, s*(B*outline(t)**.8*.93+.028*length),
                         H*outline(t)*.22), length*.024, n=12, m=8)


def clownfish(pos, length, heading, pitch=0):
    fish(pos, length, heading, pitch, .44, .22, "orange",
         bands=[(.22, .25, "black"), (.25, .32, "white"), (.32, .35, "black"), (.50, .53, "black"),
                (.53, .61, "white"), (.61, .64, "black"), (.74, .77, "black"), (.77, .84, "white"),
                (.84, .87, "black")])


def tang(pos, length, heading, pitch=0, yellow=False):
    if yellow:
        fish(pos, length, heading, pitch, .66, .15, "yellow", tall=.04)
    else:
        fish(pos, length, heading, pitch, .56, .16, "blue", tail="yellow",
             stripe="black", tall=.01)


def angelfish(pos, length, heading, pitch=0):
    fish(pos, length, heading, pitch, .80, .14, "silver", fin="silver", tail="yellow", tall=.17,
         bands=[(.16, .25, "black"), (.43, .53, "black"), (.71, .79, "black")])


def neon(pos, length, heading, pitch=0):
    fish(pos, length, heading, pitch, .28, .17, "silver", stripe="neon", belly="red", fin="white")


angelfish((-1.45, -.25, 3.15), .80, 8, -4)
angelfish((-.55, .25, 2.75), .55, 20, 3)
tang((1.25, -.35, 2.95), .95, 172, 4)
tang((2.15, .0, 2.40), .62, 195, -6)
tang((-1.60, -.50, 2.05), .68, -12, 6, yellow=True)
tang((-2.35, -.35, 2.60), .45, 20, 0, yellow=True)
clownfish((.05, -.55, 1.95), .48, 15, 6)
clownfish((.72, -.42, 1.82), .38, 165, -5)
clownfish((.42, -.15, 2.10), .26, -25, 10)
for _ in range(34):
    neon((rng.gauss(.45, .55), rng.uniform(-.2, .55), rng.gauss(3.55, .20)),
         rng.uniform(.17, .23), 180+rng.uniform(-14, 14), rng.uniform(-9, 9))

# bubble columns
for x, y, count in ((2.0, .7, 46), (-1.9, .75, 34)):
    z = floor(x, y)+.1
    for k in range(count):
        t = k/count
        ball("bubble", (x+.11*math.sin(9*t+x)*(.3+t)+rng.uniform(-.04, .04), y+rng.uniform(-.06, .06),
                        z+(Z1-.08-z)*t+rng.uniform(-.03, .03)), rng.uniform(.014, .024)+.018*t, n=12, m=8)

# ---------------------------------------------------------------- output
lines = ["(scene (version 0.2)",
         "  (camera (from 0 -12.4 2.45) (at 0 0 2.35) (up 1 0 0) (fov 33))",
         "  (render (height 1600) (spp 512) (depth 4))",
         '  (light "front" (direction -0.25 0.8 -0.55) (color 1 .97 .92) (intensity 1.3))']
for i, (x, y, power) in enumerate(((-1.9, -.45, 7), (0, -.35, 6), (1.9, -.45, 7), (0, .55, 2.5))):
    lines.append(f'  (light "lid{i}" (position {x} {y} {Z1-.12}) (color .80 .93 1) (intensity {power}))')
for name, (rgb, rough, metal) in MATERIALS.items():
    lines.append(f'  (material "{name}" (color {rgb[0]} {rgb[1]} {rgb[2]}) (roughness {rough}) (metallic {metal})'
                 + (f' (ior {GLASS[name]})' if name in GLASS else '') + ')')
for name, (vs, fs) in meshes.items():
    if not fs:
        continue
    out = ["sm"] + ["v %.4f %.4f %.4f" % v for v in vs]
    out += ["f " + " ".join(str(i+1) for i in f) for f in fs]
    (HERE/f"{name}.obj").write_text("\n".join(out)+"\n")
    lines.append(f'  (object "o_{name}" (mesh "{name}.obj") (material "{name}"))')
(HERE/"Aquarium.alaya").write_text("\n".join(lines)+")\n")
