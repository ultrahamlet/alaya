"""Render a 10-second looping metaball wiggle by animating waterwave parameters."""
import math
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SCENE = Path(__file__).with_name("DisplacementMetaball.alaya")
OUT = ROOT / "build/displacement_wiggle"
N = 120
RENDER_FPS = 12
OUTPUT_FPS = 24
HEIGHT = 240
SPP = 32
CAMERA_PULLBACK = 0.90


def replace_displacement(text, amp, lipschitz, freq, phase, crest, angle):
    pattern = r'\(displacement\s+\(shader "waterwave"\).*?\)\)'
    replacement = (
        f'(displacement (shader "waterwave") (amplitude {amp:.6f}) '
        f'(lipschitz {lipschitz:.6f}) (param freq {freq:.6f}) '
        f'(param phase {phase:.6f}) (param crest {crest:.6f}) '
        f'(param angle {angle:.6f}) (param detail .55))'
    )
    result, count = re.subn(pattern, replacement, text, count=1, flags=re.S)
    if count != 1:
        raise ValueError("could not find the waterwave displacement in the scene")
    return result


def main():
    backend = os.getenv("BACKEND")
    if backend in ("cuda", "metal") and os.getenv("ALAYA_SINGLE_FRAME") != "1":
        from wave_batch import render_loop
        render_loop(ROOT, N, frames, encode, backend)
        return
    single_frame()


def single_frame():
    OUT.mkdir(parents=True, exist_ok=True)
    for stale in OUT.glob("frame-*.*"):
        stale.unlink()
    env = dict(os.environ)
    env.setdefault("BACKEND", "cpu")
    env.pop("ALAYA_DISPLACEMENT_REFERENCE", None)

    for i, scene_text, amp, freq in frames():
        scene = OUT / f"frame-{i:04d}.alaya"
        frame = OUT / f"frame-{i:04d}.ppm"
        scene.write_text(scene_text)
        proc = subprocess.run(
            [str(ROOT / "alaya"), "sdf", str(scene), str(frame)],
            cwd=ROOT, env=env, capture_output=True, text=True)
        if proc.returncode:
            raise RuntimeError(f"frame {i+1}/{N} failed:\n{proc.stderr[-2000:]}")
        if i % 24 == 0 or i == N - 1:
            print(f"frame {i+1}/{N}: t={i/RENDER_FPS:.2f}s, amplitude={amp:.2f}, "
                  f"freq={freq:.2f}; {proc.stderr.strip().splitlines()[-2] if proc.stderr.strip() else 'rendered'}",
                  flush=True)

    encode(OUT, ROOT / "build")


def frames():
    base = SCENE.read_text()
    base = base.replace(
        '(color .58 .32 .13) (roughness .78) (metallic 0)',
        '(color .83 .57 .18) (roughness .025) (metallic 1)')
    match = re.search(r'\(camera \(from ([^)]+)\) \(at ([^)]+)\)', base)
    if not match:
        raise ValueError("scene camera must have from and at vectors")
    eye = tuple(map(float, match.group(1).split()))
    target = tuple(map(float, match.group(2).split()))
    offset = tuple((eye[j] - target[j]) * CAMERA_PULLBACK for j in range(3))
    start_yaw = math.atan2(eye[1] - target[1], eye[0] - target[0])
    for i in range(N):
        # Include the endpoint so frame 119 matches frame 0 exactly.
        t = 0.0 if i == N - 1 else math.tau * i / (N - 1)
        # Smooth periodic motion: every animated parameter returns to its
        # starting value at the loop boundary.
        amp = 0.30 + 0.18 * math.sin(t - 0.45)
        freq = 0.90 + 0.40 * math.sin(t + 0.35)
        crest = 0.38 + 0.30 * math.sin(t + 1.0)
        phase = 1.25 * math.sin(t) + 0.35 * math.sin(2 * t)
        angle = 18.0 + 24.0 * math.sin(t - 0.3)
        # waterwave's documented bound for detail=.55: L=5.1*freq*(1+crest)
        lipschitz = 5.1 * freq * (1.0 + crest)

        scene_text = replace_displacement(
            base, amp, lipschitz, freq, phase, crest, angle)
        yaw = start_yaw + t
        cam_x = target[0] + math.hypot(offset[0], offset[1]) * math.cos(yaw)
        cam_y = target[1] + math.hypot(offset[0], offset[1]) * math.sin(yaw)
        cam_z = target[2] + offset[2]
        camera = f"(camera (from {cam_x:.6f} {cam_y:.6f} {cam_z:.6f})"
        scene_text = re.sub(r'\(camera \(from [^)]+\)', camera,
                            scene_text, count=1)
        scene_text = re.sub(
            r'\(render \(height \d+\) \(spp \d+\)',
            f"(render (height {HEIGHT}) (spp {SPP})", scene_text, count=1)
        yield i, scene_text, amp, freq


def encode(OUT, destination):
    # Make the loop seam pixel-identical, including any stochastic render noise.
    (OUT / f"frame-{N-1:04d}.ppm").write_bytes(
        (OUT / "frame-0000.ppm").read_bytes())

    intermediate = destination / "displacement-metaball-wiggle-intermediate.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(RENDER_FPS),
        "-i", str(OUT / "frame-%04d.ppm"), "-c:v", "libx264", "-crf", "18",
        "-vf", f"minterpolate=fps={OUTPUT_FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir,"
              "hqdn3d=4:3:6:4.5,tpad=stop_mode=clone:stop_duration=0.125,"
              f"setpts=N/({OUTPUT_FPS}*TB)",
        "-frames:v", str(10 * OUTPUT_FPS),
        "-t", "10",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(intermediate)
    ], check=True)

    # Interpolation and temporal denoising can alter endpoint pixels. Extract
    # the finished frames, restore the exact first frame at the end, then make
    # a lossless all-intra H.264 master so the loop seam stays pixel-identical.
    sequence = OUT / "final_sequence"
    sequence.mkdir(exist_ok=True)
    for stale in sequence.glob("frame-*.ppm"):
        stale.unlink()
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(intermediate),
        "-fps_mode", "passthrough", str(sequence / "frame-%04d.ppm")
    ], check=True)
    final_frames = sorted(sequence.glob("frame-*.ppm"))
    if len(final_frames) != 10 * OUTPUT_FPS:
        raise RuntimeError(f"expected {10 * OUTPUT_FPS} encoded frames, got {len(final_frames)}")
    final_frames[-1].write_bytes(final_frames[0].read_bytes())

    output = destination / "displacement-metaball-wiggle-10s.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(OUTPUT_FPS),
        "-start_number", "1", "-i", str(sequence / "frame-%04d.ppm"),
        "-frames:v", str(10 * OUTPUT_FPS), "-t", "10", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "0", "-g", "1", "-keyint_min", "1",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output)
    ], check=True)
    print(f"wrote {output}", flush=True)


if __name__ == "__main__":
    main()
