"""Check GPU displacement against the CPU. Use 'reference' without a GPU."""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from verify_displacement import ROOT, SOURCE, compare

MODES = ("metal", "cuda", "reference")


def cases():
    blob = re.sub(r"\(height \d+\) \(spp \d+\)", "(height 240) (spp 8)",
                  SOURCE.read_text(), count=1)
    sphere, count = re.subn(r"\(blob \(iso 1\).*?\(weight 2\.5\)\)\)",
                            "(offset 0 0 1.5) (sdf (sphere (radius 1.1)))",
                            blob, count=1, flags=re.S)
    if count != 1:
        raise ValueError("could not replace the metaball with a sphere")
    # The same form placed by the object instead of by its balls.
    placed = blob.replace('(object "metaball-form" (material "bark")',
                          '(object "metaball-form" (material "bark") (offset .6 .3 .5) (rotate 0 25 40) (scale 1.2)')
    if placed == blob:
        raise ValueError("could not place the metaball")
    return {
        "metaball": blob,
        "placed metaball": placed,
        "mirror metaball": blob.replace("(roughness .78) (metallic 0)",
                                        "(roughness .025) (metallic 1)"),
        "sdf sphere": sphere,
    }


def render(source, folder, name, backend):
    scene, image = folder/f"{name}.alaya", folder/f"{name}.ppm"
    scene.write_text(source)
    env = {**os.environ, "BACKEND": backend, "ALAYA_STRICT_GPU": "1"}
    env.pop("ALAYA_DISPLACEMENT_REFERENCE", None)
    proc = subprocess.run([ROOT/"alaya", "sdf", scene, image], cwd=ROOT, env=env,
                          capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(f"{backend} render failed:\n{proc.stderr[-3000:]}")
    seconds = re.search(r"([0-9.e+-]+) seconds shading", proc.stderr)
    return image, float(seconds.group(1)) if seconds else float("nan")


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else "metal"
    if len(sys.argv) > 2 or mode not in MODES:
        sys.exit("usage: python3 test_displacement_gpu.py [metal|cuda|reference]")
    failed = []
    with tempfile.TemporaryDirectory(prefix="alaya-disp-gpu-") as tmp:
        folder = Path(tmp)
        for label, source in cases().items():
            cpu, cpu_s = render(source, folder, "cpu", "cpu")
            device, device_s = render(source, folder, "device", mode)
            mean, maximum, over5 = compare(cpu, device)
            flat = re.sub(r" \(displacement .*\)\)\)$", ")", source, flags=re.M)
            if flat == source:
                raise ValueError("could not remove the displacement")
            plain, _ = render(flat, folder, "plain", mode)
            moved = compare(device, plain)[0]
            ok = mean < .2 and over5 < .5 and moved > 1
            print(f"{'PASS' if ok else 'FAIL'} {label}: {mode} {device_s:.3f}s, CPU {cpu_s:.3f}s; "
                  f"mean {mean:.4f}/255, max {maximum}/255, {over5:.4f}% above 5/255; "
                  f"displacement changes mean by {moved:.2f}/255", flush=True)
            if not ok:
                failed.append(label)
    if failed:
        sys.exit(f"{mode} displacement differs from the CPU: {', '.join(failed)}")


if __name__ == "__main__":
    main()
