"""Generate a pair of interleaved spiral surfaces in SQM xyzs format."""
from math import sin, cos, tau, sqrt
from pathlib import Path
import struct
root=Path(__file__).resolve().parent
for k in range(2):
    with (root/f'spiral{k}.f32').open('wb') as out:
        for i in range(250):
            t=i/249
            a=t*tau*1.45+k*tau/2
            radius=1.32+.28*cos(t*tau*2)
            for j in range(100):
                b=j*tau/100
                r=.35+.16*sin(t*tau*3)**2
                x=(radius+r*cos(b))*cos(a)
                y=(radius+r*cos(b))*sin(a)
                z=.7+t*4.6+r*sin(b)
                out.write(struct.pack('<4f',x,y,z,.051+.009*sin(7*b+12*a)))
