"""Appendage placement: tail flukes, pectoral flipper, dorsal fin, eyes."""
import math
from whale_gen import catmull
from whale_body import L_BODY, ring_point, spine_z
from whale_slab import add_slab, add_sphere


def vsub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def vadd(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def vmul(a, s): return (a[0] * s, a[1] * s, a[2] * s)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])
def vnorm(a):
    n = math.sqrt(dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n)


def lens(u):
    """Chordwise thickness taper: thin at leading/trailing margins."""
    return 0.25 + 0.75 * math.sin(math.pi * min(1.0, max(0.0, u))) ** 0.9


def build_tail(mesh):
    h, nj, ni = 1.42, 31, 25
    ax = L_BODY * 0.945
    o = (ax, 0.0, spine_z(0.945) + 0.02)
    q = lambda y: abs(y) / h
    le = [-0.34 + 1.69 * q(y) ** 1.8 for y in _span(h, nj)]
    te = [0.82 + 0.58 * q(y) ** 1.2 - 0.16 * (1 - q(y)) ** 2
          for y in _span(h, nj)]

    def thick(u, vf):
        qq = abs(2 * vf - 1)
        return 0.14 * lens(u) * (0.35 + 0.65 * (1 - qq * qq)) ** 0.8

    return add_slab(mesh, o, (1, 0, 0), (0, 1, 0), (0, 0, 1), _span(h, nj),
                    le, te, ni, thick, lambda vf: 0.09 * abs(2 * vf - 1) ** 2,
                    "m4_tail", "m3_tail", "m4_tail", cap_root=True)


def build_flipper(mesh, side):
    t_a = 0.30
    phi = -42.0 if side > 0 else 222.0
    P = ring_point(t_a, phi)
    S = (L_BODY * t_a, 0.0, spine_z(t_a))
    o = vsub(P, vmul(vnorm(vsub(P, S)), 0.34))     # root buried in the body
    e_s = vnorm((0.40, 0.70 * side, -0.58))        # outward, down, back (+x)
    r0 = (1.0, 0.0, 0.0)                          # aft reference (tail is +x)
    ex = vnorm(vsub(r0, vmul(e_s, dot(r0, e_s))))
    ez = cross(ex, e_s)
    if ez[2] > 0:
        ez = vmul(ez, -1.0)                        # +ez faces down -> cream
    L, nj, ni = 2.55, 27, 15
    w_f = catmull([(0, 0.60), (0.45, 0.90), (1.05, 0.97), (1.70, 0.72),
                  (2.25, 0.36), (L, 0.10)])
    sc = [L * j / (nj - 1) for j in range(nj)]
    le, te = [], []
    for s in sc:
        off = 0.34 * (s / L) ** 1.8                # sweep back along chord
        w = w_f(s)
        le.append(off - w / 2)
        te.append(off + w / 2)

    def thick(u, vf):
        return (0.10 * (1 - vf) ** 0.8 + 0.014) * lens(u)

    return add_slab(mesh, o, ex, e_s, ez, sc, le, te, ni, thick,
                    lambda vf: 0.14 * vf ** 2, "m3_flip", "m4_flip", "m4_flip")


def build_dorsal(mesh):
    t_a = 0.755
    P = ring_point(t_a, 90.0)
    S = (L_BODY * t_a, 0.0, spine_z(t_a))
    o = vsub(P, vmul(vnorm(vsub(P, S)), 0.28))     # root buried in the back
    e_s = vnorm((0.22, 0.0, 1.0))                  # up and swept aft (+x)
    r0 = (1.0, 0.0, 0.0)
    ex = vnorm(vsub(r0, vmul(e_s, dot(r0, e_s))))
    ez = cross(ex, e_s)
    if ez[1] < 0:
        ez = vmul(ez, -1.0)
    H, nj, ni = 0.55, 15, 17
    w_f = catmull([(0, 0.75), (0.14, 0.72), (0.30, 0.50), (0.42, 0.20),
                  (H, 0.06)])
    sc = [H * j / (nj - 1) for j in range(nj)]
    le, te = [], []
    for s in sc:
        off = 0.20 * (s / H) ** 1.4
        w = w_f(s)
        le.append(off - w / 2)
        te.append(off + w / 2)

    def thick(u, vf):
        return (0.09 * (1 - vf) ** 0.7 + 0.012) * lens(u)

    return add_slab(mesh, o, ex, e_s, ez, sc, le, te, ni, thick,
                    lambda vf: 0.03 * vf ** 2, "m4_dorsal", "m4_dorsal",
                    "m4_dorsal")


def build_eyes(mesh):
    out = []
    for side in (1, -1):
        phi = 8.0 if side > 0 else 172.0
        t = 0.335
        P = ring_point(t, phi)
        S = (L_BODY * t, 0.0, spine_z(t))
        r = 0.036
        c = vsub(P, vmul(vnorm(vsub(P, S)), 0.75 * r))   # sunk: ~1 cm proud
        out.append(add_sphere(mesh, c, r, "m1_eye"))
    return out


def _span(h, n):
    return [-h + 2 * h * j / (n - 1) for j in range(n)]
