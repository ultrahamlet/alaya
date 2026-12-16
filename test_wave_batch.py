"""Check batch frames against single renders. Use 'reference' without a GPU."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from verify_displacement import ROOT, compare

sys.path.insert(0, str(ROOT/"examples/lisp"))
import render_displacement_wiggle as wiggle
from wave_batch import render_loop

PICK = (0, 20, 41)


def frames():
    source = list(wiggle.frames())
    for i, k in enumerate((*PICK, PICK[0])):
        yield i, *source[k][1:]


def main():
    backend = sys.argv[1] if len(sys.argv) == 2 else "metal"
    if len(sys.argv) > 2 or backend not in ("metal", "cuda", "reference"):
        sys.exit("usage: python3 test_wave_batch.py [metal|cuda|reference]")
    wiggle.HEIGHT, wiggle.SPP = 120, 8
    failed = []
    with tempfile.TemporaryDirectory(prefix="wave-batch-") as tmp:
        folder = Path(tmp)

        def collect(out, _):
            for i in range(len(PICK)):
                shutil.copyfile(out/f"frame-{i:04d}.ppm", folder/f"batch{i}.ppm")
            shutil.rmtree(out)   # never reuse frames from an earlier test

        render_loop(ROOT, len(PICK)+1, frames, collect, backend)
        single = []
        for i, text, *_ in list(frames())[:-1]:
            scene, image = folder/f"{i}.alaya", folder/f"single{i}.ppm"
            scene.write_text(text)
            subprocess.run([ROOT/"alaya", "sdf", scene, image], cwd=ROOT, check=True,
                           env={**os.environ, "BACKEND": backend, "ALAYA_STRICT_GPU": "1"},
                           capture_output=True)
            single.append(image)
            mean, maximum, over5 = compare(folder/f"batch{i}.ppm", image)
            ok = mean < .1 and over5 < .2
            print(f"{'PASS' if ok else 'FAIL'} frame {PICK[i]}: {backend} batch vs single mean "
                  f"{mean:.4f}/255, max {maximum}/255, {over5:.4f}% above 5/255", flush=True)
            if not ok:
                failed.append(PICK[i])
        if compare(single[0], single[1])[0] < 1:
            raise AssertionError("test frames are too similar to detect a stale wave")
    if failed:
        sys.exit(f"batch frames differ: {failed}")


if __name__ == "__main__":
    main()
