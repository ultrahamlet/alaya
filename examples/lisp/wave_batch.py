"""Render the waterwave loop in one GPU process: compile once, then draw every frame."""
from dataclasses import replace
import hashlib
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time


def frame_data(scene):
    eye, target, up, fov = scene.camera
    (shader, params, amp, lip), = scene.displacements.values()
    values = dict(params)
    keys = ("freq", "phase", "crest", "angle", "detail")
    if shader != "waterwave" or set(values) != set(keys) or any(len(v) != 1 for v in values.values()):
        raise ValueError("Expected a single waterwave material with five scalar parameters")
    lens = 4.4 * math.tan(math.radians(fov / 2))
    return (*eye, *target, *up, lens, amp, lip, *(values[k][0] for k in keys))


def complete(file, width, height):
    header = f"P6\n{width} {height}\n255\n".encode()
    if not file.is_file() or file.stat().st_size != len(header) + width * height * 3:
        return False
    with file.open("rb") as stream:
        return stream.read(len(header)) == header


def render_loop(root, count, frames, encode, backend="cuda"):
    start = time.monotonic()
    sys.path.insert(0, str(root))
    from accelerator import check_cuda, device_code
    from graph import Blob, compile_graph
    from scene_ir import read_scene
    from sdf_render import generate, num, vec
    if backend not in ("cuda", "metal", "reference"):
        raise ValueError(f"Batch rendering needs cuda, metal or reference, got {backend}")
    if backend == "metal" and sys.platform != "darwin":
        raise RuntimeError("Metal requires macOS")
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg missing; install it before rendering")
    sources = [source for _, source, _, _ in frames()]
    if len(sources) != count or sources[-1] != sources[0]:
        raise ValueError("Expected matching endpoints")
    digest = hashlib.sha256("".join(sources).encode())
    for name in ("path.h", "cuda.cu", "metal.mm", "device_reference.cpp",
                 "wave_batch.hpp", "geometry.hpp", "render.cpp", "device_fields.h", "accelerator.py",
                 "graph.py", "blob.hpp", "sdf.hpp", "sdf_render.py", "examples/lisp/wave_batch.py"):
        digest.update((root / name).read_bytes())
    out = root / "build" / f"wave-{backend}" / digest.hexdigest()[:16]
    out.mkdir(parents=True, exist_ok=True)
    print(backend, "batch directory", out, flush=True)
    jobs = []
    for i, source in enumerate(sources[:-1]):
        path = out / f"frame-{i:04d}.alaya"
        path.write_text(source)
        scene = read_scene(path)
        if i == 0:
            first = scene
            (_, material, blob), = scene.flatten()
            if (not isinstance(blob, Blob) or len(blob.balls) > 8 or scene.shaders or
                    scene.bumps or list(scene.displacements) != [material]):
                raise ValueError("Batch requires one single-leaf waterwave blob")
            height = scene.render.height
            width = int(height * scene.aspect + .5)
        if (replace(scene, camera=first.camera, displacements=first.displacements) != first
                or list(scene.displacements) != [material]):
            raise ValueError("Only camera and wave parameters may change")
        if not complete(path.with_suffix(".ppm"), width, height):
            jobs.append(" ".join(map(str, (i, *frame_data(scene)))))
    print(f"{len(jobs)} frames to render, {count-1-len(jobs)} reused, last frame copied", flush=True)
    if jobs:
        for attempt in range(61) if backend == "cuda" else ():
            try:
                check_cuda()
                break
            except RuntimeError as exc:
                if "3072 MiB" not in str(exc) or attempt == 60:
                    raise
                time.sleep(5)
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            folder = Path(tmp)
            # No subdivision for this scene. Restore the animated root margin on device.
            code, paths = compile_graph(replace(first, displacements={}), generate, vec, num)
            if paths:
                raise ValueError("External geometry is unsupported")
            (folder / "field.inc").write_text(code)
            (folder / "device.inc").write_text(device_code(first, generate, vec, num))
            flags = ["-std=c++17", "-O3", "-DALAYA_WAVE_BATCH", "-I" + tmp]
            obj, exe = folder / "host.o", folder / "render"
            before = time.monotonic()
            subprocess.run(["c++", *flags, "-pthread", "-DGPU", "-DALAYA_SDF",
                            "-c", "render.cpp", "-o", obj], cwd=root, check=True)
            if backend == "cuda":
                build = ["nvcc", *flags, "-DALAYA_ACCEL", "-arch=native", "cuda.cu", obj]
            elif backend == "metal":
                build = ["c++", *flags, "-DALAYA_ACCEL", "-fobjc-arc", "metal.mm", obj,
                         "-framework", "Metal", "-framework", "Foundation"]
            else:
                build = ["c++", *flags, "device_reference.cpp", obj]
            subprocess.run([*build, "-o", exe], cwd=root, check=True)
            ready = time.monotonic()
            print(f"Compile + link {ready-before:.3f}s", flush=True)
            args = [height, first.render.spp, 8, 8, 5.3, 18.6, first.render.depth, 0, 1, .85]
            subprocess.run([exe, "-", "-", *map(str, args)], cwd=root, check=True,
                           env={**os.environ, "ALAYA_WAVE_OUT": str(out),
                                "ALAYA_METAL_SCENE": str(folder / "device.inc")},
                           input="\n".join(jobs)+"\n", text=True)
            print(f"{backend} process {time.monotonic()-ready:.3f}s", flush=True)
    if not all(complete(out / f"frame-{i:04d}.ppm", width, height) for i in range(count-1)):
        raise RuntimeError("Incomplete batch; rerun to resume")
    rendered = time.monotonic()
    print(f"Before encoding {rendered-start:.3f}s", flush=True)
    encode(out, out)
    end = time.monotonic()
    print(f"Encoding {end-rendered:.3f}s, total {end-start:.3f}s")
