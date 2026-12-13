"""Assemble the whale, run numeric checks, pose it, write build/tower.obj."""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from whale_mesh import Mesh
import whale_body as wb
from whale_parts import (build_tail, build_flipper, build_dorsal, build_eyes,
                         vsub, vmul)

OUT = Path("/home/bill-fox/opt/Alaya2-20261213-151042-69374/Alaya2/build/tower.obj")
COPY = Path(__file__).resolve().parent / "whale.obj"


def inside_body(p, tol=1.0):
    """Ellipse test: is local point p inside the body cross-section at x?"""
    t = min(1.0, max(0.0, p[0] / wb.L_BODY))
    w = wb.half_width(t)
    h = wb.depth_top(t) if p[2] >= wb.spine_z(t) else wb.depth_bot(t)
    if w * tol < 1e-4 or h * tol < 1e-4:
        return False                      # degenerate pole sections are outside
    return (p[1] / (w * tol)) ** 2 + ((p[2] - wb.spine_z(t)) / (h * tol)) ** 2 <= 1.0


def build_mesh():
    mesh = Mesh()
    body_sl = wb.build_body(mesh)
    tail_sl = build_tail(mesh)
    flip_r = build_flipper(mesh, +1)
    flip_l = build_flipper(mesh, -1)
    dors_sl = build_dorsal(mesh)
    eye_sl = build_eyes(mesh)
    eye_range = (eye_sl[0][0], eye_sl[-1][1])
    parts = {"body": body_sl, "tail": tail_sl, "flipR": flip_r,
             "flipL": flip_l, "dorsal": dors_sl, "eyes": eye_range}
    return mesh, parts


def root_inside(mesh, lo, ncol_verts):
    tot = ins = 0
    for i in range(lo, min(lo + ncol_verts, len(mesh.verts))):
        tot += 1
        ins += inside_body(mesh.verts[i])
    return ins, tot


PITCH = math.radians(27.0)     # about world Y; nose end rises, tail drops
ROLL = math.radians(7.0)       # gentle roll about the body axis


def pose(p):
    x, y, z = p
    y1 = y * math.cos(ROLL) - z * math.sin(ROLL)
    z1 = y * math.sin(ROLL) + z * math.cos(ROLL)
    return (x * math.cos(PITCH) + z1 * math.sin(PITCH),
            y1, -x * math.sin(PITCH) + z1 * math.cos(PITCH))


def pose_mesh(mesh, clearance=1.6):
    posed = [pose(p) for p in mesh.verts]
    xs = [p[0] for p in posed]
    ys = [p[1] for p in posed]
    zs = [p[2] for p in posed]
    dx = -(min(xs) + max(xs)) / 2
    dy = -(min(ys) + max(ys)) / 2
    dz = clearance - min(zs)
    mesh.verts = [(p[0] + dx, p[1] + dy, p[2] + dz) for p in posed]
    return dx, dy, dz


def checks(mesh, parts):
    ins_r, tot_r = root_inside(mesh, parts["flipR"][0], 30)
    ins_l, tot_l = root_inside(mesh, parts["flipL"][0], 30)
    ins_d, tot_d = root_inside(mesh, parts["dorsal"][0], 34)
    tail_in = sum(1 for i in range(parts["tail"][0], parts["tail"][1])
                  if inside_body(mesh.verts[i]))
    print("flipper roots inside body: R %d/%d  L %d/%d" % (ins_r, tot_r, ins_l, tot_l))
    print("dorsal root inside body: %d/%d" % (ins_d, tot_d))
    print("tail verts strictly inside peduncle:", tail_in)
    assert ins_r == tot_r and ins_l == tot_l, "flipper root pokes out of body"
    assert ins_d == tot_d, "dorsal root pokes out of body"
    assert tail_in > 0, "tail does not intersect the peduncle"


def audit(mesh):
    tiny = 0
    for g in mesh.groups.values():
        for a, b, c in g:
            pa, pb, pc = mesh.verts[a], mesh.verts[b], mesh.verts[c]
            e1 = tuple(pb[k] - pa[k] for k in range(3))
            e2 = tuple(pc[k] - pa[k] for k in range(3))
            nx = e1[1] * e2[2] - e1[2] * e2[1]
            ny = e1[2] * e2[0] - e1[0] * e2[2]
            nz = e1[0] * e2[1] - e1[1] * e2[0]
            if nx * nx + ny * ny + nz * nz <= 1e-22:
                tiny += 1
    print("stats:", mesh.stats(), "degenerate:", tiny)
    assert tiny == 0, "degenerate triangles present"


if __name__ == "__main__":
    mesh, parts = build_mesh()
    for name, (lo, hi) in parts.items():
        print("%-6s bbox %s" % (name, mesh.slice_bbox(lo, hi)))
    checks(mesh, parts)          # local-frame attachment asserts
    pose_mesh(mesh)
    wz = [v[2] for v in mesh.verts]
    assert min(wz) > 0.8, "whale touches the ground"
    xs = [v[0] for v in mesh.verts]
    ys = [v[1] for v in mesh.verts]
    print("world bbox x(%.2f..%.2f) y(%.2f..%.2f) z(%.2f..%.2f)" % (
        min(xs), max(xs), min(ys), max(ys), min(wz), max(wz)))
    audit(mesh)
    mesh.write_obj(COPY)
    mesh.write_obj(OUT)
    print("wrote", COPY, "and", OUT)
