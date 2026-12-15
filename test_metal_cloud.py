"""Compare a DR cloud rendered by Metal to the same frame rendered on the CPU."""

import argparse
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import zlib

ROOT = Path(__file__).resolve().parent


def read_alaya_png(path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Invalid PNG in {path}")
    offset, compressed = 8, []
    while offset < len(data):
        size, tag = struct.unpack_from(">I4s", data, offset)
        chunk = data[offset+8:offset+8+size]
        if tag == b"IHDR":
            width, height, depth, color, _, _, interlace = struct.unpack(">IIBBBBB", chunk)
            if (depth, color, interlace) != (8, 2, 0):
                raise ValueError(f"Unexpected PNG format in {path}")
        elif tag == b"IDAT":
            compressed.append(chunk)
        offset += size+12
    rows = zlib.decompress(b"".join(compressed))
    stride = 3*width+1
    if len(rows) != stride*height or any(rows[::stride]):
        raise ValueError(f"Expected unfiltered RGB rows in {path}")
    return width, height, b"".join(rows[i+1:i+stride] for i in range(0,len(rows),stride))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", nargs="?", default="metal", choices=("metal", "reference"))
    args = parser.parse_args()

    def render(backend, folder):
        path = Path(folder)/f"{backend}.png"
        command = [
            ROOT/"alaya", "clouds", "examples/clouds/EveningRidges.alaya",
            "examples/clouds/EveningRidges.json", path, "--dr-volume",
            "--backend", backend, "--height", "360", "--spp", "4",
        ]
        run = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
        if run.returncode:
            raise SystemExit(run.stderr or run.stdout)
        print(run.stderr, end="")
        if f"Alaya cloud backend={backend}" not in run.stderr:
            raise RuntimeError(f"Unexpected render backend, expected {backend}")
        return read_alaya_png(path)

    with TemporaryDirectory(prefix="metal-cloud-") as folder:
        w, h, cpu = render("cpu", folder)
        dw, dh, other = render(args.backend, folder)
    assert (w, h) == (dw, dh)
    delta = [abs(a-b) for a,b in zip(cpu,other)]
    mean = sum(delta)/len(delta)
    large = sum(d>5 for d in delta)/len(delta)
    print(f"{args.backend}: {w}x{h}, mean {mean:.5f}/255, max {max(delta)}/255, "
          f"{large:.6%} above 5/255")
    assert mean < .5 and large < .005, "Volume rendering differs beyond tolerance"


if __name__ == "__main__":
    main()
