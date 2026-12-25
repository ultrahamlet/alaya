"""Scatter drops or grains on an OBJ mesh and save them as float32 records x y z radius for (spheres (file ...)).

  ./alaya spheres LEAF.obj DEW.f32 --count 4000 --radius .004 .03 --sink .3 --up .2
"""
import argparse
import array
import bisect
import itertools
import math
from pathlib import Path
import random
import sys

from fur import add, cross, dot, read_obj, sub, unit


def write_spheres(path, rows):
    """rows: (x, y, z, radius)."""
    data = array.array('f', [v for row in rows for v in row])
    if sys.byteorder != 'little': data.byteswap()
    Path(path).write_bytes(data.tobytes())


def scatter(points, faces, count, radius, sink=.2, up=None, gap=0., power=2., seed=1):
    """Random places on the mesh, more of them small than large. sink is the part of the diameter below the
    surface. up keeps only places whose normal has at least this z. With gap > 0 the distance of two centres
    is at least gap times the sum of their radii, so fewer than count may be placed."""
    rng = random.Random(seed)
    normal = [cross(sub(points[b], points[a]), sub(points[c], points[a])) for a, b, c in faces]
    area = [math.sqrt(dot(n, n)) if up is None or unit(n)[2] >= up else 0. for n in normal]
    total = list(itertools.accumulate(area))
    if not total or not total[-1]: raise ValueError('no surface for the spheres')
    small, large = radius
    cell, grid, out = 2*large*gap, {}, []
    # Large ones first, or the small ones take their places.
    for r in sorted((small+(large-small)*rng.random()**power for _ in range(count)), reverse=True):
        i = min(bisect.bisect_left(total, rng.random()*total[-1]), len(faces)-1)
        a, b, c = (points[k] for k in faces[i])
        u, v = rng.random(), rng.random()
        if u+v > 1: u, v = 1-u, 1-v
        p = add(add(add(a, sub(b, a), u), sub(c, a), v), unit(normal[i]), r*(1-2*sink))
        if gap > 0:
            key = tuple(int(x//cell) for x in p)
            near = (q for d in itertools.product((-1, 0, 1), repeat=3) for q in grid.get((key[0]+d[0], key[1]+d[1], key[2]+d[2]), ()))
            if any(dot(sub(p, q), sub(p, q)) < (gap*(r+q[3]))**2 for q in near): continue
            grid.setdefault(key, []).append((*p, r))
        out.append((*p, r))
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('mesh'); a.add_argument('output')
    a.add_argument('--count', type=int, default=4000)
    a.add_argument('--radius', type=float, nargs=2, default=(.004, .03), metavar=('SMALL', 'LARGE'))
    a.add_argument('--sink', type=float, default=.2, help='part of the diameter below the surface')
    a.add_argument('--up', type=float, help='only where the normal has at least this z (-1 to 1)')
    a.add_argument('--gap', type=float, default=1., help='smallest distance as a multiple of the two radii; 0 allows overlaps')
    a.add_argument('--power', type=float, default=2., help='larger values make more small ones')
    a.add_argument('--seed', type=int, default=1)
    o = a.parse_args()
    if o.count < 1 or not 0 < o.radius[0] <= o.radius[1] or not 0 <= o.sink < 1 or o.gap < 0: a.error('invalid numbers')
    rows = scatter(*read_obj(o.mesh), o.count, o.radius, o.sink, o.up, o.gap, o.power, o.seed)
    write_spheres(o.output, rows)
    print(f'{len(rows)} spheres')


if __name__ == '__main__': main()
