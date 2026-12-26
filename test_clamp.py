"""(render (clamp x)): one sample's brightest channel is held at x, the colour is kept, and without it nothing changes.

`python3 test_clamp.py cuda` or `metal` also checks that GPU. No SBCL is needed.
"""
import array
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from graph import read_graph, write_graph
from scene_ir import parse

ROOT = Path(__file__).resolve().parent


def scene(clamp=""):
    """A bright orange ball in front of the camera: with depth 0 every sample on it has the same value."""
    return f"""(scene (version 0.3)
 (camera (from 0 -20 100) (at 0 0 100) (up 0 0 1) (fov 40))
 (render (height 96) (spp 16) (depth 0) (aspect 1){clamp})
 (light "sun" (direction 0 1 0) (color 1 1 1) (intensity 40))
 (material "orange" (color 1 .5 .25) (roughness 1) (metallic 0))
 (object "ball" (material "orange") (offset 0 0 100) (radius 6) (sdf (sphere (radius 5)))))"""


def render(folder, text, backend):
    file, out = folder/"Scene.alaya", folder/"out.pfm"
    file.write_text(text)
    subprocess.run([sys.executable, "sdf_render.py", file, out], cwd=ROOT, check=True, stderr=subprocess.DEVNULL,
                   env={**os.environ, "BACKEND": backend, "ALAYA_STRICT_GPU": "1"})
    raw = out.read_bytes()
    _, size, _, body = raw.split(b"\n", 3)
    w, h = map(int, size.split())
    data = array.array("f", body)
    return raw, [tuple(data[i*3:i*3+3]) for i in range(w*h)]


def refuse(text, word):
    try:
        read_graph(parse(text), ROOT/"x.alaya")
    except ValueError as exc:
        assert word in str(exc), exc
    else:
        raise AssertionError("accepted: "+word)


def main():
    refuse(scene(" (clamp 0)"), "clamp")
    refuse(scene(" (clamp -1)"), "clamp")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        g = read_graph(parse(scene(" (clamp 2.5)")), folder/"a.alaya")
        assert g.clamp == 2.5
        write_graph(g, folder/"b.alaya")
        assert "(clamp 2.5)" in (folder/"b.alaya").read_text()
        assert read_graph(parse(scene()), folder/"a.alaya").clamp is None
        for backend in ["cpu"]+[k for k in sys.argv[1:] if k in ("cuda", "metal")]:
            raw, plain = render(folder, scene(), backend)
            top = max(max(p) for p in plain)
            assert top > 1, ("the test needs a bright ball", top)
            same, _ = render(folder, scene(f" (clamp {top*4})"), backend)
            assert same == raw, "a ceiling above every sample must not change the picture"
            cut = top/3
            _, held = render(folder, scene(f" (clamp {cut})"), backend)
            assert max(max(p) for p in held) <= cut*1.0001, "a sample went over the ceiling"
            changed = 0
            for p, q in zip(plain, held):
                if max(p) <= cut*.999:
                    # Darker pixels may hold a brighter sample at the ball's edge; they can only get darker.
                    assert all(b <= a+1e-5 for a, b in zip(p, q))
                    continue
                changed += 1
                if min(p) > cut:  # every sample was over: the pixel is the ceiling in the same colour
                    k = max(q)/max(p)
                    assert all(abs(b-a*k) <= 2e-3*max(q) for a, b in zip(p, q)), ("colour changed", p, q)
            assert changed > 50, changed
            print(f"{backend}: brightest {top:.3f}, held at {cut:.3f} in {changed} pixels")
    print("PASS clamp")


if __name__ == "__main__":
    main()
