"""Check Metal's DR shader translation against CPU. Use 'reference' without a GPU."""

import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "examples/lisp"


def read_ppm(path):
    magic, dimensions, maximum, raster = path.read_bytes().split(b"\n", 3)
    if magic != b"P6" or maximum != b"255":
        raise ValueError(f"Unexpected PPM format in {path.name}")
    width, height = map(int, dimensions.split())
    if len(raster) != width * height * 3:
        raise ValueError(f"Truncated PPM in {path.name}")
    return width, height, raster


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else "metal"
    if len(sys.argv) > 2 or mode not in {"metal", "reference"}:
        sys.exit("usage: python3 test_metal_dr.py [metal|reference]")

    source = (DEMO / "Shaders.alaya").read_text()
    source = re.sub(r"\(height \d+\) \(spp \d+\)", "(height 240) (spp 8)", source, count=1)
    with TemporaryDirectory(prefix="metal-dr-") as tmp:
        folder = Path(tmp)
        scene = folder / "Shaders.alaya"
        shutil.copyfile(DEMO / "stripes.lisp", folder / "stripes.lisp")
        scene.write_text(source)

        def render(backend, filename):
            out = folder / filename
            subprocess.run([ROOT / "alaya", scene, out], cwd=ROOT, check=True,
                           env={**os.environ, "BACKEND": backend, "ALAYA_STRICT_GPU": "1"})
            return read_ppm(out)

        width, height, cpu = render("cpu", "cpu.ppm")
        dw, dh, device = render(mode, f"{mode}.ppm")
        assert (width, height) == (dw, dh)
        diffs = [abs(a - b) for a, b in zip(cpu, device)]
        mean = math.fsum(diffs) / len(diffs)
        large = sum(d > 5 for d in diffs) / len(diffs)
        print(f"{mode}: {width}x{height}, mean {mean:.5f}/255, "
              f"max {max(diffs)}/255, {large:.6%} above 5/255")
        assert mean < .20 and large < .005, "Device DR image differs from CPU beyond tolerance"

        scene.write_text(re.sub(r' *(\(shader "[^"]+"(?: \([^()]*\))*\))', "", source))
        _, _, unshaded = render(mode, "unshaded.ppm")
        assert device != unshaded, "DR shaders did not affect the device render"


if __name__ == "__main__":
    main()
