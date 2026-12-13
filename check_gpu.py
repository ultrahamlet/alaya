"""Compare a small GPU frame with a fresh CPU reference, without fallback."""
import sys, subprocess, time
from run import renderer, build, png
backend=sys.argv[1] if len(sys.argv)>1 else 'metal'
assert backend in ('cuda','metal')
def frame(name):
    out=build/(name+'.ppm')
    exe=renderer(name)
    t=time.perf_counter()
    subprocess.run([exe,'build/tower.obj',str(out),'320','16','24','10','15.7','39','2'],check=True)
    print(name,'wall time',time.perf_counter()-t)
    png(out,out.with_suffix('.png'))
    return out.read_bytes().split(b'\n',3)[-1]
a,b=frame('cpu'),frame(backend)
assert len(a)==len(b)==320*240*3
err=sum(abs(x-y) for x,y in zip(a,b))/len(a)
print('Mean absolute error on 0-255 values:',err)
if err>6:sys.exit('GPU output differs substantially from reference')
