"""Body loft: humpback profile, mouth crease, tubercles, organic noise."""
import math
from whale_gen import catmull, wrap_deg, bump, smoothstep, TAU

L_BODY = 11.6          # nose -> tail tip (m)
W_MAX = 0.84           # half-width at greatest girth (m)
H_TOP = 0.92           # dorsal depth above spine at girth (m)
H_BOT = 1.22           # ventral depth below spine at girth (m)

# control points: (t, fraction of max), t=0 nose -> t=1 tail tip
W_PTS = [(0.00, 0.00), (0.055, 0.62), (0.14, 0.94), (0.30, 0.97),
         (0.46, 1.00), (0.63, 0.80), (0.78, 0.40), (0.90, 0.125),
         (0.97, 0.095), (1.00, 0.0)]
HT_PTS = [(0.00, 0.00), (0.06, 0.55), (0.16, 0.86), (0.30, 0.95),
          (0.46, 1.00), (0.64, 0.78), (0.80, 0.42), (0.92, 0.16),
          (0.97, 0.10), (1.00, 0.0)]
HB_PTS = [(0.00, 0.00), (0.06, 0.58), (0.16, 0.88), (0.30, 0.97),
          (0.46, 1.00), (0.64, 0.82), (0.80, 0.48), (0.92, 0.18),
          (0.97, 0.11), (1.00, 0.0)]

F_W = catmull(W_PTS)
F_HT = catmull(HT_PTS)
F_HB = catmull(HB_PTS)

# mouth line on each flank in folded angle space (t, deg from equator toward belly)
MOUTH = [(0.06, -62), (0.13, -48), (0.21, -34), (0.29, -22), (0.345, -14)]

# (t0, phi0, amp_m, sigma_len_t_units, sigma_deg); sigma_len/L_BODY for t
TUBERCLES = [(0.045, -38, 0.026, 0.05 / L_BODY, 13),   # chin knobs
             (0.105, -30, 0.020, 0.05 / L_BODY, 12),
             (0.165, -20, 0.019, 0.05 / L_BODY, 12),
             (0.085, 78, 0.015, 0.05 / L_BODY, 11),    # rostrum pair
             (0.085, 102, 0.015, 0.05 / L_BODY, 11)]


def fold_phi(phi):
    """Map any flank angle to the right-side folded coordinate (-90..90)."""
    a = wrap_deg(phi)
    return a if abs(a) <= 90 else wrap_deg(180.0 - a)


def spine_z(t):
    """Gentle swimming arch baked into the loft."""
    return 0.34 * math.sin(math.pi * min(1.0, max(0.0, (t - 0.04) / 0.92))) ** 1.1


def half_width(t):
    return W_MAX * F_W(t)


def depth_top(t):
    return H_TOP * F_HT(t)


def depth_bot(t):
    return H_BOT * F_HB(t)


def disp_scale(t, phi):
    """Radial scale factor: tubercles - mouth crease + organic noise."""
    s = 1.0
    for t0, p0, amp, st, sp in TUBERCLES:
        s += bump(t, phi, t0, p0, amp, st, sp)
    # mouth crease on both flanks, folded angle space
    ft = fold_phi(phi)
    w = half_width(t)
    sg = math.sin(math.radians(phi))
    rm = max(0.15, 0.5 * (w + (depth_top(t) if sg >= 0 else depth_bot(t))))
    for k in range(len(MOUTH) - 1):
        t0, p0 = MOUTH[k]
        t1, p1 = MOUTH[k + 1]
        for q in range(4):
            u = q / 3.0
            tm = t0 + (t1 - t0) * u
            pm = p0 + (p1 - p0) * u
            dt = (t - tm) * L_BODY
            da = wrap_deg(ft - pm) * math.radians(1.0) * rm
            d2 = dt * dt + da * da
            if d2 < 0.02:
                s -= 0.024 * math.exp(-d2 / (0.034 ** 2))
    # throat pleats: shallow longitudinal grooves on the ventral surface
    pn = phi % 360.0
    if 215.0 <= pn <= 325.0:
        win = math.sin(math.pi * (pn - 215.0) / 110.0)
        groove = math.sin(math.pi * 7.0 * (pn - 215.0) / 110.0) ** 2
        tmask = smoothstep(0.04, 0.14, t) * (1.0 - smoothstep(0.58, 0.75, t))
        s -= 0.020 * win * groove * tmask
    # subtle organic irregularity (+/- ~1 cm)
    pr = math.radians(phi)
    s += 0.008 * math.sin(t * 97 + 1.3) * math.sin(2.0 * pr + 0.7)
    s += 0.005 * math.sin(t * 231 + 4.1) * math.cos(3.0 * pr + 2.2)
    return s


def ring_point(t, phi):
    """Displaced surface point; phi deg (90=top, 270=bottom, 0=+y flank)."""
    x = L_BODY * t
    s = disp_scale(t, phi)
    w = half_width(t) * s
    sg = math.sin(math.radians(phi))
    h = (depth_top(t) if sg >= 0 else depth_bot(t)) * s
    return (x, w * math.cos(math.radians(phi)), spine_z(t) + h * sg)


def boundary_field(t, phi):
    """Signed distance to the cream/dark colour boundary: <0 = ventral."""
    jit = 9.0 * math.sin(31 * t + 1.0) + 5.0 * math.sin(67 * t + 3.0)
    return abs(wrap_deg(phi - 270.0)) - (52.0 + jit)


def emit_tri_signed(mesh, ia, ib, ic, fa, fb, fc, cache):
    """Emit one grid triangle, split exactly along the f=0 iso-line.

    Crossing points are cached per unordered vertex pair so adjacent
    triangles share them (watertight, no T-junction cracks). Pieces of a
    line-cut triangle are convex, so fan triangulation is safe.
    """
    if (fa < 0) == (fb < 0) == (fc < 0):
        mesh.tri("m3_body" if fa < 0 else "m4_body", ia, ib, ic)
        return

    def cross(i0, i1, f0, f1):
        key = (i0, i1) if i0 < i1 else (i1, i0)
        c = cache.get(key)
        if c is None:
            w = f0 / (f0 - f1)
            p0, p1 = mesh.verts[i0], mesh.verts[i1]
            c = mesh.add_vert(tuple(p0[k] + (p1[k] - p0[k]) * w for k in range(3)))
            cache[key] = c
        return c

    pos = ((fa, ia), (fb, ib), (fc, ic))
    A, B = [], []                      # ventral / dorsal polygons
    for k in range(3):
        f0, i0 = pos[k]
        f1, i1 = pos[(k + 1) % 3]
        if f0 < 0:
            A.append(i0)
        else:
            B.append(i0)
        if (f0 < 0) != (f1 < 0):
            c = cross(i0, i1, f0, f1)
            A.append(c)
            B.append(c)
    for poly, mat in ((A, "m3_body"), (B, "m4_body")):
        for q in range(1, len(poly) - 1):
            mesh.tri(mat, poly[0], poly[q], poly[q + 1])


def build_body(mesh, J=96, I=56):
    """Loft the body; returns (lo_idx, hi_idx) marking its vertex slice."""
    lo = len(mesh.verts)
    rings = []
    vals = []
    for j in range(1, J):                    # exclude degenerate end rings
        t = j / J
        row = [mesh.add_vert(ring_point(t, i * 360.0 / I)) for i in range(I)]
        rings.append(row)
        vals.append([boundary_field(t, i * 360.0 / I) for i in range(I)])
    nose = mesh.add_vert((0.0, 0.0, spine_z(0.0)))
    tail = mesh.add_vert((L_BODY, 0.0, spine_z(1.0)))
    for i in range(I):                       # nose cap fan
        k = (i + 1) % I
        mesh.tri("m4_body", nose, rings[0][i], rings[0][k])
    cache = {}                               # shared iso-line crossings
    for j in range(len(rings) - 1):          # quads between consecutive rings
        r0, v0 = rings[j], vals[j]
        r1, v1 = rings[j + 1], vals[j + 1]
        for i in range(I):
            k = (i + 1) % I
            emit_tri_signed(mesh, r0[i], r0[k], r1[k],
                            v0[i], v0[k], v1[k], cache)
            emit_tri_signed(mesh, r0[i], r1[k], r1[i],
                            v0[i], v1[k], v1[i], cache)
    for i in range(I):                       # tail cap fan
        k = (i + 1) % I
        mesh.tri("m4_body", tail, rings[-1][k], rings[-1][i])
    return lo, len(mesh.verts)
