"""Repeat Phase 7B CPU shading measurements, excluding compilation and PNG encoding."""
import hashlib
from pathlib import Path
import re
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from graph import compile_graph
from scene_ir import read_scene
from sdf_render import generate, vec, num
from run import png

def main():
    scene=read_scene(Path('examples/Bulk50k.alaya'))
    code,files=compile_graph(scene,generate,vec,num)
    assert [f.stat().st_size for f in files]==[400000,400000]
    r=scene.render
    times=[]
    hashes=set()
    with TemporaryDirectory(dir='build') as tmp:
        folder=Path(tmp)
        (folder/'field.inc').write_text(code)
        exe=folder/'render'
        frame=folder/'frame.ppm'
        subprocess.run(['c++','-std=c++17','-O3','-pthread','-I'+tmp,'-DALAYA_SDF',
                        'render.cpp','-o',exe],check=True)
        args=[exe,'-',frame,str(r.height),str(r.spp),'0','0','0','1',str(r.depth),
              '0','1','.85',*files]
        for _ in range(3):
            res=subprocess.run(args,text=True,stderr=subprocess.PIPE,check=True)
            seconds=float(re.search(r'([0-9.e+-]+) seconds shading',res.stderr).group(1))
            times.append(seconds)
            hashes.add(hashlib.sha256(frame.read_bytes()).hexdigest())
            print(seconds,'seconds shading',flush=True)
        if len(hashes)!=1:raise RuntimeError('non-repeatable PPM')
        print('median',median(times),'PPM SHA-256',hashes.pop())
        png(frame,Path('build/Bulk50k-7B.png'))

if __name__=='__main__':main()
