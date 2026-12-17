"""DR bump shaders must be visible and follow their parameters on the CPU (needs a DR core)."""
import os
from pathlib import Path
import subprocess
import tempfile

from verify_displacement import ROOT, compare

SHAPES = {
    # Centred on the origin: the position is parallel to the normal, and half of it is negative.
    "sphere": "(sdf (sphere (radius 1)))",
    "box": "(sdf (box (half .9 .9 .9)))",
    "metaball": "(blob (iso 1) (ball (pos 0 0 0) (scale 1.6 1.6 1.6) (weight 3)))",
    "mesh": '(scale .8) (mesh "cube.obj")',
}
CUBE = "".join(f"v {x} {y} {z}\n" for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)) + \
    "f 1 2 4 3\nf 5 7 8 6\nf 1 5 6 2\nf 3 4 8 7\nf 1 3 7 5\nf 2 6 8 4\n"


def source(shape, extra="", eye="1.5 -6 3"):
    return f"""(scene (version 0.3)
 (camera (from {eye}) (at 0 0 0) (up 0 0 1) (fov 28))
 (render (height 160) (spp 12) (depth 2) (aspect 1))
 (light "key" (direction 1 1 -1) (color 1 1 1) (intensity 3))
 (material "m" (color .7 .45 .25) (roughness .5) (metallic 0){extra})
 (object "o" (material "m") {shape}))"""


def bump(params="", shader="dimpled"):
    return f' (bump (shader "{shader}"){params})'


def main():
    with tempfile.TemporaryDirectory(prefix="alaya-bump-") as tmp:
        folder = Path(tmp)
        (folder/"cube.obj").write_text(CUBE)

        def render(name, text):
            scene, image = folder/f"{name}.alaya", folder/f"{name}.ppm"
            scene.write_text(text)
            proc = subprocess.run([ROOT/"alaya", "sdf", scene, image], cwd=ROOT,
                                  env={**os.environ, "BACKEND": "cpu"}, capture_output=True, text=True)
            if proc.returncode:
                raise RuntimeError(proc.stderr[-2000:])
            return image

        def changed(a, b):
            return compare(a, b)[2]

        freq = " (param s-frequency 3) (param t-frequency 3)"
        for label, shape in SHAPES.items():
            plain = render("plain", source(shape))
            default = render("default", source(shape, bump()))
            coarse = render("coarse", source(shape, bump(freq)))
            raised = render("raised", source(shape, bump(freq+" (param reverse 1)")))
            results = changed(plain, coarse), changed(default, coarse), changed(coarse, raised)
            print(label, "bump %.1f%%, frequency %.1f%%, reverse %.1f%% of channels" % results, flush=True)
            assert min(results) > 3, label

        # The pattern has to reach the negative side too: look at it from there.
        box = SHAPES["box"]
        for eye in ("-1.5 -6 3", "1.5 6 3"):
            share = changed(render("a", source(box, "", eye)), render("b", source(box, bump(freq), eye)))
            assert share > 8, (eye, share)

        sphere, wood = SHAPES["sphere"], ' (shader "wood")'
        assert changed(render("a", source(sphere, wood)), render("b", source(sphere, wood+bump(freq)))) > 3
        low, high = (render(f"bumpy{v}", source(sphere, bump(f" (param bumpy-scale {v})", "bumpy"))) for v in (2, 9))
        assert changed(low, high) > 3
    print("PASS bump on SDF, metaball and mesh, parameters, negative side and surface shaders")


if __name__ == "__main__":
    main()
