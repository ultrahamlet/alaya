"""Generic appendage builder: watertight slab meshes + UV spheres.

A slab is a closed two-skin surface over a rectangular (chord x span) grid.
Each column j sits at scoords[j] along ey and spans chord offsets
[le[j], te[j]] along ex; the skins are separated by thick_uv() along ez.
The root edge (j=0) is left open on purpose so it can be buried in a body.
"""
import math

TAU = 2.0 * math.pi
MIN_TH = 0.006


def vadd(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vsub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vmul(a, s): return (a[0] * s, a[1] * s, a[2] * s)


def add_slab(mesh, o, ex, ey, ez, scoords, le, te, ni, thick_uv, camber,
             mat_top, mat_bot, mat_edge, cap_root=False):
    nj = len(scoords)
    s0, s1 = scoords[0], scoords[-1]
    top, bot = [], []
    for j in range(nj):
        vf = (scoords[j] - s0) / (s1 - s0) if s1 != s0 else 0.0
        off = vmul(ez, camber(vf))
        rt, rb = [], []
        for i in range(ni):
            u = i / (ni - 1)
            a = le[j] + (te[j] - le[j]) * u
            base = vadd(o, vadd(vadd(vmul(ex, a), vmul(ey, scoords[j])), off))
            h = max(MIN_TH, thick_uv(u, vf)) * 0.5
            rt.append(mesh.add_vert(vadd(base, vmul(ez, h))))
            rb.append(mesh.add_vert(vsub(base, vmul(ez, h))))
        top.append(rt)
        bot.append(rb)
    for j in range(nj - 1):                      # skins
        for i in range(ni - 1):
            mesh.quad(mat_top, top[j][i], top[j][i + 1],
                      top[j + 1][i + 1], top[j + 1][i])
            mesh.quad(mat_bot, bot[j][i], bot[j + 1][i],
                      bot[j + 1][i + 1], bot[j][i + 1])
    # chord margins and tip end (root edge j=0 intentionally open)
    for j in range(nj - 1):
        mesh.quad(mat_edge, top[j][0], top[j + 1][0], bot[j + 1][0], bot[j][0])
        mesh.quad(mat_edge, top[j][ni - 1], bot[j][ni - 1],
                  bot[j + 1][ni - 1], top[j + 1][ni - 1])
    for i in range(ni - 1):                      # trailing/tip end row j=nj-1
        mesh.quad(mat_edge, top[-1][i + 1], top[-1][i], bot[-1][i], bot[-1][i + 1])
    if cap_root:                                 # close first column (tail tips)
        for i in range(ni - 1):
            mesh.quad(mat_edge, top[0][i + 1], top[0][i], bot[0][i], bot[0][i + 1])
    return (len(mesh.verts) - 2 * nj * ni, len(mesh.verts))


def add_sphere(mesh, c, r, mat, seg=14, rings=9):
    """UV sphere; returns its vertex slice."""
    lo = len(mesh.verts)
    north = mesh.add_vert((c[0], c[1], c[2] + r))
    rows = []
    for k in range(1, rings):
        th = math.pi * k / rings
        st, ct = math.sin(th), math.cos(th)
        row = [mesh.add_vert((c[0] + r * st * math.cos(TAU * i / seg),
                              c[1] + r * st * math.sin(TAU * i / seg),
                              c[2] + r * ct)) for i in range(seg)]
        rows.append(row)
    south = mesh.add_vert((c[0], c[1], c[2] - r))
    for i in range(seg):
        k = (i + 1) % seg
        mesh.tri(mat, north, rows[0][i], rows[0][k])
        mesh.tri(mat, south, rows[-1][k], rows[-1][i])
        for j in range(rings - 2):
            mesh.quad(mat, rows[j][i], rows[j][k], rows[j + 1][k], rows[j + 1][i])
    return lo, len(mesh.verts)


TAU = 2.0 * math.pi
