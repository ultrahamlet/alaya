"""Render a CPU turntable of the DR-displaced metaball test scene."""
import math
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SCENE = Path(__file__).with_name("DisplacementMetaball.alaya")
OUT = ROOT / "build/displacement_turntable"
N = int(os.getenv("TURN_N", "48"))
FPS = int(os.getenv("TURN_FPS", "24"))
HEIGHT = int(os.getenv("TURN_HEIGHT", "320"))
SPP = int(os.getenv("TURN_SPP", "32"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    base = SCENE.read_text()
    match = re.search(r"\(camera \(from ([^)]+)\) \(at ([^)]+)\)", base)
    if not match:
        raise ValueError("scene camera must have from and at vectors")
    eye = tuple(map(float, match.group(1).split()))
    target = tuple(map(float, match.group(2).split()))
    dx, dy = eye[0]-target[0], eye[1]-target[1]
    radius = math.hypot(dx, dy)
    start = math.atan2(dy, dx)
    env = dict(os.environ, BACKEND="cpu")
    env.pop("ALAYA_DISPLACEMENT_REFERENCE", None)

    for i in range(N):
        angle = start + math.tau*i/N
        camera = f"(camera (from {target[0]+radius*math.cos(angle):.6f} " \
                 f"{target[1]+radius*math.sin(angle):.6f} {eye[2]:.6f})"
        scene_text = re.sub(r"\(camera \(from [^)]+\)", camera, base, count=1)
        scene_text = re.sub(r"\(render \(height \d+\) \(spp \d+\)",
                            f"(render (height {HEIGHT}) (spp {SPP})", scene_text, count=1)
        scene = OUT / f"frame-{i:04d}.alaya"
        frame = OUT / f"frame-{i:04d}.ppm"
        scene.write_text(scene_text)
        proc = subprocess.run([str(ROOT/"alaya"), "sdf", str(scene), str(frame)],
                              cwd=ROOT, env=env, capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(f"frame {i+1}/{N} failed:\n{proc.stderr[-2000:]}")
        if i % 8 == 0 or i == N-1:
            print(f"frame {i+1}/{N}: yaw={(360*i/N):.1f}°; "
                  f"{proc.stderr.strip().splitlines()[-2] if proc.stderr.strip() else 'rendered'}",
                  flush=True)

    output = ROOT / "build/displacement-metaball-turntable.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
        "-i", str(OUT/"frame-%04d.ppm"), "-c:v", "libx264", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)
    ], check=True)
    print(f"wrote {output}", flush=True)


if __name__ == "__main__":
    main()
