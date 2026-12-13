"""Emit a variant OBJ with one part centered over the camera's target axis.

Usage: python3 focus_render.py <part|mat:m3_body> <focus_z> <out.obj>
The Alaya camera always looks at (0, 0, targetZ), so close-ups of distant
parts need the mesh translated under that axis.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import whale_body as wb
from whale_main import build_mesh, pose_mesh, pose


def centroid(mesh, key, offs=(0.0, 0.0, 0.0)):
    if key.startswith("pt:"):               # posed surface point t:phi_deg
        _, t, phi = key.split(":")
        p = pose(wb.ring_point(float(t), float(phi)))
        return (p[0] + offs[0], p[1] + offs[1], p[2] + offs[2])
    if key.startswith("mat:"):
        idx = [i for f in mesh.groups[key[4:]] for i in f]
    else:
        lo, hi = PARTS[key]
        idx = range(lo, hi)
    pts = [mesh.verts[i] for i in idx]
    n = len(pts)
    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n,
            sum(p[2] for p in pts) / n)


key, fz, out = sys.argv[1], float(sys.argv[2]), sys.argv[3]
mesh, PARTS = build_mesh()
offs = pose_mesh(mesh)
c = centroid(mesh, key, offs)
dx, dy, dz = -c[0], -c[1], fz - c[2]
mesh.verts = [(p[0] + dx, p[1] + dy, p[2] + dz) for p in mesh.verts]
mesh.write_obj(out)
print("focused %s at (%.2f, %.2f, %.2f) -> %s" % (key, c[0], c[1], c[2], out))
