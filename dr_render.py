"""CPU-only DR surface evaluation for Alaya graph scenes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from graph import compile_graph, Graph
from run import png
from scene_ir import read_scene
from sdf_render import generate, num, vec


def bindings(scene, config):
    if not isinstance(config, dict) or set(config) - scene.materials.keys():
        raise ValueError("Check material names in DR mapping")
    lines = ["constexpr Binding bindings[]={"]
    for name in scene.materials:
        entry = config.get(name, {})
        if not isinstance(entry, dict) or set(entry) - {"shader", "scale", "axis"}:
            raise ValueError(f"Invalid DR parameters for {name}")
        kind = entry.get("shader", "plain")
        scale = entry.get("scale", 1)
        axis = entry.get("axis", 1)
        if kind not in ("wood", "marble", "brick", "ceramic", "plain"):
            raise ValueError(f"Unsupported DR shader {kind}")
        if type(scale) not in (int, float) or not 0 < scale <= 1000:
            raise ValueError("Invalid scale")
        if type(axis) is not int or axis not in (0, 1, 2):
            raise ValueError("Invalid axis")
        lines.append(f"    {{{kind}, {float(scale)}, {axis}}},")
    if not scene.materials:
        raise ValueError("DR requires a named material")
    return "\n".join(lines) + "\n};\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("mapping", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--height", type=int)
    parser.add_argument("--grid", type=int, choices=range(1, 6), default=3)
    args = parser.parse_args()
    scene = read_scene(args.scene)
    if not isinstance(scene, Graph) or args.output.suffix.lower() != ".png":
        parser.error("Expected a graph scene and PNG output")
    height = args.height if args.height is not None else scene.render.height
    if not 32 <= height <= 3072:
        parser.error("Height outside 32–3072")
    mapping = bindings(scene, json.loads(args.mapping.read_text()))
    field, meshes = compile_graph(scene, generate, vec, num)
    projects = Path.home() / "Projects"
    sqm = Path(os.getenv("SQM_DIST", projects / "sqm/dist")).resolve()
    core = Path(os.getenv("DR_CORE", projects / "dr_sbcl/lib/shader.core")).resolve(strict=True)
    # Reuse the same Perlin tables and functions as the local SQM host.
    source = (sqm / "shade_dr.cpp").read_text()
    start = source.index("static const unsigned char perm256[256]")
    end = source.index("\n}", source.index("static double perlin3(", start)) + 2
    with tempfile.TemporaryDirectory(dir=Path("build").resolve()) as tmp:
        folder = Path(tmp)
        (folder/"dr_noise.inc").write_text(source[start:end])
        (folder/"field.inc").write_text(field)
        (folder/"bindings.inc").write_text(mapping)
        exe = folder/"dr"
        image = folder/"render.ppm"
        tls = folder / "tls.o"
        subprocess.run(["cc", "-std=c11", "-O2", "-c", sqm / "dr_shader_tls.c", "-o", tls], check=True)
        subprocess.run(["c++", "-std=c++17", "-O3", "-pthread", "-Wl,-export_dynamic", "-DALAYA_SDF",
                        "-DALAYA_DR", "-I"+str(folder), "-I"+str(sqm),
                        "render.cpp", tls, "-o", exe], check=True)
        subprocess.run([exe,"-",image,str(height),str(args.grid**2),"8","8","5.3","18.6",
                        "0","0","1",".85",*meshes],check=True,env={**os.environ,"DR_CORE":str(core)})
        png(image,args.output)


if __name__ == "__main__":
    main()
