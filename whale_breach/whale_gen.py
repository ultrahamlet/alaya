"""Procedural humpback-whale mesh for the Alaya renderer (build/tower.obj).

Canonical local frame: x nose->tail, y lateral, z up. Materials follow
render.cpp/path.h: m4 dark slate (dorsal), default m3 cream (ventral),
m1 dark brown (eyes). All faces are emitted as triangles.
"""
import math

TAU = 2.0 * math.pi


def wrap_deg(a):
    """Fold angle to (-180, 180]."""
    return ((a + 180.0) % 360.0) - 180.0


def smoothstep(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def catmull(pts):
    """Piecewise Catmull-Rom through sorted (t, v) control points."""
    ts = [p[0] for p in pts]
    vs = [p[1] for p in pts]

    def f(t):
        t = min(max(t, ts[0]), ts[-1])
        i = 0
        while i < len(ts) - 2 and ts[i + 1] < t:
            i += 1
        # tangents (finite differences, clamped ends)
        def tan(k):
            if k <= 0:
                return (vs[1] - vs[0]) / (ts[1] - ts[0])
            if k >= len(ts) - 1:
                return (vs[-1] - vs[-2]) / (ts[-1] - ts[-2])
            return (vs[k + 1] - vs[k - 1]) / (ts[k + 1] - ts[k - 1])

        h = ts[i + 1] - ts[i]
        s = (t - ts[i]) / h
        s2, s3 = s * s, s * s * s
        return ((2 * s3 - 3 * s2 + 1) * vs[i] + (s3 - 2 * s2 + s) * h * tan(i)
                + (-2 * s3 + 3 * s2) * vs[i + 1] + (s3 - s2) * h * tan(i + 1))

    return f


def bump(t, phi_deg, t0, p0, amp, st, sp):
    """Smooth radial bump field; angular distance folded to +/-180."""
    dt = (t - t0) / st
    dp = wrap_deg(phi_deg - p0) / sp
    return amp * math.exp(-(dt * dt + dp * dp))
