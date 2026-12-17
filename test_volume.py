"""Volumes in the path tracer: absorption, shafts behind objects, and surface shaders in the same image.

Needs SBCL and dr_sbcl. `python3 test_volume.py cuda` also compares CUDA with the CPU.
"""
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from graph import read_graph, write_graph
from scene_ir import parse

ROOT = Path(__file__).resolve().parent
EVEN = """(defvar evenfog-shader)
(setq evenfog-shader (make-shader evenfog :keyword :volume
  (((density float) 0.1) ((glow color) (make-color 0 0 0)))
  (enter () (setvar t density) (setvar Cl (make-color 1 1 1)) (setvar Oi (make-color 1 1 1)) (setvar Ci glow))))
(compile-shader evenfog-shader)
(append-shader evenfog-shader)
"""
PAINT = """(defvar flatpaint-shader)
(setq flatpaint-shader (make-shader flatpaint :keyword :surface
  (((paint color) (make-color 1 0 0)))
  (enter () (setvar Oi Os) (setvar Ci paint))))
(compile-shader flatpaint-shader)
(append-shader flatpaint-shader)
"""
LIT = """(defvar litpaint-shader)
(setq litpaint-shader (make-shader litpaint :keyword :surface
  (((paint color) (make-color 1 0 0)) ((spot float) 0))
  (enter (((got color) (make-color 0 0 0)) ((lj float) 0))
   (repeat (lj (lightcount)) (if (> (lightsel lj) 0) (setvar got (+ got (* Cl (max 0 (dot N L)))))))
   (setvar Oi Os) (setvar Ci (* paint (+ got (* spot (ambient))))))))
(compile-shader litpaint-shader)
(append-shader litpaint-shader)
"""


def scene(volume="", extra="", shader='(shader "flatpaint.lisp" (paint 0 0 0))', light="(intensity 0)", depth=0):
    """Look along +y at a self-lit screen 10 units behind the middle of the fog."""
    return f"""(scene (version 0.3)
 (camera (from 0 -20 10) (at 0 0 10) (up 0 0 1) (fov 20))
 (render (height 96) (spp 64) (depth {depth}) (aspect 1))
 (light "sun" (direction 1 0 0) (color 1 1 1) {light})
 (material "paint" (color 1 1 1) (roughness 1) (metallic 0) {shader})
 (object "screen" (material "paint") (offset 0 10 10) (radius 60) (sdf (box (half 30 30 .1)))){extra}
 {volume})"""


def fog(params="", more=""):
    return f'(volume "fog" (shader "evenfog.lisp" {params}) (min -8 -5 2) (max 8 5 18) {more})'


def linear(level):
    """Undo the gamma, tone curve and exposure of the renderer."""
    y, low, high = (level/255)**2.2, 0., 50.
    for _ in range(60):
        x = (low+high)/2
        low, high = (x, high) if x*(2.51*x+.03)/(x*(2.43*x+.59)+.14) < y else (low, x)
    return low/.85


def main():
    backends = ["cpu", *sys.argv[1:]]
    with tempfile.TemporaryDirectory(prefix="alaya-volume-") as tmp:
        folder = Path(tmp)
        (folder/"evenfog.lisp").write_text(EVEN)
        (folder/"flatpaint.lisp").write_text(PAINT)
        (folder/"litpaint.lisp").write_text(LIT)

        def render(text, backend):
            (folder/"s.alaya").write_text(text)
            proc = subprocess.run([ROOT/"alaya", folder/"s.alaya", folder/"s.ppm"], cwd=ROOT, text=True,
                                  env={**os.environ, "BACKEND": backend, "ALAYA_STRICT_GPU": "1"}, capture_output=True)
            assert proc.returncode == 0, proc.stderr[-3000:]
            data = (folder/"s.ppm").read_bytes()
            return data[len(data)-96*96*3:]

        def level(image, x, y, radius=3):
            block = [image[3*(96*j+i)] for j in range(y-radius, y+radius+1) for i in range(x-radius, x+radius+1)]
            return linear(sum(block)/len(block))

        def near(value, expected, label):
            print(f"{label}: {value:.4f}, expected {expected:.4f}", flush=True)
            assert abs(value-expected) < .02*max(expected, .3), label

        white = '(shader "flatpaint.lisp" (paint .5 .5 .5))'
        post = ' (object "post" (material "paint") (offset -14 0 22) (radius 20) (sdf (box (half 1 12 12))))'
        images = {}
        for backend in backends:
            print("--", backend)
            # 10 units of density .1 leave 1/e of the screen. Ambient light fills in the rest.
            none = more = "(ambient 0 0 0)"
            near(level(render(scene(fog("", none), shader=white), backend), 48, 48), .5/math.e, "absorption")
            near(level(render(scene(fog("", "(ambient .5 .5 .5)")), backend), 48, 48), .5*(1-1/math.e), "ambient")
            near(level(render(scene(fog("(glow .5 .5 .5)", none)), backend), 48, 48), .5*(1-1/math.e), "emission")
            # Sunlight crosses 8 units of fog to reach the middle: one scattering, isotropic.
            sun = dict(light="(intensity 4)")
            thin = fog("(density .01)", none+" (anisotropy 0) (shadow-steps 8)")
            expected = 4/(4*math.pi)*(1-math.exp(-.1))*math.exp(-.08)
            near(level(render(scene(thin, **sun), backend), 48, 48), expected, "sunlight")
            # A post beside the fog, out of view, keeps the sun from everything above z = 10.
            near(level(render(scene(thin, post, **sun), backend), 48, 80), expected, "below the shadow")
            assert level(render(scene(thin, post, **sun), backend), 48, 10) < .1*expected
            print("object shadow in the fog: PASS")
            # A surface shader asks for light through the fog, then still has to find its own parameters.
            lit = scene(fog("(density .05)", none+" (anisotropy 0) (shadow-steps 8)"), shader='(shader "litpaint.lisp" (paint .9 .6 .3))',
                        light="(intensity 0)").replace('(direction 1 0 0)', '(direction 0 1 0)')
            bright = lit.replace("(intensity 0)", "(intensity 2)")
            seen = level(render(bright, backend), 48, 48)
            # Light enters and leaves on the same side. tau = .5 each way for the screen.
            scattered = 2/(4*math.pi)*(1-math.exp(-1))/2
            near(seen, 2*.9/math.pi*math.exp(-1)+scattered, "surface shader lit through fog")
            # Surface shader, plain material, glass and fog together.
            mixed = ' (material "glass" (color .9 1 .9) (roughness .1) (metallic 0) (ior 1.4))' \
                ' (material "plain" (color .7 .3 .2) (roughness .6) (metallic 0))' \
                ' (object "g" (material "glass") (offset -2 -2 11) (radius 2) (sdf (sphere (radius 1))))' \
                ' (object "p" (material "plain") (offset 2 -1 9) (radius 2) (sdf (sphere (radius 1))))'
            images[backend] = render(scene(fog("(density .05)"), mixed, '(shader "litpaint.lisp" (paint .9 .6 .3) (spot 1))',
                                           "(intensity 4)", 3).replace("(direction 1 0 0)", "(direction .6 1 -.3)"), backend)
        for backend in backends[1:]:
            error = math.sqrt(sum((a-b)**2 for a, b in zip(images["cpu"], images[backend]))/len(images["cpu"]))
            print(f"{backend} against cpu: RMSE {error:.2f} of 255")
            assert error < 2.5

        # The scene survives a write and a read. Wrong settings are refused.
        text = scene(fog("(density .05)", "(anisotropy .3) (ambient .1 .2 .3) (steps 9) (shadow-steps 2)"))
        first = read_graph(parse(text), folder/"s.alaya")
        write_graph(first, folder/"t.alaya")
        assert read_graph(parse((folder/"t.alaya").read_text()), folder/"t.alaya").volumes == first.volumes
        for bad in ("(anisotropy 1)", "(steps 0)", "(colour 1 1 1)", "(ambient -1 0 0)"):
            try:
                read_graph(parse(scene(fog("", bad))), folder/"s.alaya")
            except ValueError:
                continue
            raise AssertionError("accepted "+bad)
    print("PASS volumes")


if __name__ == "__main__":
    main()
