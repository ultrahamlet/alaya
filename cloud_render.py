"""Render an Alaya graph with a CPU volume specified in a companion JSON file."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from graph import Graph, compile_graph
from run import png
from scene_ir import read_scene
from sdf_render import generate, num, vec


def triplet(value):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("expected a three-number vector")
    if any(type(x) not in (float, int) or abs(x) > 10000 for x in value):
        raise ValueError("vector entries must be finite and within ±10000")
    return value


def volume_source(settings):
    bounds = settings["bounds"]
    lower, upper = (triplet(bounds[key]) for key in ("min", "max"))
    if any(a >= b for a, b in zip(lower, upper)):
        raise ValueError("cloud bounds must have positive extent")
    seed = settings["seed"]
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed must be an unsigned 32-bit integer")
    sun = triplet(settings["sun"])
    if not any(sun):
        raise ValueError("sun direction cannot be zero")
    lobes = settings["lobes"]
    if not 1 <= len(lobes) <= 96:
        raise ValueError("expected 1–96 cloud lobes")
    entries = []
    for lobe in lobes:
        center, radius = (triplet(lobe[key]) for key in ("center", "radius"))
        if min(radius) <= 0:
            raise ValueError("cloud radii must be positive")
        if any(c-r < a or c+r > b for c,r,a,b in zip(center,radius,lower,upper)):
            raise ValueError("cloud lobes must fit inside the volume bounds")
        entries.append(f"  {{{vec(center)}, {vec(radius)}}}")
    return (
        f"constexpr F cloudMin={vec(lower)}, cloudMax={vec(upper)}, cloudSun={vec(sun)};\n"
        f"constexpr unsigned cloudSeed={seed}u;\n"
        "constexpr CloudLobe cloudLobes[]={\n" + ",\n".join(entries) + "\n};\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("volume", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--height", type=int)
    parser.add_argument("--spp", type=int)
    args = parser.parse_args()
    if args.output.suffix.lower() != ".png":
        parser.error("output must have a .png extension")
    scene = read_scene(args.scene)
    if not isinstance(scene, Graph):
        parser.error("expected an Alaya scene graph")
    height = scene.render.height if args.height is None else args.height
    spp = scene.render.spp if args.spp is None else args.spp
    if not (32 <= height <= 2160 and 1 <= spp <= 128):
        parser.error("height must be 32–2160 and spp must be 1–128")
    field, assets = compile_graph(scene, generate, vec, num)
    volume = volume_source(json.loads(args.volume.read_text()))
    with tempfile.TemporaryDirectory(prefix="cloud-", dir=Path("build").resolve()) as tmp:
        folder = Path(tmp)
        (folder/"field.inc").write_text(field)
        (folder/"cloud_scene.inc").write_text(volume)
        exe, ppm = folder/"cloud-render", folder/"image.ppm"
        subprocess.run([os.environ.get("CXX", "c++"), "-std=c++17", "-O3", "-pthread",
                        "-DALAYA_SDF", "-DALAYA_CLOUDS", "-I"+str(folder),
                        "render.cpp", "-o", exe], check=True)
        subprocess.run([exe, "-", ppm, str(height), str(spp), "0", "0", "0",
                        "0", "0", "0", "1", ".86", *assets], check=True)
        png(ppm, args.output)


if __name__ == "__main__":
    main()
