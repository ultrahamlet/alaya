#!/usr/bin/env python3
"""Rotate an 8-bit RGB PNG written by Alaya 90 degrees clockwise: rotate.py in.png out.png"""
import struct
import sys
import zlib

data = open(sys.argv[1], 'rb').read()
pos, idat = 8, b''
while pos < len(data):
    size = struct.unpack('>I', data[pos:pos+4])[0]
    tag, body = data[pos+4:pos+8], data[pos+8:pos+8+size]
    pos += 12+size
    if tag == b'IHDR':
        w, h = struct.unpack('>II', body[:8])
    if tag == b'IDAT':
        idat += body
raw = zlib.decompress(idat)
rows = [raw[y*(3*w+1)+1:(y+1)*(3*w+1)] for y in range(h)]
assert all(raw[y*(3*w+1)] == 0 for y in range(h)), 'unfiltered PNG expected'
out = b''.join(b'\0'+b''.join(rows[h-1-x][3*y:3*y+3] for x in range(h)) for y in range(w))


def chunk(tag, body):
    return struct.pack('>I', len(body))+tag+body+struct.pack('>I', zlib.crc32(tag+body))


open(sys.argv[2], 'wb').write(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR', struct.pack('>IIBBBBB', h, w, 8, 2, 0, 0, 0))
                              + chunk(b'IDAT', zlib.compress(out))+chunk(b'IEND', b''))
