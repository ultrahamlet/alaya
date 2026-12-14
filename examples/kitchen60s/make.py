#!/usr/bin/env python3
"""Generate a 1960s American kitchen: one OBJ per material and Kitchen60s.alaya."""
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent

# name: (linear RGB, roughness, metallic)
MATERIALS = {
    "wall": ((.80, .66, .34), .92, 0), "ceiling": ((.78, .76, .70), .92, 0),
    "tile_w": ((.74, .72, .66), .35, 0), "tile_k": ((.028, .028, .032), .35, 0),
    "aqua": ((.13, .50, .48), .38, 0), "enamel": ((.82, .80, .72), .28, 0),
    "counter": ((.72, .60, .50), .45, 0), "chrome": ((.78, .79, .80), .16, 1),
    "black": ((.018, .018, .02), .30, 0), "red": ((.55, .035, .02), .34, 0),
    "formica": ((.80, .36, .22), .30, 0), "wood": ((.32, .14, .05), .55, 0),
    "yellow": ((.85, .55, .05), .35, 0), "green": ((.13, .30, .04), .55, 0),
    "brass": ((.85, .55, .18), .25, 1), "curtain": ((.62, .05, .04), .90, 0),
    "linen": ((.82, .80, .74), .90, 0), "orange": ((.90, .26, .01), .50, 0),
    "leaf": ((.05, .17, .04), .80, 0), "copper": ((.75, .28, .14), .28, 1),
}
meshes = {name: ([], []) for name in MATERIALS}


def add(mat, verts, faces):
    vs, fs = meshes[mat]
    base = len(vs)
    vs.extend(verts)
    fs.extend([[base + i for i in f] for f in faces])


def box(mat, x0, x1, y0, y1, z0, z1):
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    add(mat, v, [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4),
                 (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)])


def rounded(mat, x0, x1, y0, y1, z0, z1, r, n=8):
    """Box with rounded edges: a sphere whose octants are pushed to the corners."""
    centre = ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)
    half = ((x1-x0)/2-r, (y1-y0)/2-r, (z1-z0)/2-r)
    lat = [(math.pi/2*i/n, -1) for i in range(-n, 1)] + [(math.pi/2*i/n, 1) for i in range(n+1)]
    lon = [(math.pi/2*(q+i/n), q) for q in range(4) for i in range(n+1)]
    signs = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    verts = []
    for a, sz in lat:
        for b, q in lon:
            sx, sy = signs[q]
            verts.append((centre[0]+sx*half[0]+r*math.cos(a)*math.cos(b),
                          centre[1]+sy*half[1]+r*math.cos(a)*math.sin(b),
                          centre[2]+sz*half[2]+r*math.sin(a)))
    w, h = len(lon), len(lat)
    faces = [(j*w+i, j*w+(i+1) % w, (j+1)*w+(i+1) % w, (j+1)*w+i)
             for j in range(h-1) for i in range(w)]
    faces += [tuple(range(w-1, -1, -1)), tuple(range((h-1)*w, h*w))]
    add(mat, verts, faces)


def tube(mat, a, b, r, r2=None, n=24, caps=True):
    """Cylinder or cone frustum from point a to point b."""
    r2 = r if r2 is None else r2
    d = [b[i]-a[i] for i in range(3)]
    length = math.sqrt(sum(x*x for x in d))
    d = [x/length for x in d]
    t = (0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0)
    u = [d[1]*t[2]-d[2]*t[1], d[2]*t[0]-d[0]*t[2], d[0]*t[1]-d[1]*t[0]]
    m = math.sqrt(sum(x*x for x in u))
    u = [x/m for x in u]
    v = [d[1]*u[2]-d[2]*u[1], d[2]*u[0]-d[0]*u[2], d[0]*u[1]-d[1]*u[0]]
    verts = []
    for p, radius in ((a, r), (b, r2)):
        for i in range(n):
            c, s = math.cos(2*math.pi*i/n), math.sin(2*math.pi*i/n)
            verts.append(tuple(p[k]+radius*(c*u[k]+s*v[k]) for k in range(3)))
    add(mat, verts, [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)])
    if caps:
        add(mat, verts[:n], [tuple(range(n-1, -1, -1))])
        add(mat, verts[n:], [tuple(range(n))])


def ball(mat, c, rx, ry=None, rz=None):
    ry, rz = ry or rx, rz or rx
    n, m = 28, 16
    verts = [(c[0]+rx*math.sin(math.pi*j/m)*math.cos(2*math.pi*i/n),
              c[1]+ry*math.sin(math.pi*j/m)*math.sin(2*math.pi*i/n),
              c[2]-rz*math.cos(math.pi*j/m)) for j in range(1, m) for i in range(n)]
    verts += [(c[0], c[1], c[2]-rz), (c[0], c[1], c[2]+rz)]
    faces = [(j*n+i, j*n+(i+1) % n, (j+1)*n+(i+1) % n, (j+1)*n+i)
             for j in range(m-2) for i in range(n)]
    faces += [((m-1)*n, (i+1) % n, i) for i in range(n)]
    faces += [((m-1)*n+1, (m-2)*n+i, (m-2)*n+(i+1) % n) for i in range(n)]
    add(mat, verts, faces)


def path(mat, points, r):
    for a, b in zip(points, points[1:]):
        tube(mat, a, b, r, n=14, caps=False)
    for p in points:
        ball(mat, p, r)


# --- room: back wall with a window, side walls, ceiling, checkerboard floor ---
WX0, WX1, WZ0, WZ1 = -.85, .55, 1.22, 2.22
box("wall", -2.5, WX0, 0, .12, 0, 2.85)
box("wall", WX1, 2.5, 0, .12, 0, 2.85)
box("wall", WX0, WX1, 0, .12, 0, WZ0)
box("wall", WX0, WX1, 0, .12, WZ1, 2.85)
box("wall", -2.52, -2.4, -5, 0, 0, 2.85)
box("wall", 2.4, 2.52, -5, 0, 0, 2.85)
box("ceiling", -2.5, 2.5, -5, .12, 2.85, 2.95)
T = .3
for i in range(16):
    for j in range(17):
        x, y = -2.4+i*T, -5+j*T
        box("tile_w" if (i+j) % 2 else "tile_k", x, min(x+T, 2.4), y, min(y+T, 0), 0, .012)

# --- window: frame, mullions, sill, curtains, garden outside ---
for x in (WX0, (WX0+WX1)/2, WX1):
    box("enamel", x-.03, x+.03, -.03, .06, WZ0, WZ1)
for z in (WZ0, (WZ0+WZ1)/2, WZ1):
    box("enamel", WX0-.03, WX1+.03, -.035, .065, z-.025, z+.025)
box("enamel", WX0-.08, WX1+.08, -.13, .02, WZ0-.06, WZ0-.025)
tube("brass", (WX0-.22, -.09, WZ1+.09), (WX1+.22, -.09, WZ1+.09), .014)
for side, x0 in ((-1, WX0-.2), (1, WX1-.12)):
    for k in range(5):
        x = x0+.075*k
        tube("curtain", (x, -.085-.018*(k % 2), WZ0+.05), (x, -.085-.018*(k % 2), WZ1+.08), .048, .04)
    box("linen", x0-.05, x0+.36, -.17, -.12, 1.55, 1.60)
for k in range(9):
    tube("curtain" if k % 2 else "linen", (WX0+k*.175, -.08, WZ1+.09), (WX0+k*.175, -.08, WZ1-.10), .085, .07)
for x, y, z, r in ((-1.4, 2.4, 1.0, .65), (-.3, 3.2, 1.1, .8), (.9, 2.7, .9, .6)):
    ball("leaf", (x, y, z), r)
box("enamel", -2.0, 2.0, 1.9, 1.95, .7, 1.12)
# potted plant on the sill
tube("copper", (.3, -.07, WZ0-.025), (.3, -.07, WZ0+.09), .045, .062)
for dx, dz, r in ((0, .15, .06), (-.05, .12, .042), (.05, .13, .046)):
    ball("leaf", (.3+dx, -.07, WZ0+dz), r)


def cabinet(x0, x1, doors, depth=.62):
    """Base cabinet with drawer fronts, doors, chrome pulls and a counter top."""
    box("black", x0, x1, -depth+.07, 0, 0, .10)
    box("aqua", x0, x1, -depth, 0, .10, .86)
    w = (x1-x0)/doors
    for i in range(doors):
        a, b = x0+i*w+.02, x0+(i+1)*w-.02
        rounded("aqua", a, b, -depth-.025, -depth+.02, .68, .84, .012, 3)
        rounded("aqua", a, b, -depth-.025, -depth+.02, .13, .65, .012, 3)
        m = (a+b)/2
        tube("chrome", (m-.08, -depth-.05, .76), (m+.08, -depth-.05, .76), .012)
        hx = b-.05 if i % 2 == 0 else a+.05
        tube("chrome", (hx, -depth-.05, .42), (hx, -depth-.05, .58), .012)
    box("counter", x0-.005, x1+.005, -depth-.05, 0, .86, .91)
    box("chrome", x0-.006, x1+.006, -depth-.056, -depth-.049, .865, .905)
    box("aqua", x0, x1, -.035, 0, .91, 1.04)


cabinet(-1.22, .88, 4)
cabinet(1.72, 2.4, 1)

# --- sink under the window with a goose-neck tap ---
box("chrome", -.53, .23, -.53, -.11, .905, .918)
box("black", -.47, -.17, -.48, -.17, .916, .921)
box("black", -.11, .17, -.48, -.17, .916, .921)
path("chrome", [(-.14, -.075, .91), (-.14, -.075, 1.13), (-.14, -.11, 1.17),
                (-.14, -.22, 1.17), (-.14, -.26, 1.12)], .018)
for x in (-.28, 0):
    tube("chrome", (x, -.07, .91), (x, -.07, .97), .022)
    ball("enamel", (x, -.07, .985), .026)

# --- freestanding range with back panel, four burners and oven window ---
rounded("enamel", .93, 1.69, -.66, -.02, .06, .90, .025)
box("black", .97, 1.65, -.60, -.04, 0, .07)
box("chrome", .93, 1.69, -.665, -.02, .895, .915)
rounded("enamel", .93, 1.69, -.12, -.01, .90, 1.17, .03)
for x in (1.12, 1.50):
    for y in (-.50, -.26):
        tube("black", (x, y, .912), (x, y, .928), .095)
        tube("chrome", (x, y, .928), (x, y, .934), .045)
for i in range(5):
    x = 1.04+.135*i
    tube("black", (x, -.12, 1.07), (x, -.15, 1.07), .028)
    tube("chrome", (x, -.15, 1.07), (x, -.156, 1.07), .012)
rounded("enamel", .97, 1.65, -.69, -.64, .28, .80, .015, 3)
box("black", 1.07, 1.55, -.697, -.688, .40, .66)
tube("chrome", (1.03, -.73, .74), (1.59, -.73, .74), .018)
for x in (1.05, 1.57):
    tube("chrome", (x, -.73, .74), (x, -.69, .74), .012)
box("chrome", .99, 1.63, -.693, -.685, .14, .15)
# red kettle and a copper pan on the burners
ball("red", (1.12, -.50, 1.03), .11, .11, .095)
tube("chrome", (1.12, -.50, 1.115), (1.12, -.50, 1.13), .045)
ball("black", (1.12, -.50, 1.145), .022)
tube("chrome", (1.20, -.50, 1.04), (1.29, -.50, 1.11), .028, .014)
path("black", [(1.04, -.50, 1.10), (1.07, -.50, 1.20), (1.17, -.50, 1.20), (1.20, -.50, 1.10)], .014)
tube("copper", (1.50, -.26, .935), (1.50, -.26, 1.01), .105, .12)
tube("black", (1.60, -.30, .995), (1.80, -.40, 1.01), .016)

# --- hood and wall cabinets ---
add("copper", [(.93, -.50, 1.66), (1.69, -.50, 1.66), (1.69, 0, 1.66), (.93, 0, 1.66),
               (1.10, -.30, 1.90), (1.52, -.30, 1.90), (1.52, 0, 1.90), (1.10, 0, 1.90)],
    [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7)])
box("copper", 1.16, 1.46, -.24, 0, 1.90, 2.85)


def wall_cabinet(x0, x1, z0, z1, doors, depth=.36):
    box("aqua", x0, x1, -depth, 0, z0, z1)
    w = (x1-x0)/doors
    for i in range(doors):
        a, b = x0+i*w+.015, x0+(i+1)*w-.015
        rounded("aqua", a, b, -depth-.022, -depth+.02, z0+.02, z1-.02, .01, 3)
        hx = b-.045 if i % 2 == 0 else a+.045
        tube("chrome", (hx, -depth-.045, z0+.08), (hx, -depth-.045, z0+.24), .011)


wall_cabinet(1.72, 2.4, 1.56, 2.40, 2)
wall_cabinet(-2.3, -1.28, 1.98, 2.52, 2)
# open shelf with coloured canisters, left of the window
box("wood", -1.20, -.97, -.24, 0, 1.56, 1.59)
for x, mat, h in ((-1.135, "red", .18), (-1.03, "yellow", .13)):
    tube(mat, (x, -.12, 1.59), (x, -.12, 1.59+h), .048)
    tube("chrome", (x, -.12, 1.59+h), (x, -.12, 1.615+h), .05)

# --- round-shouldered refrigerator ---
rounded("enamel", -2.18, -1.34, -.72, -.03, .09, 1.90, .13, 10)
box("black", -2.10, -1.42, -.66, -.08, 0, .10)
box("black", -2.165, -1.355, -.7215, -.719, 1.45, 1.458)
for z0, z1 in ((1.51, 1.68), (1.02, 1.38)):
    path("chrome", [(-1.46, -.72, z0), (-1.46, -.775, z0+.025), (-1.46, -.775, z1-.025), (-1.46, -.72, z1)], .018)
box("chrome", -1.93, -1.66, -.728, -.72, 1.63, 1.66)

# --- counter clutter: toaster, bread box, percolator, canisters ---
rounded("chrome", -1.08, -.76, -.42, -.22, .915, 1.11, .065)
for y in (-.355, -.295):
    box("black", -1.01, -.83, y-.012, y+.012, 1.108, 1.113)
tube("black", (-1.095, -.32, 1.02), (-1.075, -.32, 1.02), .022)
rounded("red", .45, .82, -.36, -.08, .915, 1.12, .09)
tube("chrome", (.55, -.375, 1.0), (.72, -.375, 1.0), .009)
tube("chrome", (1.95, -.30, .91), (1.95, -.30, 1.19), .085, .058)
ball("chrome", (1.95, -.30, 1.19), .058, .058, .032)
ball("black", (1.95, -.30, 1.235), .022)
path("black", [(2.02, -.30, 1.15), (2.09, -.30, 1.12), (2.08, -.30, .98), (2.03, -.30, .95)], .012)
tube("chrome", (1.89, -.33, 1.10), (1.81, -.37, 1.18), .018, .01)
for x, h in ((2.17, .22), (2.31, .17)):
    tube("yellow", (x, -.16, .91), (x, -.16, .91+h), .06)
    tube("wood", (x, -.16, .91+h), (x, -.16, .935+h), .063)


# --- dinette: formica table on a chrome pedestal, two vinyl chairs ---
def disc(mat, x, y, z0, z1, r):
    tube(mat, (x, y, z0), (x, y, z1), r, n=64)


TX, TY = .30, -1.95
disc("chrome", TX, TY, .715, .755, .575)
disc("formica", TX, TY, .752, .765, .555)
tube("chrome", (TX, TY, .05), (TX, TY, .72), .048)
disc("chrome", TX, TY, .012, .05, .28)


def chair(cx, cy, angle):
    """angle points from the seat towards the backrest, in degrees."""
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))

    def at(f, side, z):
        return (cx+f*c-side*s, cy+f*s+side*c, z)

    disc("chrome", cx, cy, .43, .455, .215)
    tube("red", (cx, cy, .455), (cx, cy, .505), .21, .20, n=48)
    ball("red", (cx, cy, .503), .20, .20, .022)
    for f in (-.16, .16):
        for side in (-.16, .16):
            tube("chrome", at(f, side, .44), at(f*1.25, side*1.25, .012), .016)
    path("chrome", [at(.17, -.17, .44), at(.24, -.17, .72), at(.26, -.13, .96),
                    at(.26, .13, .96), at(.24, .17, .72), at(.17, .17, .44)], .017)
    for k in range(-3, 4):
        side = k*.048
        ball("red", at(.245-.002*k*k, side, .84), .042, .042, .105)


chair(-.45, -1.90, 172)
chair(.98, -1.62, 35)

# fruit bowl, cups and saucers, ketchup and sugar
tube("aqua", (TX+.02, TY+.05, .765), (TX+.02, TY+.05, .835), .075, .165, caps=False)
disc("aqua", TX+.02, TY+.05, .765, .775, .08)
for dx, dy, dz, mat, r in ((-.07, 0, .845, "orange", .055), (.05, .04, .85, "orange", .055),
                           (.03, -.06, .845, "red", .052), (-.02, .06, .885, "green", .05)):
    ball(mat, (TX+.02+dx, TY+.05+dy, dz), r)
path("yellow", [(TX-.06, TY+.01, .89), (TX+.01, TY-.03, .925), (TX+.10, TY-.02, .91)], .022)
for x, y in ((TX-.32, TY-.12), (TX+.32, TY+.02)):
    disc("enamel", x, y, .765, .775, .085)
    tube("enamel", (x, y, .775), (x, y, .845), .032, .045, caps=False)
    disc("wood", x, y, .822, .826, .041)
    path("enamel", [(x+.042, y, .828), (x+.07, y, .815), (x+.04, y, .792)], .007)
tube("red", (TX-.02, TY+.34, .765), (TX-.02, TY+.34, .90), .033)
tube("chrome", (TX-.02, TY+.34, .90), (TX-.02, TY+.34, .935), .02)
tube("enamel", (TX+.10, TY+.33, .765), (TX+.10, TY+.33, .855), .038)
ball("chrome", (TX+.10, TY+.33, .857), .038, .038, .022)

# --- pendant lamp over the table ---
tube("black", (TX, TY, 2.32), (TX, TY, 2.85), .008)
tube("yellow", (TX, TY, 2.30), (TX, TY, 2.10), .06, .24, n=48, caps=False)
ball("yellow", (TX, TY, 2.30), .062, .062, .03)

# --- sunburst clock above the window ---
CX, CZ = -.40, 2.58
tube("brass", (CX, 0, CZ), (CX, -.04, CZ), .11, n=40)
tube("enamel", (CX, -.04, CZ), (CX, -.048, CZ), .09, n=40)
for k in range(24):
    a = 2*math.pi*k/24
    far = .25 if k % 2 == 0 else .19
    end = (CX+far*math.cos(a), -.03, CZ+far*math.sin(a))
    tube("brass", (CX+.10*math.cos(a), -.03, CZ+.10*math.sin(a)), end, .007)
    ball("brass" if k % 2 == 0 else "wood", end, .016)
tube("black", (CX, -.053, CZ), (CX+.04, -.053, CZ+.04), .006)
tube("black", (CX, -.055, CZ), (CX-.07, -.055, CZ+.03), .005)

# --- wall telephone beside the window ---
rounded("red", -1.22, -1.04, -.08, 0, 1.17, 1.47, .035)
path("red", [(-1.20, -.11, 1.42), (-1.13, -.12, 1.45), (-1.06, -.11, 1.42)], .024)
tube("chrome", (-1.13, -.08, 1.27), (-1.13, -.09, 1.27), .048)
path("red", [(-1.21, -.10, 1.42), (-1.24, -.09, 1.22), (-1.17, -.08, 1.13), (-1.10, -.06, 1.18)], .006)

# --- output ---
lines = ["(scene (version 0.2)",
         "  (camera (from 0.25 -6.1 2.25) (at 0 -0.7 1.20) (up 0 0 1) (fov 49))",
         "  (render (height 1440) (spp 512) (depth 6))",
         '  (light "sun" (direction 0.35 -0.75 -0.55) (color 1 .86 .62) (intensity 3.2))',
         '  (light "lamp" (position 0.30 -1.95 2.12) (color 1 .76 .45) (intensity 4))',
         '  (light "fill" (position -1.2 -4.2 1.95) (color .92 .94 1) (intensity 9))',
         '  (light "soft" (position 0.9 -2.7 2.25) (color 1 .92 .80) (intensity 3.5))']
for name, (rgb, rough, metal) in MATERIALS.items():
    lines.append(f'  (material "{name}" (color {rgb[0]} {rgb[1]} {rgb[2]}) (roughness {rough}) (metallic {metal}))')
for name, (vs, fs) in meshes.items():
    if not fs:
        continue
    out = ["sm"] + ["v %.5f %.5f %.5f" % v for v in vs]
    out += ["f " + " ".join(str(i+1) for i in f) for f in fs]
    (HERE/f"{name}.obj").write_text("\n".join(out)+"\n")
    lines.append(f'  (object "o_{name}" (mesh "{name}.obj") (material "{name}"))')
(HERE/"Kitchen60s.alaya").write_text("\n".join(lines)+")\n")
