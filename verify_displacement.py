"""Compare adaptive metaball displacement tracing with a uniform scan reference."""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "examples/lisp/DisplacementMetaball.alaya"


def ppm_pixels(path):
    data = path.read_bytes()
    header, pixels = data.split(b"\n255\n", 1)
    magic, dimensions = header.splitlines()[:2]
    width, height = map(int, dimensions.split())
    if magic != b"P6" or len(pixels) != width * height * 3:
        raise ValueError(f"invalid PPM: {path}")
    return width, height, pixels


def compare(a, b):
    wa, ha, pa = ppm_pixels(a)
    wb, hb, pb = ppm_pixels(b)
    if (wa, ha) != (wb, hb):
        raise ValueError("render sizes differ")
    diffs = [abs(x-y) for x, y in zip(pa, pb)]
    return sum(diffs)/len(diffs), max(diffs), 100*sum(d > 5 for d in diffs)/len(diffs)


def render(scene, image, reference):
    env = dict(os.environ, BACKEND="cpu")
    if reference:
        env["ALAYA_DISPLACEMENT_REFERENCE"] = "1"
    else:
        env.pop("ALAYA_DISPLACEMENT_REFERENCE", None)
    start = time.perf_counter()
    proc = subprocess.run([str(ROOT/"alaya"), "sdf", str(scene), str(image)],
                          cwd=ROOT, env=env, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-3000:] or proc.stdout[-3000:])
    elapsed = time.perf_counter()-start
    match = re.search(r"([0-9.]+) seconds shading", proc.stderr)
    return float(match.group(1)) if match else elapsed


def main():
    template = SOURCE.read_text()
    cases = {
        "standard": template,
        "high_frequency": template.replace("(amplitude .3) (lipschitz 6.2)",
                                            "(amplitude .08) (lipschitz 27.6)")
                                   .replace("(param freq .9)", "(param freq 4.0)"),
        "grazing": template.replace("(from 4 -8 3.5)", "(from 5 -8 1.8)")
                            .replace("(amplitude .3) (lipschitz 6.2)",
                                     "(amplitude .1) (lipschitz 9.7)")
                            .replace("(param freq .9)", "(param freq 1.4)"),
    }
    with tempfile.TemporaryDirectory(prefix="alaya-disp-", dir=ROOT/"build") as tmp:
        folder = Path(tmp)
        for label, source in cases.items():
            scene = folder/f"{label}.alaya"
            scene.write_text(source)
            fast, ref = folder/f"{label}-fast.ppm", folder/f"{label}-reference.ppm"
            fast_s = render(scene, fast, False)
            ref_s = render(scene, ref, True)
            mean, maximum, over5 = compare(fast, ref)
            print(f"{label}: fast {fast_s:.3f}s, reference {ref_s:.3f}s, "
                  f"speedup {ref_s/fast_s:.2f}x; RGB MAE {mean:.3f}/255, "
                  f"max {maximum}/255, channels >5/255 {over5:.4f}%")
            if mean > .1 or over5 > .1:
                raise AssertionError(f"{label}: adaptive render diverges from uniform reference")


if __name__ == "__main__":
    main()
