"""Shinden-zukuri OBJ generator for the Alaya2 renderer (Z-up, meters).

Emits a single .obj: all vertices first, then faces grouped by material
(`o m<k>_name`). Materials follow geometry.hpp colors[]:
 m0 wood  m1 dark/bark  m2 red(lacquer)  m3 white(plaster/shoji)
 m4 tile(dark water)    m5 ridge         m6 stone   m9 door(brown)
"""
import math

# ---- per-object PARTS (interleaved verts+faces per logical object) -------
# Each primitive call becomes one OBJ object group; write_obj translates the
# part-local indices to global ones, so render.cpp's face indexing is unchanged.
PARTS = []          # list of {mat, verts:[(x,y,z)], faces:[local idx-tuples]}
_cur = None


def _start(mat):
    global _cur
    if _cur is not None and (_cur["verts"] or _cur["faces"]):
        PARTS.append(_cur)          # safety: never silently lose a pending part
    _cur = {"mat": mat, "verts": [], "faces": []}


def _pv(x, y, z):
    _cur["verts"].append((float(x), float(y), float(z)))
    return len(_cur["verts"])            # 1-based within the part


def _q(a, b, c, d):                       # quad into current part (world coords)
    i, j, k, l = _pv(*a), _pv(*b), _pv(*c), _pv(*d)
    _cur["faces"].append((i, j, k, l))


def _finish():
    global _cur
    if _cur is not None and (_cur["verts"] or _cur["faces"]):
        PARTS.append(_cur)
    _cur = None


# ---- primitives ----------------------------------------------------------
def quad(mat, a, b, c, d):
    _start(mat); _q(a, b, c, d); _finish()


def add_box(mat, cx, cy, cz, sx, sy, sz):
    _start(mat)
    x0, x1 = cx - sx / 2, cx + sx / 2
    y0, y1 = cy - sy / 2, cy + sy / 2
    z0, z1 = cz - sz / 2, cz + sz / 2
    _q((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1))  # +X
    _q((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1))  # -X
    _q((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1))  # +Y
    _q((x1, y0, z0), (x0, y0, z0), (x0, y0, z1), (x1, y0, z1))  # -Y
    _q((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1))  # +Z top
    _q((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0))  # -Z bot
    _finish()


def add_cyl(mat, cx, cy, z0, z1, r, segs=16):
    _start(mat)
    b0, t0 = [], []
    for s in range(segs):
        a = 2 * math.pi * s / segs
        x, y = cx + r * math.cos(a), cy + r * math.sin(a)
        b0.append(_pv(x, y, z0)); t0.append(_pv(x, y, z1))
    for s in range(segs):
        s2 = (s + 1) % segs
        _cur["faces"].append((b0[s], b0[s2], t0[s2], t0[s]))   # side
    _cur["faces"].append(tuple(reversed(b0)))                  # bottom cap
    _cur["faces"].append(tuple(t0))                            # top cap
    _finish()


def add_grid(mat, P, nu, nv):
    """P(u,v)->(x,y,z); one part = the whole surface."""
    _start(mat)
    for i in range(nu):
        u0, u1 = i / nu, (i + 1) / nu
        for j in range(nv):
            v0, v1 = j / nv, (j + 1) / nv
            _q(P(u0, v0), P(u1, v0), P(u1, v1), P(u0, v1))
    _finish()


def add_disc(mat, cx, cy, z, r, segs=24):
    _start(mat)
    ring = [_pv(cx + r * math.cos(2 * math.pi * s / segs),
                cy + r * math.sin(2 * math.pi * s / segs), z) for s in range(segs)]
    _cur["faces"].append(tuple(ring))
    _finish()


def write_obj(path):
    n = 0; fc = 0; gbase = 0
    with open(path, "w") as f:
        for part in PARTS:
            f.write("o m%d_p\n" % part["mat"])
            for (x, y, z) in part["verts"]:
                f.write("v %.4f %.4f %.4f\n" % (x, y, z))
            for tri in part["faces"]:
                f.write("f " + " ".join(str(i + gbase) for i in tri) + "\n")
            gbase += len(part["verts"]); n += len(part["verts"]); fc += len(part["faces"])
    return n, fc


def bbox():
    xs = []; ys = []; zs = []
    for part in PARTS:
        for (x, y, z) in part["verts"]:
            xs.append(x); ys.append(y); zs.append(z)
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


# ---- scene constants (meters, Z-up) -------------------------------------
DECK_Z = 0.70          # raised wooden floor top
COL_TOP = 2.90         # column head (beam underside)
WALL_X = (-5.4, 5.4)   # main-hall wall footprint X
WALL_Y = (-2.0, 4.0)   # main-hall wall footprint Y (faces pond at -Y)
PLAT_X = (-6.8, 6.8)   # platform / engawa outer extent X
PLAT_Y = (-3.4, 5.0)   # platform / engawa outer extent Y
POND_C = (0.0, -15.0); POND_A = 15.0; POND_B = 9.0; WATER_Z = 0.05


def build_pond():
    # convex super-ellipse water surface + stone rim ring
    n = 48
    pts = []
    for s in range(n):
        t = 2 * math.pi * s / n
        ct, st = math.cos(t), math.sin(t)
        e = 2.6  # super-ellipse exponent -> rounded rectangle
        x = POND_C[0] + POND_A * (1 if ct >= 0 else -1) * abs(ct) ** (2 / e)
        y = POND_C[1] + POND_B * (1 if st >= 0 else -1) * abs(st) ** (2 / e)
        pts.append((x, y))
    _start(11)
    idx = [_pv(x, y, WATER_Z) for (x, y) in pts]
    _cur["faces"].append(tuple(idx))   # one big water polygon = one part (m11)
    _finish()
    # stone rim: small boxes along the outline just outside the water
    for s in range(n):
        x0, y0 = pts[s]; x1, y1 = pts[(s + 1) % n]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        # push rim slightly outward from pond centre
        ox = (mx - POND_C[0]); oy = (my - POND_C[1])
        L = math.hypot(ox, oy) or 1.0
        rx, ry = mx + ox / L * 0.35, my + oy / L * 0.35
        ang = math.atan2(y1 - y0, x1 - x0)
        seglen = math.hypot(x1 - x0, y1 - y0) + 0.2
        add_box_rim(6, rx, ry, 0.14, seglen, ang)


def add_box_rim(mat, cx, cy, hgt, length, ang):
    # thin stone kerb segment oriented along `ang` (one part per segment)
    ca, sa = math.cos(ang), math.sin(ang)
    hx, hy = ca * length / 2, sa * length / 2
    wx, wy = -sa * 0.35, ca * 0.35
    base = [(cx - hx - wx, cy - hy - wy), (cx + hx - wx, cy + hy - wy),
            (cx + hx + wx, cy + hy + wy), (cx - hx + wx, cy - hy + wy)]
    _start(mat)
    bot = [_pv(x, y, 0.0) for (x, y) in base]
    top = [_pv(x, y, hgt) for (x, y) in base]
    _cur["faces"].append(tuple(bot))            # bottom (hidden)
    _cur["faces"].append(tuple(top))            # top
    for i in range(4):
        j = (i + 1) % 4
        _cur["faces"].append((bot[i], bot[j], top[j], top[i]))
    _finish()


def build_platform():
    # stone foundation (0 -> DECK_Z-0.12) then wooden deck slab
    fx0, fx1 = PLAT_X; fy0, fy1 = PLAT_Y
    add_box(6, (fx0 + fx1) / 2, (fy0 + fy1) / 2, (DECK_Z - 0.12) / 2,
            fx1 - fx0, fy1 - fy0, DECK_Z - 0.12)
    # deck top slab (wood), slightly inset lip
    add_box(9, (fx0 + fx1) / 2, (fy0 + fy1) / 2, DECK_Z - 0.06,
            fx1 - fx0 + 0.1, fy1 - fy0 + 0.1, 0.12)


def build_stairs():
    # south entrance steps from ground up to deck edge (y ~ PLAT_Y[0])
    w = 3.0; cx = 0.0; y_top = PLAT_Y[0]; rise = DECK_Z / 4; tread = 0.32
    for k in range(4):
        zt = DECK_Z - k * rise
        yt = y_top - k * tread
        add_box(6, cx, yt - tread / 2, zt - rise / 2, w, tread, rise)


def build_lawn():
    # large grass ground plane just above the analytic z=0 ground (fork m12)
    quad(12, (-80, -80, 0.01), (80, -80, 0.01), (80, 46, 0.01), (-80, 46, 0.01))


def build_ground_apron():
    # subtle stone gravel apron hugging the platform (m10 not loadable; use m6 thin)
    fx0, fx1 = PLAT_X; fy0, fy1 = PLAT_Y
    add_box(6, (fx0 + fx1) / 2, (fy0 + fy1) / 2, 0.02,
            (fx1 - fx0) + 3.0, (fy1 - fy0) + 3.0, 0.04)
WALL_XS = [-5.4, -2.7, 0.0, 2.7, 5.4]
ENG_S_XS = [-6.0, -3.0, 0.0, 3.0, 6.0]
COL_R = 0.16
BEAM_Z = COL_TOP - 0.12
WALL_TOP = 2.62


def build_columns():
    for x in WALL_XS:
        add_cyl(2, x, WALL_Y[0], DECK_Z, COL_TOP, COL_R)   # south wall line
        add_cyl(2, x, WALL_Y[1], DECK_Z, COL_TOP, COL_R)   # north wall line
    add_cyl(2, WALL_X[0], 1.0, DECK_Z, COL_TOP, COL_R)     # side mids
    add_cyl(2, WALL_X[1], 1.0, DECK_Z, COL_TOP, COL_R)
    for x in ENG_S_XS:                                     # engawa south posts
        add_cyl(2, x, PLAT_Y[0], DECK_Z, COL_TOP - 0.25, COL_R)
    for sx in (PLAT_X[0], PLAT_X[1]):                      # engawa side posts
        for y in (PLAT_Y[0], 1.0, PLAT_Y[1]):
            add_cyl(2, sx, y, DECK_Z, COL_TOP - 0.25, COL_R)


def build_beams():
    t = 0.2
    add_box(9, 0, WALL_Y[0], BEAM_Z, 11.2, t, t)          # south wall beam
    add_box(9, 0, WALL_Y[1], BEAM_Z, 11.2, t, t)          # north
    add_box(9, WALL_X[0], 1.0, BEAM_Z, t, 6.2, t)         # east/west
    add_box(9, WALL_X[1], 1.0, BEAM_Z, t, 6.2, t)
    add_box(9, 0, PLAT_Y[0], BEAM_Z - 0.18, 12.6, t, t)   # engawa south beam


def shoji_panel(mat_wall, mat_lat, x0, x1, y):
    zc = (DECK_Z + WALL_TOP) / 2; h = WALL_TOP - DECK_Z
    add_box(mat_wall, (x0 + x1) / 2, y, zc, x1 - x0, 0.10, h)   # paper backing
    n = max(2, int((x1 - x0) / 0.5))
    for i in range(n + 1):                                   # vertical kumiko
        x = x0 + (x1 - x0) * i / n
        add_box(mat_lat, x, y, zc, 0.05, 0.13, h)
    for hz in (DECK_Z + h * 0.33, DECK_Z + h * 0.66):        # horizontal rails
        add_box(mat_lat, (x0 + x1) / 2, y, hz, x1 - x0, 0.13, 0.05)


def build_walls():
    zc = (DECK_Z + WALL_TOP) / 2; h = WALL_TOP - DECK_Z
    add_box(3, 0, WALL_Y[1], zc, 10.8, 0.16, h)             # north solid wall
    # east/west walls with corridor opening at y~1.0 (gap 0.2..1.8)
    for sx in (WALL_X[0], WALL_X[1]):
        add_box(3, sx, (-2.0 + 0.2) / 2, zc, 0.16, 2.2, h)
        add_box(3, sx, (1.8 + 4.0) / 2, zc, 0.16, 2.2, h)
    # south facade: shoji with central entrance opening (-1.2..1.2)
    shoji_panel(3, 9, WALL_X[0], -1.2, WALL_Y[0])
    shoji_panel(3, 9, 1.2, WALL_X[1], WALL_Y[0])


ROOF_X = (-6.9, 6.9)
Y_RIDGE = 1.0
HALF_S = 4.9   # south eave depth (over pond)
HALF_N = 4.5
Z_EAVE = 3.0
Z_RIDGE = 4.8


def gable_end(mat, xe, y_ridge, half_s, half_n, z_eave, z_ridge, p, nv=8):
    # curved gable (wife-wall) fill following the roof profile (one part)
    rise = z_ridge - z_eave
    def pt(vv):
        z = z_eave + rise * (vv ** p)
        return (_pv(xe, y_ridge - half_s * (1 - vv), z),
                _pv(xe, y_ridge + half_n * (1 - vv), z))
    _start(mat)
    prev = pt(0.0)
    for j in range(1, nv + 1):
        cur = pt(j / nv)
        _cur["faces"].append((prev[0], prev[1], cur[1], cur[0]))
        prev = cur
    _finish()


def gable_roof(mat, x0, x1, y_ridge, half_s, half_n,
               z_eave, z_ridge, nu=26, nv=7, p=1.45, trim=9):
    rise = z_ridge - z_eave
    def prof(v):
        return z_eave + rise * (v ** p)   # concave-up sori: flat at eave, steep at ridge
    for sgn, half in ((-1, half_s), (1, half_n)):
        def surf(u, v, sgn=sgn, half=half):
            x = x0 + (x1 - x0) * u
            y = y_ridge + sgn * half * (1 - v)
            return (x, y, prof(v))
        add_grid(mat, surf, nu, nv)
    add_box(trim, (x0 + x1) / 2, y_ridge, z_ridge + 0.07, x1 - x0, 0.36, 0.20)  # ridge
    add_box(trim, (x0 + x1) / 2, y_ridge - half_s, z_eave - 0.06, x1 - x0, 0.18, 0.16)
    add_box(trim, (x0 + x1) / 2, y_ridge + half_n, z_eave - 0.06, x1 - x0, 0.18, 0.16)
    gable_end(3, x0, y_ridge, half_s, half_n, z_eave, z_ridge, p)
    gable_end(3, x1, y_ridge, half_s, half_n, z_eave, z_ridge, p)


def build_main_roof():
    gable_roof(1, ROOF_X[0], ROOF_X[1], Y_RIDGE, HALF_S, HALF_N,
               Z_EAVE, Z_RIDGE)   # default p=1.45 sori


def wall_with_gap_x(mat, x, y0, y1, zc, h, gap_c, gap_w):
    a0, a1 = y0, gap_c - gap_w / 2
    b0, b1 = gap_c + gap_w / 2, y1
    if a1 > a0: add_box(mat, x, (a0 + a1) / 2, zc, 0.16, a1 - a0, h)
    if b1 > b0: add_box(mat, x, (b0 + b1) / 2, zc, 0.16, b1 - b0, h)


def build_corridor(x_a, x_b, y=1.0, w=2.4):
    lo, hi = min(x_a, x_b), max(x_a, x_b); cx = (lo + hi) / 2; L = hi - lo
    add_box(6, cx, y, (DECK_Z - 0.12) / 2, L, w, DECK_Z - 0.12)
    add_box(9, cx, y, DECK_Z - 0.06, L + 0.2, w + 0.2, 0.12)
    n = max(2, int(L / 1.7) + 1)
    for i in range(n):
        x = lo + L * i / (n - 1)
        add_cyl(2, x, y - w / 2 + 0.15, DECK_Z, 2.45, 0.13)
        add_cyl(2, x, y + w / 2 - 0.15, DECK_Z, 2.45, 0.13)
    gable_roof(1, lo - 0.4, hi + 0.4, y, w / 2 + 0.5, w / 2 + 0.5,
               2.5, 3.2, nu=8, nv=4)


def build_annex(cx, cy=1.0):
    hw = hd = 2.4; zc = (DECK_Z + WALL_TOP) / 2; h = WALL_TOP - DECK_Z
    ex, ey = hw + 1.1, hd + 1.1          # engawa outer half-extents (~1.1m veranda)
    add_box(6, cx, cy, (DECK_Z - 0.12) / 2, 2 * ex, 2 * ey, DECK_Z - 0.12)   # foundation
    add_box(9, cx, cy, DECK_Z - 0.06, 2 * ex + 0.2, 2 * ey + 0.2, 0.12)      # deck/engawa floor
    add_box(3, cx, cy + hd, zc, 2 * hw, 0.16, h)      # north wall
    add_box(3, cx, cy - hd, zc, 2 * hw, 0.16, h)      # south wall
    far = cx + (hw if cx > 0 else -hw)
    near = cx - (hw if cx > 0 else -hw)
    add_box(3, far, cy, zc, 0.16, 2 * hd, h)          # far side solid
    wall_with_gap_x(3, near, cy - hd, cy + hd, zc, h, cy, 1.6)  # opening to corridor
    for sx in (cx - hw, cx, cx + hw):                 # wall-line columns (vermilion)
        for sy in (cy - hd, cy + hd):
            add_cyl(2, sx, sy, DECK_Z, COL_TOP, COL_R)
    for exx in (cx - ex + 0.15, cx, cx + ex - 0.15):  # engawa edge posts
        add_cyl(2, exx, cy - ey + 0.15, DECK_Z, COL_TOP - 0.35, 0.13)
        add_cyl(2, exx, cy + ey - 0.15, DECK_Z, COL_TOP - 0.35, 0.13)
    outer_x = cx + ex - 0.15 if cx > 0 else cx - ex + 0.15
    for syy in (cy - ey * 0.5, cy + ey * 0.5):        # outer-side engawa posts
        add_cyl(2, outer_x, syy, DECK_Z, COL_TOP - 0.35, 0.13)
    sy_edge = cy - ey; w = 2.0; n = 3; rise = DECK_Z / n; tread = 0.3
    for k in range(n):                                # front stone steps to lawn
        add_box(6, cx, sy_edge - k * tread - tread / 2,
                DECK_Z - k * rise - rise / 2, w, tread, rise)
    gable_roof(1, cx - ex - 0.4, cx + ex + 0.4, cy,
               ey + 0.5, ey + 0.5, 2.85, 4.15, nu=14, nv=6)


def build_wings():
    for s in (1, -1):
        build_corridor(s * 6.4, s * 11.4)
        build_annex(s * 14.0)


if __name__ == "__main__":
    build_lawn(); build_ground_apron(); build_pond(); build_platform(); build_stairs()
    build_columns(); build_beams(); build_walls(); build_main_roof()
    build_wings()
    nv, nf = write_obj("shinden_stageD.obj")
    x0, x1, y0, y1, z0, z1 = bbox()
    print("verts=%d faces=%d" % (nv, nf))
    print("bbox X[%.2f,%.2f] Y[%.2f,%.2f] Z[%.2f,%.2f]" % (x0, x1, y0, y1, z0, z1))
    assert abs(z0) < 0.06, "base on ground: %.3f" % z0
    assert Z_EAVE > WALL_TOP and 2.85 > WALL_TOP, "roof eaves must clear wall top"
    assert x1 > 16.0 and x0 < -16.0, "wings must extend east/west: %.2f/%.2f" % (x0, x1)
    print("OK stage D")
