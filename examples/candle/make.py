#!/usr/bin/env python3
"""Candle at night: wax, wick, brass dish and table are meshes; the flame,
the air glow and the heat shimmer above it are volumes (cloud_render.py).

    python3 make.py scene                      # write the OBJs and Candle.alaya
    python3 make.py frame 0 out.png [backend]  # one frame
    python3 make.py video Candle.mp4 [backend] [frames] [height] [spp]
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
# Flame sits at z≈4.3; camera looks slightly down at it, portrait-free 16:9.
CAMERA = ("(camera (from 0 -9.6 5.0) (at 0 0 3.4) (up 0 0 1) (fov 34)"
          " (aperture .05))")
GRADE = ("(grade (exposure .25) (balance .97 1 1.08) (bloom .05) (vignette .22)"
         " (saturation 1.06) (grain .006) (despeckle 4))")
MATERIALS = {  # name: (rgb, roughness, metallic)
    "wax":   ((.86, .75, .58), .48, 0),
    "wick":  ((.045, .038, .034), .9, 0),
    "brass": ((.70, .53, .28), .38, .85),
    "wood":  ((.17, .105, .06), .27, 0),
    "wall":  ((.18, .155, .14), .9, 0)}
meshes = {name: ([], []) for name in MATERIALS}


def add(name, verts, faces):
    v, f = meshes[name]
    base = len(v)
    v.extend(verts)
    for face in faces:
        for i in range(1, len(face)-1):
            f.append((base+face[0]+1, base+face[i]+1, base+face[i+1]+1))


def lathe(name, profile, segs=64, warp=None):
    """Revolve a (radius, z) profile; warp(theta, r, z) -> (dr, dz)."""
    verts, faces = [], []
    rings = len(profile)
    for i, (r, z) in enumerate(profile):
        for k in range(segs):
            a = 2*math.pi*k/segs
            dr = dz = 0.
            if warp:
                dr, dz = warp(a, r, z)
            verts.append(((r+dr)*math.cos(a), (r+dr)*math.sin(a), z+dz))
    for i in range(rings-1):
        for k in range(segs):
            k2 = (k+1) % segs
            faces.append((i*segs+k, i*segs+k2, (i+1)*segs+k2, (i+1)*segs+k))
    add(name, verts, faces)


def blob(name, x, y, z, rx, ry, rz, rng, sides=9, rings=4):
    verts, faces = [], []
    for i in range(rings+1):
        phi = math.pi*i/rings
        for k in range(sides):
            a = 2*math.pi*k/sides
            s = 1+rng.uniform(-.15, .15)
            verts.append((x+rx*s*math.sin(phi)*math.cos(a),
                          y+ry*s*math.sin(phi)*math.sin(a), z+rz*math.cos(phi)))
    for i in range(rings):
        for k in range(sides):
            k2 = (k+1) % sides
            faces.append((i*sides+k, (i+1)*sides+k, (i+1)*sides+k2, i*sides+k2))
    add(name, verts, faces)


def wobble(theta, z):
    """Slow deterministic undulation of the wax column."""
    return (.018*math.sin(3*theta+.7) + .014*math.sin(5*theta-1.9)
            + .02*math.sin(1.3*z+2.1*math.sin(theta+.4))
            + .01*math.sin(2.7*z-1.2)*math.cos(theta))


DRIPS = [(.6, 1.5, .05), (2.4, 1.0, .04), (3.9, 1.9, .06), (5.3, .8, .035)]


def wax_warp(theta, r, z):
    """Wobbly column, melted rim, and drips frozen part-way down."""
    dr = wobble(theta, z)*r/.56
    dz = 0.
    if r > .3:  # outer wall only
        top = 3.88 + .1*math.sin(2*theta+.5) + .06*math.sin(4.3*theta)
        dz += max(0., z-top)*2.2          # pull the rim line ragged
        for a, length, amp in DRIPS:
            d = abs((theta-a+math.pi) % (2*math.pi)-math.pi)
            band = math.exp(-(d/.16)**2)
            depth = math.exp(-((top-length-z)/(.16*length))**2)
            dr += amp*band*depth/max(r, .01)*.4
    return dr, dz
def build():
    rng = random.Random(7)
    # Wax column: base flares slightly, wall up to the rim, over the ragged
    # lip, down the inside to a melted pool with a small mound at the wick.
    profile = [(.60, 0.), (.585, .25), (.575, .8), (.565, 1.6), (.56, 2.4),
               (.56, 3.2), (.555, 3.8)]
    profile += [(.50, 3.92), (.44, 3.84), (.425, 3.5), (.42, 3.18),
                (.30, 3.12), (.16, 3.22), (.07, 3.30)]
    lathe("wax", profile, segs=96, warp=wax_warp)
    # Wick: thin charred thread leaning a little toward the camera side.
    n = 8
    for i in range(n):
        t0, t1 = i/(n-1), (i+1)/(n-1)
        p0 = (.05*t0*t0, -.03*t0, 3.25+.95*t0)
        p1 = (.05*t1*t1, -.03*t1, 3.25+.95*t1)
        r = .034-.016*t0
        d = [b-a for a, b in zip(p0, p1)]
        length = math.sqrt(sum(x*x for x in d))
        d = [x/length for x in d]
        u = (d[1], -d[0], 0.)
        un = math.sqrt(sum(x*x for x in u)) or 1.
        u = [x/un for x in u]
        w = (d[1]*u[2]-d[2]*u[1], d[2]*u[0]-d[0]*u[2], d[0]*u[1]-d[1]*u[0])
        verts = []
        for p, rr in ((p0, r), (p1, .034-.016*t1)):
            for k in range(7):
                a = 2*math.pi*k/7
                verts.append(tuple(p[i]+rr*(math.cos(a)*u[i]+math.sin(a)*w[i])
                                   for i in range(3)))
        faces = [(k, (k+1) % 7, 7+(k+1) % 7, 7+k) for k in range(7)]
        add("wick", verts, faces)
    # Brass dish: foot ring, shallow well, raised lip; a few old wax drips.
    lathe("brass", [(.02, .02), (.5, .02), (.62, .10), (.66, .30), (.78, .40),
                    (1.05, .30), (1.35, .34), (1.55, .52), (1.62, .62),
                    (1.66, .58), (1.60, .40)], segs=96)
    for a, r0 in ((1.1, 1.0), (3.5, 1.25), (5.0, .95)):
        blob("brass", r0*math.cos(a), r0*math.sin(a), .38,
             .16, .16, .05, rng)
    # Table top and the wall behind; both are single quads split for the BVH.
    def quad(name, pts):
        add(name, pts, [(0, 1, 2), (0, 2, 3)])
    quad("wood", [(-30, -30, 0), (30, -30, 0), (30, 9, 0), (-30, 9, 0)])
    quad("wall", [(-30, 9, 0), (30, 9, 0), (30, 9, 24), (-30, 9, 24)])


def write_scene():
    build()
    lines = ["(scene (version 0.3)", " "+CAMERA, " "+GRADE,
             " (render (height 720) (spp 16) (depth 0) (aspect 1.78)"
             " (clamp 8))",
             ' (light "moon" (direction .35 .45 -.75) (color .5 .6 1)'
             ' (intensity .025))',
             ' (light "glow" (position 0 -.85 5.1) (color 1 .62 .32)'
             ' (intensity 4.5))',
             ' (light "ember" (position 0 -1.6 2.8) (color 1 .45 .22)'
             ' (intensity 2.8))',
             ' (light "room" (position 0 -5.5 1.5) (color 1 .52 .3)'
             ' (intensity 5))']
    for name, (rgb, rough, metal) in MATERIALS.items():
        lines.append(f' (material "{name}" (color {" ".join(map(str, rgb))})'
                     f' (roughness {rough}) (metallic {metal}))')
    for name, (verts, faces) in meshes.items():
        out = [f"v {x:.4f} {y:.4f} {z:.4f}" for x, y, z in verts]
        out += ["f "+" ".join(map(str, f)) for f in faces]
        (HERE/f"candle-{name}.obj").write_text("\n".join(out)+"\n")
        lines.append(f' (object "mesh-{name}" (mesh "candle-{name}.obj")'
                     f' (material "{name}"))')
    lines.append(")")
    (HERE/"Candle.alaya").write_text("\n".join(lines)+"\n")


def box(center, radius):
    return {"min": [c-r for c, r in zip(center, radius)],
            "max": [c+r for c, r in zip(center, radius)]}


WICK_TIP = (0., 0., 4.2)  # flame origin, matches the wick path above


def volumes(t):
    flame_c, flame_r = (0, 0, WICK_TIP[2]+1.05), (.85, .85, 1.35)
    haze_c, haze_r = (0, 0, 7.6), (1.4, 1.4, 1.4)
    air_c, air_r = (0, -2, 6), (16, 14, 8)
    out = [
        {"name": "flame", "bounds": box(flame_c, flame_r),
         "lobes": [{"center": list(flame_c), "radius": list(flame_r)}],
         "dr_volume": {"shader": "volumetricfire", "tint": [.25, .14, .07],
                       "params": {"origin": [WICK_TIP[0]-.036, WICK_TIP[1]-.016,
                                             WICK_TIP[2]],
                                  "up": [-.03, 0., 1.],
                                  "height": 1.85, "density": 5.6, "intensity": 2.6,
                                  "base-radius": .26, "noise-scale": 3.2,
                                  "phase": [0, 0, 0], "animation": 1}},
         # The shader stills the flame below f~.1; drifting origin and up
         # keeps the whole flame gently swaying.
         "motion": {"phase": [.7, .28, 2.2],
                    "origin": [.012, .006, 0.], "up": [.008, 0., 0.]},
         "direct_light": {"strength": 70., "radius": .5}},
        {"name": "air", "bounds": box(air_c, air_r),
         "lobes": [{"center": list(air_c), "radius": list(air_r)}],
         "dr_volume": {"shader": "volumetricfog", "tint": [.42, .47, .6],
                       "params": {"density": .003, "top": 14, "falloff": .25,
                                  "noise-scale": .06, "phase": [0, 0, 0],
                                  "turbulence": .4}},
         "motion": {"phase": [.08, .03, 0]}},
    ]
    # A second, smaller flame licks over the still base of the main shader:
    # with height .8 its frozen f<.08 zone is under 6 cm-tenths of a unit,
    # so the wick tip itself appears to flicker.
    lick_c, lick_r = (0, 0, WICK_TIP[2]+.42), (.42, .42, .62)
    out.append({"name": "wicklick", "bounds": box(lick_c, lick_r),
                "lobes": [{"center": list(lick_c), "radius": list(lick_r)}],
                "dr_volume": {"shader": "volumetricfire", "tint": [.3, .17, .08],
                              "params": {"origin": [WICK_TIP[0]-.02, WICK_TIP[1],
                                                    WICK_TIP[2]-.05],
                                         "height": .8, "density": 6.5,
                                         "intensity": 3.4, "base-radius": .17,
                                         "noise-scale": 6., "phase": [0, 0, 0],
                                         "animation": 1}},
                "motion": {"phase": [.9, .5, 3.2], "origin": [.05, .02, 0.]},
                "direct_light": {"strength": 3., "radius": .2}})
    return {"sun": [.35, .45, .75], "volumes": out,
            "heat_haze": {"bounds": box(haze_c, haze_r), "strength": .022},
            "volume_bounce_samples": 2}


def frame(n, target, backend="metal", height=360, spp=6):
    t = n/FPS
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)/"Volume.json"
        data.write_text(json.dumps(volumes(t)))
        subprocess.run([sys.executable, "cloud_render.py", str(HERE/"Candle.alaya"),
                        str(data), str(target), "--backend", backend,
                        "--time", str(t), "--height", str(height), "--spp", str(spp),
                        "--volume-grid-scale", ".6"], cwd=ROOT, check=True)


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
        height = int(sys.argv[5]) if len(sys.argv) > 5 else 720
        spp = int(sys.argv[6]) if len(sys.argv) > 6 else 12
        # Keep the frames on disk: encoding problems must not throw away a render.
        folder = ROOT/"build"/"candle-video"/"frames"
        folder.mkdir(parents=True, exist_ok=True)
        data = folder.parent/"Volume.json"
        # The motion phases advance with time, so bake one JSON for all frames.
        data.write_text(json.dumps(volumes(0)))
        subprocess.run([sys.executable, "cloud_render.py", str(HERE/"Candle.alaya"),
                        str(data), str(folder/"vid.png"), "--backend", backend,
                        "--frames", str(count), "--fps", str(FPS),
                        "--height", str(height), "--spp", str(spp),
                        "--volume-grid-scale", ".6"], cwd=ROOT, check=True)
        frames = sorted(folder.glob("vid_*.png"))
        assert len(frames) == count, f"expected {count} frames, got {len(frames)}"
        # Temporal denoise: the renderer leaves isolated firefly specks that
        # would twinkle; the equalizer keeps moving objects and drops static dots.
        subprocess.run(["ffmpeg", "-y", "-framerate", str(FPS), "-i",
                        str(folder/"vid_%04d.png"),
                        "-vf", "tmidequalizer=radius=2:sigma=.45,"
                               "hqdn3d=1.5:1.5:2:2",
                        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                        str(out)], check=True)


if __name__ == "__main__":
    main()