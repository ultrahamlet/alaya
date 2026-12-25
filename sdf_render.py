"""Compile a selected SSQ geometry tree to a CPU distance function."""
import argparse, math, os, sys, subprocess, tempfile
from pathlib import Path
from run import png

from scene_ir import Camera, Render, from_ssq, parse, read_scene, write_scene

def num(x):
    x=float(x)
    if not math.isfinite(x): raise ValueError('nonfinite')
    return repr(x)+'f'

def vec(v):
    x,y,z=v
    return 'F{'+','.join(map(num,(x,y,z)))+'}'

def generate(tree,offset,scale,radius,color):
    lines=[]
    def emit(expr):
        name='v'+str(len(lines))
        lines.append(f'  auto {name} = {expr};')
        return name
    def node(t,p):
        op,*args=t
        def take(key,default=None):
            for i,a in enumerate(args):
                if isinstance(a,list) and a[0]==key: return list(map(float,args.pop(i)[1:]))
            if default is None: raise ValueError('missing '+key)
            return default
        def positive(key):
            x,=take(key)
            if not x>0: raise ValueError(key)
            return num(x)
        if op in ('union','subtract','intersection','smooth-union','smooth-subtract'):
            k=positive('k') if op.startswith('smooth') else None
            a,b=args
            x,y=node(a,p),node(b,p)
            if k:
                return emit(f'sdMin({x},{y},{k})' if op=='smooth-union' else f'-sdMin(-{x},{y},{k})')
            return emit({'union':f'min({x},{y})','intersection':f'max({x},{y})','subtract':f'max({x},-{y})'}[op])
        if op in ('translate','mirror','scale','rotate','rotate-mat'):
            if op=='translate': q=f'{p}-{vec(take("t"))}'
            elif op=='scale':
                s=positive('s')
                q=f'{p}*(1.f/{s})'
            elif op=='mirror':
                n=take('normal')
                if not math.hypot(*n): raise ValueError('zero normal')
                u=emit(f'norm({vec(n)})')
                q=f'{p}-{u}*(2.f*max(0.f,dp({p},{u})))'
            else:
                if op=='rotate-mat':
                    r=list(map(float,args[:9]))
                    del args[:9]
                else:
                    x,y,z=map(math.radians,take('deg'))
                    a,b,c=map(math.cos,(x,y,z))
                    i,j,k=map(math.sin,(x,y,z))
                    r=[c*b,c*j*i-k*a,c*j*a+k*i,k*b,k*j*i+c*a,k*j*a-c*i,-j,b*i,b*a]
                cols=[r[l::3] for l in range(3)]
                for i,u in enumerate(cols):
                    for j,v in enumerate(cols):
                        if abs(sum(a*b for a,b in zip(u,v))-(i==j))>1e-5: raise ValueError('rotation')
                q='F{'+','.join(f'dp({p},{vec(u)})' for u in cols)+'}'
            child,=args
            d=node(child,emit(q))
            return emit(f'{s}*{d}') if op=='scale' else d
        if op=='plane':
            n=take('normal')
            if not math.hypot(*n): raise ValueError('zero plane normal')
            distance,=take('distance')
            expr=f"dp({p},norm({vec(n)}))-({num(distance)})"
        elif op=='capsule':
            a,b=vec(take('a')),vec(take('b'))
            expr=f'sdCapsule({p}-{a},{b}-{a})-'+positive('radius')
        else:
            q=emit(p+'-'+vec(take('center',[0]*3)))
            if op=='ellipsoid':
                r=take('radii')
                if min(r)<=0: raise ValueError('radii')
                expr=f'(length3({q}*{vec([1/x for x in r])})-1.f)*{num(min(r))}'
            elif op=='sphere': expr=f'length3({q})-'+positive('radius')
            elif op=='box':
                b=take('half')
                if min(b)<=0: raise ValueError('half')
                expr=f'sdBox({q},{vec(b)})'
            elif op=='torus': expr=f'sdTorus({q},'+positive('major')+')-'+positive('minor')
            else: raise ValueError('unsupported '+op)
        if args: raise ValueError(args)
        return emit(expr)
    d=node(tree,emit(f'F{{-w.x,w.z,-w.y}}*(1.f/{num(scale)})'))
    return f'''constexpr F fieldCenter={vec(offset)}, fieldColor={vec(color)};
constexpr float fieldRadius={num(radius*scale)};
inline float field(F world){{
  F w=world-fieldCenter;
'''+ '\n'.join(lines)+f'\n  return {d}*{num(scale)};\n}}\n'

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('scene',type=Path)
    ap.add_argument('out',type=Path)
    ap.add_argument('--object',default='frog')
    ap.add_argument('--mesh',default='-')
    ap.add_argument('--offset',type=float,nargs=3,default=[0,0,5.2])
    ap.add_argument('--color',type=float,nargs=3,default=[.10,.42,.22])
    for key,val in dict(scale=1.,radius=9.,target=5.3,span=18.6,yaw=8.,elevation=8.,sun=42.,height=480,spp=4,depth=2).items():
        ap.add_argument('--'+key,type=type(val),default=val)
    a=ap.parse_args()
    if a.scene.suffix=='.alaya':
        if len(sys.argv)!=3:
            ap.error('Edit .alaya settings in the scene. Flags apply only to SSQ imports.')
        scene=read_scene(a.scene)
    else:
        scene=from_ssq(a.scene,a.object,
                       mesh=None if a.mesh=='-' else Path(a.mesh).resolve(),
                       offset=tuple(a.offset),scale=a.scale,radius=a.radius,color=tuple(a.color),
                       camera=Camera(a.yaw,a.elevation,a.target,a.span),sun=a.sun,
                       render=Render(a.height,a.spp,a.depth))
    output(scene,a.out)


def output(scene,out,backend=None,strict=False):
    from accelerator import render
    from graph import Graph, compile_graph
    graph=isinstance(scene,Graph)
    r=scene.render
    if not graph:
        c=scene.camera
        code=generate(scene.shape.expression(),scene.offset,scene.scale,scene.radius,scene.color)
    if out.suffix=='.alaya':
        write_scene(scene,out)
        return
    suffix=out.suffix.lower()
    if suffix not in ('.png','.ppm','.pfm'):
        raise ValueError('expected .png, .ppm, .pfm (linear) or .alaya output')
    if graph:
        # Metal draws every copy out. So does ALAYA_DRAW_OUT=1, for comparisons.
        wanted=backend or os.getenv('BACKEND','cpu')
        metal=wanted=='metal' or wanted=='auto' and sys.platform=='darwin'
        c=Camera()
    elif scene.mesh and not scene.mesh.is_file():
        raise FileNotFoundError(scene.mesh)
    with tempfile.TemporaryDirectory(dir='build') as tmp:
        path=Path(tmp)
        if graph:
            code,paths=compile_graph(scene,generate,vec,num,None if metal or os.getenv('ALAYA_DRAW_OUT')=='1' else path)
        (path/'field.inc').write_text(code)
        ppm=path/'image.ppm'
        grade=scene.grade if graph and suffix!='.pfm' else None
        picture=path/'image.pfm' if grade or suffix=='.pfm' else ppm
        args=["-" if graph else scene.mesh or "-",picture,*map(str,[r.height,r.spp,c.yaw,c.elevation,c.target,c.span,r.depth,0 if graph else scene.sun,1,.85]),*(paths if graph else [])]
        actual=render(scene,path,args,generate,vec,num,backend,strict)
        if grade:
            from grade import develop
            develop(picture,ppm,grade)
        if suffix!='.png':
            out.write_bytes((picture if suffix=='.pfm' else ppm).read_bytes())
        else:
            png(ppm,out)
        return actual

if __name__=='__main__': main()
