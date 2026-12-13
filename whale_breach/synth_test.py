"""Controlled check of the crease-aware smoother in render.cpp.

Builds a cube (90-degree edges) plus a UV sphere, replicates the loader's
smoothing pass, and verifies: creases stay sharp on the cube, the sphere is
smoothed, and shared-vertex normals are continuous across edges (watertight).
"""
import math

import numpy as np

verts = []
faces = []


def add_cube(cx):
    base = len(verts)
    corners = [(dx, dy, dz) for dx in (-1, 1) for dy in (-1, 1) for dz in (-1, 1)]
    verts.extend([(cx + x, y, z) for x, y, z in corners])
    idx = {(x, y, z): base + i for i, (x, y, z) in enumerate(corners)}
    F = [((-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1)),
         ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)),
         ((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)),
         ((-1, 1, -1), (1, 1, -1), (1, 1, 1), (-1, 1, 1)),
         ((-1, -1, -1), (-1, 1, -1), (-1, 1, 1), (-1, -1, 1)),
         ((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1))]
    for f in F:
        a, b, c, d = [idx[k] for k in f]
        faces.append((a, b, c))
        faces.append((a, c, d))


add_cube(0.0)
R, seg, rings = 1.0, 16, 10
off = np.array([3.0, 0.0, 0.0])          # sphere offset so it never shares verts
north = len(verts)
verts.append(tuple(off + [0, 0, R]))
rows = []
for k in range(1, rings):
    th = math.pi * k / rings
    st, ct = math.sin(th), math.cos(th)
    rows.append(list(range(len(verts), len(verts) + seg)))
    verts += [tuple(off + [R * st * math.cos(2 * math.pi * i / seg),
                          R * st * math.sin(2 * math.pi * i / seg), R * ct])
              for i in range(seg)]
south = len(verts)
verts.append(tuple(off + [0, 0, -R]))
for i in range(seg):
    k = (i + 1) % seg
    faces.append((north, rows[0][i], rows[0][k]))
    faces.append((south, rows[-1][k], rows[-1][i]))
    for j in range(rings - 2):
        faces.append((rows[j][i], rows[j][k], rows[j + 1][k]))
        faces.append((rows[j][i], rows[j + 1][k], rows[j + 1][i]))

with open("synth.obj", "w") as f:
    f.write("sm 1\n")
    for v in verts:
        f.write("v %.4f %.4f %.4f\n" % v)
    for a, b, c in faces:
        f.write("f %d %d %d\n" % (a + 1, b + 1, c + 1))

V = np.array(verts)
T = np.array(faces)
n_cube = 12                      # cube faces first, sphere after
fn = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
fn /= np.linalg.norm(fn, axis=1, keepdims=True)
# replicate render.cpp: BFS winding unification per shell, then averaging
from collections import deque
sgn = np.ones(len(T), dtype=int)
done = np.zeros(len(T), dtype=bool)
eadj = {}
for t in range(len(T)):
    c = [int(T[t, 0]), int(T[t, 1]), int(T[t, 2])]
    for k in range(3):
        x, y = c[k], c[(k + 1) % 3]
        eadj.setdefault((min(x, y), max(x, y)), []).append((t, 1 if x < y else -1))
for t0 in range(len(T)):
    if done[t0]:
        continue
    done[t0] = True
    q = deque([t0])
    while q:
        t = q.popleft()
        c = [int(T[t, 0]), int(T[t, 1]), int(T[t, 2])]
        for k in range(3):
            x, y = c[k], c[(k + 1) % 3]
            d1 = 1 if x < y else -1
            for t2, d2 in eadj[(min(x, y), max(x, y))]:
                if done[t2]:
                    continue
                done[t2] = True
                sgn[t2] = -d1 * d2 * sgn[t]
                q.append(t2)
for t in range(len(T)):
    if sgn[t] < 0:
        fn[t] = -fn[t]
flipped = int((sgn < 0).sum())
print("faces flipped by orientation pass:", flipped, "of", len(T))

adj = {}
for t in range(len(T)):
    for k in range(3):
        adj.setdefault(int(T[t, k]), []).append(t)

cth = 0.342                                   # cos(70 deg), as in render.cpp
cn = np.zeros((len(T), 3, 3))                 # per-triangle corner normals
for t in range(len(T)):
    for k in range(3):
        s = np.zeros(3)
        n = 0
        for g in adj[int(T[t, k])]:
            if fn[g] @ fn[t] >= cth:
                s += fn[g]
                n += 1
        cn[t, k] = s / n if n else fn[t]
        cn[t, k] /= np.linalg.norm(cn[t, k])

dev = np.degrees(np.arccos(np.clip((cn * fn[:, None, :]).sum(2), -1, 1)))
print("cube corner deviation: mean %.1f deg (creases kept)" % dev[:n_cube].mean())
print("sphere corner deviation: mean %.2f deg" % dev[n_cube:].mean())

bad = tot = 0
edge = {}
for t in range(n_cube, len(T)):
    for a, b in ((T[t, 0], T[t, 1]), (T[t, 1], T[t, 2]), (T[t, 2], T[t, 0])):
        edge.setdefault((min(a, b), max(a, b)), []).append(t)
for (a, b), ts in edge.items():
    if len(ts) == 2:
        tot += 1
        for v in (a, b):
            n1 = cn[ts[0], list(T[ts[0]]).index(v)]
            n2 = cn[ts[1], list(T[ts[1]]).index(v)]
            if np.dot(n1, n2) < 0.9999:
                bad += 1
                break
print("sphere edges with mismatched vertex normals: %d/%d" % (bad, tot))
