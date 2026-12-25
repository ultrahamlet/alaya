"""Grow fur on an OBJ mesh and save it as a .hair file for (curves (file ...)).

  ./alaya fur BODY.obj FUR.hair --count 80000 --length .2 --radius .004 --curl .03 --gravity .3
"""
import argparse
import array
import bisect
import itertools
import math
from pathlib import Path
import random
import struct
import sys


def add(a, b, k=1.): return a[0]+k*b[0], a[1]+k*b[1], a[2]+k*b[2]
def sub(a, b): return a[0]-b[0], a[1]-b[1], a[2]-b[2]
def cross(a, b): return a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]
def dot(a, b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]


def unit(a):
    n = math.sqrt(dot(a, a))
    return (a[0]/n, a[1]/n, a[2]/n) if n > 1e-20 else (0., 0., 1.)


def read_obj(path):
    points, faces = [], []
    for line in Path(path).read_text().splitlines():
        op, *w = line.split() or ['']
        if op == 'v': points.append(tuple(map(float, w[:3])))
        elif op == 'f':
            i = [int(x.split('/')[0]) for x in w]
            i = [k-1 if k > 0 else len(points)+k for k in i]
            faces += [(i[0], i[k], i[k+1]) for k in range(1, len(i)-1)]
    if not faces: raise ValueError('no faces in '+str(path))
    return points, faces


def write_hair(path, strands):
    """strands: lists of (x, y, z, radius). The file holds the diameter as thickness."""
    counts = array.array('H', [len(s)-1 for s in strands])
    points = array.array('f', [x for s in strands for p in s for x in p[:3]])
    wide = array.array('f', [2*p[3] for s in strands for p in s])
    if sys.byteorder != 'little':
        for a in (counts, points, wide): a.byteswap()
    head = struct.pack('<4s4I5f88s', b'HAIR', len(counts), len(wide), 1 | 2 | 4, 0, 0, 0, 1, 1, 1, b'Alaya fur.py')
    Path(path).write_bytes(head+counts.tobytes()+points.tobytes()+wide.tobytes())


def grow(points, faces, count=80000, length=.2, radius=.004, tip=.3, segments=7, spread=.35, curl=0., turns=2.,
         gravity=.3, comb=(0, 0, 0), clump=0., tuft=12, seed=1):
    """Strands from random points of the mesh, along its normals. Face winding must point outward."""
    rng = random.Random(seed)
    normal = [(0., 0., 0.)]*len(points)
    total = []
    for f in faces:
        a, b, c = (points[i] for i in f)
        n = cross(sub(b, a), sub(c, a))
        total.append(math.sqrt(dot(n, n)))
        for i in f: normal[i] = add(normal[i], n)
    normal = list(map(unit, normal))
    total = list(itertools.accumulate(total))
    strands = []
    lead = None
    for k in range(count):
        # Fibres of one tuft share a root area and lean toward the first one.
        if lead is None or k % tuft == 0:
            face = faces[min(bisect.bisect(total, rng.random()*total[-1]), len(faces)-1)]
            lead = None
        u, v = rng.random(), rng.random()
        if u+v > 1: u, v = 1-u, 1-v
        w = (1-u-v, u, v)
        root = tuple(sum(w[j]*points[face[j]][c] for j in range(3)) for c in range(3))
        n = unit(tuple(sum(w[j]*normal[face[j]][c] for j in range(3)) for c in range(3)))
        d = unit(add(add(n, comb), (rng.gauss(0, spread), rng.gauss(0, spread), rng.gauss(0, spread))))
        if dot(d, n) < .15: d = unit(add(d, n, .3-dot(d, n)))
        side = unit(cross(n, (0, 0, 1) if abs(n[2]) < .9 else (1, 0, 0)))
        up = cross(n, side)
        long, phase, step = length*rng.uniform(.65, 1.1), rng.random()*6.2832, None
        path, p = [], root
        for i in range(segments+1):
            s = i/segments
            q = p
            if curl:
                a = phase+s*turns*6.2832
                q = add(add(q, side, curl*s**.5*math.cos(a)), up, curl*s**.5*math.sin(a))
            path.append(q)
            step = unit(add(d, (0, 0, -1), gravity*(s+.3)))
            if dot(step, n) < .05: step = unit(add(step, n, .1-dot(step, n)))   # stay outside
            p = add(p, step, long/segments)
        if lead is None: lead = path
        elif clump:
            path = [add(p, sub(q, p), clump*(i/segments)) for i, (p, q) in enumerate(zip(path, lead))]
        strands.append([(*p, radius*(1-(1-tip)*(i/segments)**2)) for i, p in enumerate(path)])
    return strands


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('mesh', type=Path)
    ap.add_argument('out', type=Path)
    for name, default, text in [
            ('count', 80000, 'number of strands'), ('length', .2, 'in units of the mesh'),
            ('radius', .004, 'at the root'), ('tip', .3, 'radius at the tip relative to the root'),
            ('segments', 7, 'straight parts of a strand'), ('spread', .35, 'random direction'),
            ('curl', 0., 'radius of the curls'), ('turns', 2., 'turns of the curls'),
            ('gravity', .3, 'bend toward -z'), ('clump', 0., '0 to 1, pull toward the tuft'),
            ('tuft', 12, 'strands of a tuft'), ('seed', 1, '')]:
        ap.add_argument('--'+name, type=type(default), default=default, help=text)
    ap.add_argument('--comb', type=float, nargs=3, default=(0, 0, 0), help='added to the direction of growth')
    a = vars(ap.parse_args())
    mesh, out = a.pop('mesh'), a.pop('out')
    if not (0 < a['count'] <= 5000000 and 0 < a['segments'] <= 65535 and a['length'] > 0 and a['radius'] > 0 and a['tuft'] > 0):
        ap.error('count, length, radius, tuft and segments must be positive')
    write_hair(out, grow(*read_obj(mesh), **a))
    print(out, a['count'], 'strands')


if __name__ == '__main__': main()
