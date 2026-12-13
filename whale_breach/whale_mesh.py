"""Shared mesh container: global vertex list + material-indexed face groups."""


class Mesh:
    def __init__(self):
        self.verts = []
        self.groups = {}   # "mN_label" -> [(a,b,c), ...] triangle indices

    def add_vert(self, p):
        for c in p:
            if not (c == c) or abs(c) > 1e6:
                raise ValueError("bad vertex %r" % (p,))
        self.verts.append(tuple(p))
        return len(self.verts) - 1

    def quad(self, mat, a, b, c, d):
        g = self.groups.setdefault(mat, [])
        g.append((a, b, c))
        g.append((a, c, d))

    def tri(self, mat, a, b, c):
        self.groups.setdefault(mat, []).append((a, b, c))

    def slice_bbox(self, lo, hi):
        xs = [self.verts[i][0] for i in range(lo, hi)]
        ys = [self.verts[i][1] for i in range(lo, hi)]
        zs = [self.verts[i][2] for i in range(lo, hi)]
        return ((min(xs), max(xs)), (min(ys), max(ys)), (min(zs), max(zs)))

    def write_obj(self, path):
        with open(path, "w") as f:
            f.write("# humpback whale for Alaya renderer\n")
            f.write("sm 1\n")   # crease-aware smooth shading (render.cpp)
            for v in self.verts:
                f.write("v %.5f %.5f %.5f\n" % v)
            for mat in sorted(self.groups):
                f.write("o %s\n" % mat)
                for a, b, c in self.groups[mat]:
                    f.write("f %d %d %d\n" % (a + 1, b + 1, c + 1))

    def stats(self):
        n = sum(len(g) for g in self.groups.values())
        return dict(verts=len(self.verts), tris=n,
                    groups={k: len(v) for k, v in sorted(self.groups.items())})
