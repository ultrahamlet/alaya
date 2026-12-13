"""Convert renderer P6 PPM -> PNG (no external deps)."""
import struct, zlib, sys


def ppm_to_png(src, target):
    with open(src, "rb") as f:
        assert f.readline() == b"P6\n"
        w, h = map(int, f.readline().split())
        assert f.readline() == b"255\n"
        px = f.read()
    assert len(px) == 3 * w * h, "bad pixel count %d" % len(px)
    rows = b"".join(b"\0" + px[i:i + w * 3] for i in range(0, len(px), w * 3))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + \
            struct.pack(">I", zlib.crc32(tag + data))

    with open(target, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n"
                + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows))
                + chunk(b"IEND", b""))


if __name__ == "__main__":
    ppm_to_png(sys.argv[1], sys.argv[2])