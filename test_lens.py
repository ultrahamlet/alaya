"""Lens (aperture, focus, distortion) and grading: compare with the expected optics and with the plain picture.

`python3 test_lens.py cuda` also compares CUDA with the CPU. No SBCL is needed.
"""
import array
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from grade import Grade, develop
from graph import read_graph, write_graph
from scene_ir import parse

ROOT = Path(__file__).resolve().parent
TAN = math.tan(math.radians(20))


def scene(camera="", ball="4 0 100", extra="", spp=1024):
    """Look along +y from (0,-20,100), far above the ground, at the dark outline of a small ball."""
    return f"""(scene (version 0.3)
 (camera (from 0 -20 100) (at 0 0 100) (up 0 0 1) (fov 40) {camera})
 (render (height 200) (spp {spp}) (depth 0) (aspect 1))
 (light "sun" (direction 0 1 0) (color 1 1 1) (intensity 0)){extra}
 (material "black" (color 0 0 0) (roughness 1) (metallic 0))
 (object "ball" (material "black") (offset {ball}) (radius .2) (sdf (sphere (radius .1)))))"""


def render(folder, text, suffix, backend="cpu"):
    file, out = folder/"Scene.alaya", folder/("out"+suffix)
    file.write_text(text)
    subprocess.run([sys.executable, "sdf_render.py", file, out], cwd=ROOT, check=True, stderr=subprocess.DEVNULL,
                   env={**os.environ, "BACKEND": backend, "ALAYA_STRICT_GPU": "1"})
    return out.read_bytes()


def linear(raw):
    _, size, _, body = raw.split(b"\n", 3)
    w, h = map(int, size.split())
    data = array.array("f", body)
    return w, h, [[sum(data[((h-1-y)*w+x)*3:((h-1-y)*w+x)*3+3]) for x in range(w)] for y in range(h)]


def spot(folder, camera, ball, backend="cpu"):
    """Middle and variance of the ball in picture heights, from the difference to the empty scene."""
    w, h, a = linear(render(folder, scene(camera, ball), ".pfm", backend))
    _, _, b = linear(render(folder, scene(camera, "0 -300 100"), ".pfm", backend))
    d = [[abs(p-q) for p, q in zip(r, s)] for r, s in zip(a, b)]
    total = sum(map(sum, d))
    x = sum(v*(i+.5) for r in d for i, v in enumerate(r))/total
    y = sum(v*(j+.5) for j, r in enumerate(d) for v in r)/total
    var = sum(v*(i+.5-x)**2 for r in d for i, v in enumerate(r))/total
    return x/h-.5, .5-y/h, var/h/h


def close(what, got, want, slack):
    print(f"{what}: {got:.5f}, expected {want:.5f}")
    assert abs(got-want) <= slack, what


def refuse(text, word):
    try:
        read_graph(parse(text), ROOT/"x.alaya")
    except ValueError as exc:
        assert word in str(exc), exc
    else:
        raise AssertionError("accepted: "+word)


def main():
    (ROOT/"build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
        folder = Path(tmp)
        full = scene("(aperture .25) (focus 18) (distortion .4 .1)",
                     extra="\n (grade (exposure .5) (balance .9 1 1.1) (bloom .07) (vignette .2) (grain .01))")
        file = folder/"Full.alaya"
        g = read_graph(parse(full), file)
        write_graph(g, file)
        again = read_graph(parse(file.read_text()), file)
        assert (again.lens, again.grade) == (g.lens, g.grade) and g.lens.focus == 18 and g.grade.bloom == .07
        refuse(scene("(aperture -1)"), "aperture")
        refuse(scene("(focus 3)"), "aperture")
        refuse(scene("(distortion -1.5)"), "distortion")
        refuse(scene(extra="(grade (bloom 2))"), "bloom")
        refuse(scene(extra="(grade (blur 2))"), "blur")

        # Without distortion the ball is at x/z/(2 tan(fov/2)); distortion solves r(1+a r^2+b r^4) = that.
        flat = 4/20/(2*TAN)
        x, y, _ = spot(folder, "", "4 0 100")
        close("straight lens", x, flat, .0015)
        r = flat
        for _ in range(60): r = flat/(1+.4*r*r+.1*r**4)
        x, y, _ = spot(folder, "(distortion .4 .1)", "4 0 100")
        close("distortion", x, r, .0015)
        assert abs(y) < .0015 and flat-r > .005

        # A point at distance z is spread over a disk of radius R |z-f| / f at that distance; its variance is r^2/4.
        _, _, own = spot(folder, "", "0 10 100")
        _, _, wide = spot(folder, "(aperture 1) (focus 15)", "0 10 100")
        disk = 1*(30-15)/15/30/(2*TAN)
        close("blur disk", 2*math.sqrt(wide-own), disk, .03*disk)
        _, _, same = spot(folder, "(aperture 1) (focus 30)", "0 10 100")
        close("in focus", math.sqrt(same), math.sqrt(own), .0006)
        # The default focus is the point looked at, and the plane in focus is flat.
        _, _, own = spot(folder, "", "5 0 100")
        _, _, same = spot(folder, "(aperture 1)", "5 0 100")
        close("focus at the target, off axis", math.sqrt(same), math.sqrt(own), .0006)

        plain = render(folder, scene(spp=4), ".ppm")
        assert render(folder, scene(spp=4, extra="(grade)"), ".ppm") == plain, "an empty grade changed the picture"
        pfm = folder/"keep.pfm"
        pfm.write_bytes(render(folder, scene(spp=4), ".pfm"))
        graded = render(folder, scene(spp=4, extra="(grade (exposure .5) (bloom .1) (fringe .002) (grain .02))"), ".ppm")
        develop(pfm, folder/"later.ppm", Grade(exposure=.5, bloom=.1, fringe=.002, grain=.02))
        assert (folder/"later.ppm").read_bytes() == graded != plain, "grading later differs"
        # Automatic exposure cancels the brightness of the scene.
        w, h, _ = linear(pfm.read_bytes())
        head, body = pfm.read_bytes()[:-w*h*12], array.array("f", pfm.read_bytes()[-w*h*12:])
        body = array.array("f", (min(max(v, .02), 1.) for v in body))
        shots = []
        for k in (1, 2):
            pfm.write_bytes(head+array.array("f", (v*k for v in body)).tobytes())
            develop(pfm, folder/"auto.ppm", Grade(auto=.2))
            shots.append((folder/"auto.ppm").read_bytes())
        assert max(abs(p-q) for p, q in zip(*shots)) <= 1, "automatic exposure"
        # Grain must not line up between rows: that shows as streaks.
        w, h = 64, 400
        pfm.write_bytes(f"PF\n{w} {h}\n-1.0\n".encode()+(array.array("f", [.3])*(w*h*3)).tobytes())
        develop(pfm, folder/"grain.ppm", Grade(grain=.1))
        body = (folder/"grain.ppm").read_bytes()[-w*h*3:]
        mean = sum(body)/len(body)
        rows = [[sum(body[(y*w+x)*3:(y*w+x)*3+3])/3-mean for x in range(w)] for y in range(h)]
        var = sum(v*v for r in rows for v in r)/w/h
        for shift in (4, 6, 10):
            for dx in range(-10, 11):
                got = [rows[y][x]*rows[y+shift][x+dx] for y in range(h-shift) for x in range(10, w-10)]
                assert abs(sum(got)/len(got)/var) < .06, ("streaks in the grain", shift, dx)
        print("grading: PASS")

        if "cuda" in sys.argv[1:]:
            a, b = (linear(render(folder, scene("(aperture .5) (focus 15) (distortion .4 .1)", "3 10 102", spp=64), ".pfm", k))[2]
                    for k in ("cpu", "cuda"))
            rmse = math.sqrt(sum((p-q)**2 for r, s in zip(a, b) for p, q in zip(r, s))/len(a)/len(a[0]))/3
            close("CPU and CUDA", rmse, 0, .002)
    print("PASS lens and grading")


if __name__ == "__main__":
    main()
