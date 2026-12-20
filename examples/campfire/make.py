#!/usr/bin/env python3
"""Campfire at night in a forest: fire, smoke and sparks are volumes (cloud_render.py).

    python3 make.py scene                      # write the OBJs and Campfire.alaya
    python3 make.py frame 0 out.png [backend]  # one frame
    python3 make.py video Campfire.mp4 [backend] [frames] [height] [spp]

The trees and ground are meshes. Frame n is rendered at t = n/FPS; the fire, smoke and mist
move by volume motion, the sparks are small fire volumes placed per frame.
"""
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FPS = 24
CAMERA = "(camera (from 0 -7.5 1.7) (at 0 0 2.1) (up 0 0 1) (fov 42))"
MATERIALS = {  # name: (rgb, roughness)
    "ground": ((.05, .045, .035), .95), "bark": ((.07, .045, .03), .9),
    "pine": ((.02, .07, .035), .85), "pine2": ((.03, .09, .04), .85),
    "log": ((.12, .06, .03), .85), "char": ((.025, .02, .018), .9),
    "stone": ((.13, .125, .12), .9)}
meshes = {name: ([], []) for name in MATERIALS}


def add(name, verts, faces):
    v, f = meshes[name]
    base = len(v)
    v.extend(verts)
    for face in faces:
        for i in range(1, len(face)-1):
            f.append((base+face[0]+1, base+face[i]+1, base+face[i+1]+1))


def cylinder(name, p0, p1, r0, r1, sides=10):
    d = [b-a for a, b in zip(p0, p1)]
    length = math.sqrt(sum(x*x for x in d))
    d = [x/length for x in d]
    helper = (1, 0, 0) if abs(d[0]) < .9 else (0, 1, 0)
    u = [d[1]*helper[2]-d[2]*helper[1], d[2]*helper[0]-d[0]*helper[2], d[0]*helper[1]-d[1]*helper[0]]
    n = math.sqrt(sum(x*x for x in u))
    u = [x/n for x in u]
    w = [d[1]*u[2]-d[2]*u[1], d[2]*u[0]-d[0]*u[2], d[0]*u[1]-d[1]*u[0]]
    verts = []
    for p, r in ((p0, r0), (p1, r1)):
        for k in range(sides):
            a = 2*math.pi*k/sides
            verts.append(tuple(p[i]+r*(math.cos(a)*u[i]+math.sin(a)*w[i]) for i in range(3)))
    faces = [(k, (k+1) % sides, sides+(k+1) % sides, sides+k) for k in range(sides)]
    faces.append(tuple(reversed(range(sides))))
    faces.append(tuple(sides+k for k in range(sides)))
    add(name, verts, faces)


def cone(name, x, y, z, radius, height, rng, sides=12):
    verts = [(x, y, z+height)]
    for k in range(sides):
        a = 2*math.pi*k/sides
        r = radius*(1+rng.uniform(-.12, .12))
        verts.append((x+r*math.cos(a), y+r*math.sin(a), z))
    faces = [(0, 1+(k+1) % sides, 1+k) for k in range(sides)]
    faces.append(tuple(reversed([1+k for k in range(sides)])))
    add(name, verts, faces)


def blob(name, x, y, z, rx, rz, rng, sides=9, rings=4):
    verts, faces = [], []
    for i in range(rings+1):
        phi = math.pi*i/rings
        for k in range(sides):
            a = 2*math.pi*k/sides
            s = 1+rng.uniform(-.15, .15)
            verts.append((x+rx*s*math.sin(phi)*math.cos(a), y+rx*s*math.sin(phi)*math.sin(a), z+rz*math.cos(phi)))
    for i in range(rings):
        for k in range(sides):
            k2 = (k+1) % sides
            faces.append((i*sides+k, (i+1)*sides+k, (i+1)*sides+k2, i*sides+k2))
    add(name, verts, faces)


def build():
    rng = random.Random(11)
    ring = [(60*math.cos(2*math.pi*k/48), 60*math.sin(2*math.pi*k/48), 0) for k in range(48)]
    add("ground", [(0, 0, 0)]+ring, [(0, 1+k, 1+(k+1) % 48) for k in range(48)])
    for k in range(7):
        a = 2*math.pi*k/7
        blob("stone", 1.0*math.cos(a), 1.0*math.sin(a), .06, .22, .17, rng)
    for k in range(5):
        a = 2*math.pi*k/5+.3
        cylinder("log", (.75*math.cos(a), .75*math.sin(a), .12), (.12*math.cos(a), .12*math.sin(a), 1.0), .09, .06)
    cylinder("char", (-.5, -.1, .1), (.5, .15, .12), .1, .1)
    cylinder("char", (-.2, .5, .12), (.15, -.5, .1), .09, .09)
    trees = []
    while len(trees) < 90:
        x, y = rng.uniform(-24, 24), rng.uniform(3.5, 34)
        if any((x-a)**2+(y-b)**2 < 4 for a, b, _ in trees):
            continue
        trees.append((x, y, rng.uniform(7, 14)))
    for x, y, h in trees:
        cylinder("bark", (x, y, 0), (x, y, h*.85), .28*h/10, .1*h/10)
        for layer in range(5):
            cone("pine" if (layer+int(x)) % 2 else "pine2", x, y, h*(.18+.15*layer),
                 h*.2*(1-layer*.16), h*.34, rng)
    for x, y, h in ((-6.5, -2, 12), (7, -1, 13), (-9.5, 3, 11)):
        cylinder("bark", (x, y, 0), (x, y, h), .4, .22)


def write_scene():
    build()
    lines = ["(scene (version 0.3)", " "+CAMERA, " (render (height 540) (spp 16) (depth 0))",
             ' (light "moon" (direction .3 .6 -.7) (color .5 .62 1) (intensity .22))']
    for name, (rgb, rough) in MATERIALS.items():
        lines.append(f' (material "{name}" (color {" ".join(map(str, rgb))}) (roughness {rough}) (metallic 0))')
    for name, (verts, faces) in meshes.items():
        out = [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in verts]
        out += ["f "+" ".join(map(str, f)) for f in faces]
        (HERE/f"campfire-{name}.obj").write_text("\n".join(out)+"\n")
        lines.append(f' (object "mesh-{name}" (mesh "campfire-{name}.obj") (material "{name}"))')
    lines.append(")")
    (HERE/"Campfire.alaya").write_text("\n".join(lines)+"\n")


def box(center, radius):
    return {"min": [c-r for c, r in zip(center, radius)], "max": [c+r for c, r in zip(center, radius)]}


def volumes(t):
    fire_c, fire_r = (0, 0, 1.0), (.75, .75, 1.1)
    smoke_c, smoke_r = (.9, 0, 4.2), (1.7, 1.3, 2.9)
    fog_c, fog_r = (0, 12, 5), (26, 24, 5)
    out = [
        {"name": "fire", "bounds": box(fire_c, [r+.05 for r in fire_r]),
         "lobes": [{"center": list(fire_c), "radius": list(fire_r)}],
         "dr_volume": {"shader": "volumetricfire", "tint": [.22, .13, .07],
                       "params": {"origin": [0, 0, .25], "height": 1.9, "density": 3.4, "intensity": 1.5,
                                  "base-radius": .62, "noise-scale": 2.3, "phase": [0, 0, 0], "animation": 1}},
         "motion": {"phase": [.88, .31, 2.1]}, "direct_light": {"strength": 3.0, "radius": .4}},
        {"name": "smoke", "bounds": box(smoke_c, [r+.05 for r in smoke_r]),
         "lobes": [{"center": list(smoke_c), "radius": list(smoke_r)}],
         "dr_volume": {"shader": "volumetricsmoke", "tint": [.5, .5, .52],
                       "params": {"origin": [0, 0, 1.7], "wind": [.55, .1, 0], "height": 5.2, "base-radius": .35,
                                  "spread": 1.2, "density": .5, "noise-scale": 1.3, "turbulence": 1.2,
                                  "phase": [0, 0, 0]}},
         "motion": {"phase": [.5, -.2, 1.2]}, "scatter_emission": True},
        {"name": "mist", "bounds": box(fog_c, [r+.05 for r in fog_r]),
         "lobes": [{"center": list(fog_c), "radius": list(fog_r)}],
         "dr_volume": {"shader": "volumetricfog", "tint": [.5, .6, .9],
                       "params": {"density": .012, "top": 8, "falloff": .3, "noise-scale": .08,
                                  "phase": [0, 0, 0], "turbulence": .6}},
         "motion": {"phase": [.15, .05, 0]}}]
    # Each spark slot restarts when its life ends, rises and drifts with the flame, and dims as it ages.
    for slot in range(5):
        rng = random.Random(100+slot)
        life, offset = rng.uniform(1.1, 2.0), rng.uniform(0, 2)
        cycle, age = divmod(t+offset, life)
        local = random.Random(1000*slot+int(cycle))
        a, r0, v = local.uniform(0, 2*math.pi), local.uniform(0, .25), local.uniform(1.6, 2.6)
        k = age/life
        pos = (r0*math.cos(a)+.35*math.sin(age*3+slot)*k+.4*k,
               r0*math.sin(a)+.2*math.cos(age*2.3+slot)*k,
               .9+v*age-.3*age*age)
        size = .2
        out.append({
            "name": f"spark{slot}", "bounds": box(pos, [size*1.5]*3),
            "lobes": [{"center": list(pos), "radius": [size]*3}],
            "dr_volume": {"shader": "volumetricfire", "tint": [.5, .2, .05],
                          "params": {"origin": [pos[0], pos[1], pos[2]-size], "height": size*2.2,
                                     "density": 20.0, "intensity": 60.0*max(.05, 1-k), "base-radius": size*.8,
                                     "noise-scale": 1, "phase": [0, 0, 0], "animation": 0}}})
    return {"sun": [.3, .6, .7], "volumes": out, "volume_bounce_samples": 2}


def frame(n, target, backend="metal", height=270, spp=4):
    t = n/FPS
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)/"Volume.json"
        data.write_text(json.dumps(volumes(t)))
        subprocess.run([sys.executable, "cloud_render.py", str(HERE/"Campfire.alaya"), str(data), str(target),
                        "--backend", backend, "--time", str(t), "--height", str(height),
                        "--spp", str(spp), "--volume-grid-scale", "0.5"], cwd=ROOT, check=True)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scene"
    if cmd == "scene":
        write_scene()
    elif cmd == "frame":
        frame(int(sys.argv[2]), Path(sys.argv[3]).resolve(), *(sys.argv[4:5] or ["metal"]))
    elif cmd == "video":
        out = Path(sys.argv[2]).resolve()
        backend = sys.argv[3] if len(sys.argv) > 3 else "metal"
        count = int(sys.argv[4]) if len(sys.argv) > 4 else 96
        height = int(sys.argv[5]) if len(sys.argv) > 5 else 540
        spp = int(sys.argv[6]) if len(sys.argv) > 6 else 6
        with tempfile.TemporaryDirectory() as tmp:
            for n in range(count):
                frame(n, Path(tmp)/f"f{n:04d}.png", backend, height, spp)
                print("frame", n, flush=True)
            subprocess.run(["ffmpeg", "-y", "-framerate", str(FPS), "-i", f"{tmp}/f%04d.png", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", str(out)], check=True)


if __name__ == "__main__":
    main()
