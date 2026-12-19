"""Grade a linear picture with the (grade ...) settings of a scene.

./alaya SCENE.alaya picture.pfm              # render once, keep the linear picture
./alaya grade SCENE.alaya picture.pfm out.png  # grade it as often as needed
"""
from dataclasses import dataclass
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
FIELDS='exposure auto balance bloom vignette saturation fringe grain despeckle'.split()


@dataclass(frozen=True)
class Grade:
    """The defaults change nothing: the picture equals the one without (grade ...)."""
    exposure: float=0.     # stops
    auto: float=0.         # target of the average brightness; 0 = off
    balance: tuple=(1.,1.,1.)
    bloom: float=0.
    vignette: float=0.
    saturation: float=1.
    fringe: float=0.
    grain: float=0.
    despeckle: float=0.

    def __post_init__(self):
        values=[self.exposure,self.auto,*self.balance,self.bloom,self.vignette,self.saturation,
                self.fringe,self.grain,self.despeckle]
        if len(self.balance)!=3 or not all(map(math.isfinite,values)): raise ValueError('grade needs finite numbers')
        for name,low,high in (('exposure',-20,20),('auto',0,4),('bloom',0,1),('vignette',0,10),
                              ('saturation',0,4),('fringe',0,.05),('grain',0,1)):
            if not low<=getattr(self,name)<=high: raise ValueError(f'grade {name} must be in [{low}, {high}]')
        if not all(0<=x<=100 for x in self.balance): raise ValueError('grade balance must be in [0, 100]')
        if self.despeckle and not 1<=self.despeckle<=1000: raise ValueError('grade despeckle must be 0 or in [1, 1000]')

    def text(self):
        v=lambda x:' '.join(map(str,x)) if isinstance(x,tuple) else str(x)
        return '(grade'+''.join(f' ({k} {v(getattr(self,k))})' for k in FIELDS if getattr(self,k)!=getattr(Grade,k))+')'


def develop(pfm,ppm,grade,base=.85,seed=0):
    """base is the exposure that the renderer itself uses."""
    exe,src=ROOT/'build'/'grade',ROOT/'grade.cpp'
    if not exe.exists() or exe.stat().st_mtime<src.stat().st_mtime:
        exe.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=exe.parent) as tmp:
            new=Path(tmp)/'grade'
            subprocess.run([os.getenv('CXX','c++'),'-O3','-std=c++17','-pthread',src,'-o',new],check=True)
            new.replace(exe)
    g=grade
    values=[base,g.exposure,g.auto,*g.balance,g.bloom,g.vignette,g.saturation,g.fringe,g.grain,g.despeckle]
    subprocess.run([exe,pfm,ppm,*(repr(float(x)) for x in values),str(seed)],check=True)


def main():
    from graph import Graph
    from run import png
    from scene_ir import read_scene
    if len(sys.argv)!=4 or Path(sys.argv[3]).suffix.lower() not in ('.png','.ppm'):
        sys.exit('./alaya grade SCENE.alaya IN.pfm OUT.png')
    scene=read_scene(Path(sys.argv[1]))
    if not isinstance(scene,Graph): sys.exit('expected a scene graph (version 0.2 or 0.3)')
    out=Path(sys.argv[3])
    (ROOT/'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/'build') as tmp:
        ppm=Path(tmp)/'image.ppm'
        develop(sys.argv[2],ppm,scene.grade or Grade())
        if out.suffix.lower()=='.ppm': out.write_bytes(ppm.read_bytes())
        else: png(ppm,out)


if __name__=='__main__': main()
