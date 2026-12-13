"""Generate the two SQM xyzs streams for the Phase 7D benchmark."""
from math import pi,sin,cos,sqrt
from pathlib import Path
from struct import Struct
import sys

def generate(n):
    rows,cols={50000:(250,100),1000000:(1250,400),10000000:(4000,1250)}[n]
    root=Path('build/7d')/str(n)
    root.mkdir(parents=True,exist_ok=True)
    template=Path('examples/Bulk50k.alaya').read_text()
    (root/'scene.alaya').write_text(template)
    ring=[(cos(b),sin(b),sin(7*b),cos(7*b)) for b in (2*pi*j/cols for j in range(cols))]
    pack=Struct('<4f').pack
    scale=sqrt(50000/n)
    for k in range(2):
        path=root/f'spiral{k}.f32'
        with path.with_suffix('.tmp').open('wb') as f:
            for i in range(rows):
                t=i/(rows-1)
                a=t*2*pi*1.45+k*pi
                radius=1.32+.28*cos(t*4*pi)
                r=.35+.16*sin(t*6*pi)**2
                ca,sa,c,s=cos(a),sin(a),cos(12*a),sin(12*a)
                z=.7+t*4.6
                f.write(b''.join(pack((radius+r*x)*ca,(radius+r*x)*sa,z+r*y,
                    scale*(.051+.009*(u*c+v*s))) for x,y,u,v in ring))
        path.with_suffix('.tmp').replace(path)
        assert path.stat().st_size==8*n
    return root

if __name__=='__main__':
    print(generate(int(sys.argv[1])))
