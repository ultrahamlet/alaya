"""Minimal PPM(P6) -> PNG converter for verification renders."""
import struct
import sys
import zlib
from pathlib import Path


def chunk(tag, data):
    return (struct.pack('>I', len(data)) + tag + data
            + struct.pack('>I', zlib.crc32(tag + data)))


src, dst = sys.argv[1], sys.argv[2]
with open(src, 'rb') as f:
    assert f.readline() == b'P6\n'
    w, h = map(int, f.readline().split())
    assert f.readline() == b'255\n'
    pixels = f.read()
assert len(pixels) == 3 * w * h
rows = b''.join(b'\0' + pixels[i:i + w * 3] for i in range(0, w * h * 3, w * 3))
Path(dst).write_bytes(b'\x89PNG\r\n\x1a\n'
                      + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
                      + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
print(dst)
