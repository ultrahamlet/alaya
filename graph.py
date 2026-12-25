import re
"""Alaya v0.2 scene graph, with local XYZ rotations and uniform scales."""
from dataclasses import dataclass, field
from pathlib import Path
import json, math, os, struct
from grade import FIELDS as GRADE_FIELDS, Grade
from scene_ir import shape, Shape, Render

def xyz(v):
    x,y,z=map(float,v)
    if not all(map(math.isfinite,(x,y,z))):
        raise ValueError('nonfinite vector')
    return x,y,z

def scalar(v):
    x,=v
    x=float(x)
    if not math.isfinite(x):
        raise ValueError('nonfinite number')
    return x

def prop(items, mandatory, optional=''):
    d={}
    for k,*v in items:
        if k in d or k not in (mandatory+' '+optional).split():
            raise ValueError('unknown or duplicate '+k)
        d[k]=v
    if set(mandatory.split())-d.keys():
        raise ValueError('missing field in '+mandatory)
    return d

def one(v):
    x,=v
    return x

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def mul(m,v):
    return tuple(dot(row,v) for row in m)

def rotation(deg):
    x,y,z=map(math.radians,deg)
    a,b,c=map(math.cos,(x,y,z))
    i,j,k=map(math.sin,(x,y,z))
    return ((c*b,c*j*i-k*a,c*j*a+k*i),(k*b,k*j*i+c*a,k*j*a-c*i),(-j,b*i,b*a))

ZERO=(0,0,0)

@dataclass(frozen=True)
class Transform:
    offset: tuple=ZERO
    rot: tuple=rotation(ZERO)
    scale: float=1

    def compose(self,local):
        t=tuple(x+self.scale*y for x,y in zip(self.offset,mul(self.rot,local.offset)))
        m=tuple(tuple(dot(row,col) for col in zip(*local.rot)) for row in self.rot)
        return Transform(t,m,self.scale*local.scale)

@dataclass(frozen=True)
class Bulk:
    file: Path
    fmt: str
    weight: float
    threshold: float
    group: int

    @classmethod
    def parse(cls,items,folder):
        p=prop(items,'file','format weight threshold group')
        fmt=one(p.get('format',['xyzs']))
        name=one(p['file'])
        if fmt not in ('xyzs','xyzsw','xyzs3r3') or not isinstance(name,str) or not name:
            raise ValueError('invalid blob-bulk format or filename')
        weight=scalar(p.get('weight',[2]))
        ratio=scalar(p.get('threshold',[0]))
        group=int(one(p.get('group',[-1])))
        if ratio<0 or abs(weight)>3.4e38:raise ValueError('invalid blob-bulk parameters')
        return cls((folder/name).resolve(),fmt,weight,ratio,group)


@dataclass(frozen=True)
class Curves:
    """Hair or fur: strands with a radius from a .hair file, drawn without polygons."""
    file: Path
    width: float=1.       # multiplies the thickness in the file
    variation: float=0.   # random difference in absorption between strands

    @classmethod
    def parse(cls,items,folder):
        p=prop(items,'file','width variation')
        name=one(p['file'])
        if not isinstance(name,str) or not name: raise ValueError('invalid curves filename')
        c=cls((folder/name).resolve(),scalar(p.get('width',[1])),scalar(p.get('variation',[0])))
        if not 0<c.width<=1000 or not 0<=c.variation<=1:
            raise ValueError('curves width must be in (0, 1000] and variation in [0, 1]')
        return c


@dataclass(frozen=True)
class Spheres:
    """Many spheres from a file of float32 records: snow, spray, dew, beads."""
    file: Path
    fmt: str='xyzr'
    radius: float=1.   # multiplies the radii of the file; with xyz it is the radius

    @classmethod
    def parse(cls,items,folder):
        p=prop(items,'file','format radius')
        name,fmt=one(p['file']),one(p.get('format',['xyzr']))
        if not isinstance(name,str) or not name or fmt not in ('xyzr','xyz'): raise ValueError('invalid spheres file or format')
        if fmt=='xyz' and 'radius' not in p: raise ValueError('spheres of the format xyz need a radius')
        s=cls((folder/name).resolve(),fmt,scalar(p.get('radius',[1])))
        if not 0<s.radius<=1e6: raise ValueError('spheres radius must be in (0, 1e6]')
        return s


def has(scene,kind):
    return isinstance(scene,Graph) and any(k=='object' and isinstance(p[4],kind) for k,p in scene.nodes.values())
def has_curves(scene): return has(scene,Curves)


@dataclass(frozen=True)
class Area:
    """Size of a light: rect (width, height), disk (radius) or sphere (radius)."""
    shape: str
    size: tuple
    at: tuple=None      # point that a rect or disk faces
    up: tuple=None
    visible: bool=True  # to the camera; reflections always show it

    @classmethod
    def parse(cls,p,position):
        shape,=set(p)&{'rect','disk','sphere'}
        size=tuple(map(float,p[shape]))
        if len(size)!=(2 if shape=='rect' else 1) or not all(1e-6<=x<=1e6 for x in size): raise ValueError('invalid light size')
        seen=scalar(p.get('visible',[1]))
        if seen not in (0,1): raise ValueError('visible is 0 or 1')
        if shape=='sphere':
            if 'at' in p or 'up' in p: raise ValueError('a sphere light takes no at or up')
            return cls(shape,size,visible=bool(seen))
        if 'at' not in p: raise ValueError('a rect or disk light needs (at x y z), the point it faces')
        a=cls(shape,size,xyz(p['at']),xyz(p['up']) if 'up' in p else None,bool(seen))
        a.axes(position)
        return a

    def axes(self,position):
        """Unit vectors: the side that shines, right and up."""
        n=tuple(b-a for a,b in zip(position,self.at))
        d=math.sqrt(dot(n,n))
        if d<1e-9: raise ValueError('the light is at the point it faces')
        n=tuple(x/d for x in n)
        up=self.up or ((0.,1.,0.) if abs(n[2])>.999 else (0.,0.,1.))
        u=(n[1]*up[2]-n[2]*up[1],n[2]*up[0]-n[0]*up[2],n[0]*up[1]-n[1]*up[0])
        d=math.sqrt(dot(u,u))
        if d<1e-9: raise ValueError('up of the light is parallel to its direction')
        u=tuple(x/d for x in u)
        return n,u,(u[1]*n[2]-u[2]*n[1],u[2]*n[0]-u[0]*n[2],u[0]*n[1]-u[1]*n[0])

    def text(self):
        v=lambda t:' '.join(map(str,t))
        return (f' ({self.shape} {v(self.size)})'+(f' (at {v(self.at)})' if self.at else '')+(f' (up {v(self.up)})' if self.up else '')
                +('' if self.visible else ' (visible 0)'))


@dataclass(frozen=True)
class Blob:
    iso: float
    balls: tuple

    @classmethod
    def parse(cls,items):
        iso=None
        balls=[]
        for key,*args in items:
            if key=='iso' and iso is None:
                iso=scalar(args)
            elif key=='ball':
                a=prop(args,'pos scale weight','super')
                axes=xyz(a['scale'])
                power=xyz(a.get('super',(2,2,2)))
                if min(axes)<=0 or min(power)<2 or max(power)>16:
                    raise ValueError('invalid ball axes or powers')
                balls.append((xyz(a['pos']),axes,power,scalar(a['weight'])))
            else:
                raise ValueError('unknown or duplicate blob parameter')
        if not balls or iso is None or iso<=0:
            raise ValueError('blob needs balls and positive iso')
        return cls(iso,tuple(balls))


@dataclass
class Volume:
    """A box of fog, smoke or haze. A DR :volume shader gives its density and colour."""
    source: object      # .lisp path or a name in the shader core
    params: list
    lower: tuple
    upper: tuple
    anisotropy: float=.6
    ambient: tuple=(.04,.06,.11)
    steps: int=16
    shadow_steps: int=4

    @classmethod
    def parse(cls,items,folder):
        p=prop(items,'shader min max','anisotropy ambient steps shadow-steps')
        source,*params=p['shader']
        if not isinstance(source,str) or not re.fullmatch(r'[A-Za-z0-9_./-]+',source):
            raise ValueError('invalid volume shader name')
        if source.endswith('.lisp'): source=(folder/source).resolve()
        params=[(k,[float(x) for x in v]) for k,*v in params]
        if len({k.lower() for k,_ in params})!=len(params) or any(
                len(v) not in (1,3) or not all(map(math.isfinite,v)) for _,v in params):
            raise ValueError('volume shader parameters take one or three finite numbers, once each')
        v=cls(source,params,xyz(p['min']),xyz(p['max']))
        if any(a>=b for a,b in zip(v.lower,v.upper)): raise ValueError('volume min must be below max')
        if 'anisotropy' in p: v.anisotropy=scalar(p['anisotropy'])
        if 'ambient' in p: v.ambient=xyz(p['ambient'])
        if 'steps' in p: v.steps=int(one(p['steps']))
        if 'shadow-steps' in p: v.shadow_steps=int(one(p['shadow-steps']))
        if not -.95<=v.anisotropy<=.95 or min(v.ambient)<0:
            raise ValueError('volume anisotropy must be in [-0.95, 0.95] and ambient not negative')
        if not 1<=v.steps<=256 or not 0<=v.shadow_steps<=64:
            raise ValueError('volume steps must be in [1, 256] and shadow-steps in [0, 64]')
        return v


@dataclass(frozen=True)
class Lens:
    aperture: float=0.          # lens radius in scene units; 0 keeps everything sharp
    focus: float=None           # distance along the view axis; None = the point looked at
    distortion: tuple=(0.,0.)   # positive = barrel

    def __post_init__(self):
        a,b=self.distortion
        if not 0<=self.aperture<=1000: raise ValueError('aperture must be in [0, 1000]')
        if self.focus is not None and not 0<self.focus<=1e8: raise ValueError('focus must be in (0, 1e8]')
        # The picture must not fold over: r(1+a r^2+b r^4) grows up to the corner at aspect 4.
        if not (-2<=a<=2 and -2<=b<=2) or any(1+3*a*r+5*b*r*r<=0 for r in (i*4.25/64 for i in range(65))):
            raise ValueError('distortion is too strong')

    def text(self):
        out=f' (aperture {self.aperture})' if self.aperture else ''
        if self.focus is not None: out+=f' (focus {self.focus})'
        if any(self.distortion): out+=' (distortion {} {})'.format(*self.distortion)
        return out


SHARED=(Path,Curves,Spheres)   # what copies share


@dataclass
class Graph:
    camera: tuple
    render: Render
    materials: dict
    lights: dict
    nodes: dict
    version: str="0.2"
    ior: dict=field(default_factory=dict)  # glass materials only
    shaders: dict=field(default_factory=dict)  # material -> (.lisp path, [(param, values)])
    aspect: float=None  # width / height; None keeps the renderer's 3:4
    bumps: dict=field(default_factory=dict)  # material -> (.lisp path, [(param, values)])
    displacements: dict=field(default_factory=dict)  # material -> (.lisp path, [(param, values)])
    volumes: dict=field(default_factory=dict)  # name -> Volume
    lens: Lens=Lens()
    grade: Grade=None  # None: no (grade ...) entry
    clamp: float=None  # ceiling on one sample's brightest channel; None = no ceiling
    areas: dict=field(default_factory=dict)  # light -> Area; the others are points or directions

    def _target(self,name,active):
        """Object or group that a node draws, its placement and an explicit material."""
        if name in active or name not in self.nodes:
            raise ValueError('cyclic or missing node '+name)
        kind,(pos,deg,s,material,data)=self.nodes[name]
        place=Transform(pos,rotation(deg),s)
        if kind!='instance': return name,place,None
        if data not in self.nodes or self.nodes[data][0]=='instance':
            raise ValueError('instance needs object or group '+data)
        if self.nodes[data][0]=='group' and material:
            raise ValueError('an instance of a group has no material')
        return data,place,material

    def _draw(self,target,world,material,active):
        """Every shape below an object or group placed at world."""
        if target in active: raise ValueError('cyclic or missing node '+target)
        kind,(_,_,_,own,data)=self.nodes[target]
        if kind=='group':
            for child in data:
                t,place,m=self._target(child,active|{target})
                yield from self._draw(t,world.compose(place),m,active|{target,child}-{t})
        else:
            material=material or own
            if material not in self.materials and not (material is None and isinstance(data,Path)):
                raise ValueError('missing material for '+target)
            yield world,material,data

    def flatten(self):
        """All shapes in world space, copies included."""
        for n in self._roots():
            t,place,m=self._target(n,set())
            yield from self._draw(t,place,m,{n}-{t})

    def split(self):
        """The same without copying meshes and curves: (shapes in world space, parts, copies).

        What an instance names becomes a part, a list of shapes in its own space. A copy is
        (placement, material or None, part). Inside a part, instances are drawn out."""
        sources={p[4] for k,p in self.nodes.values() if k=='instance'}
        shapes,parts,copies,known,sizes=[],[],[],{},{}
        def size(t,active):   # groups of instances of groups grow exponentially, so count before drawing
            if t in active: raise ValueError('cyclic or missing node '+t)
            if t not in sizes:
                kind,p=self.nodes[t]
                sizes[t]=1 if kind=='object' else sum(size(self._target(c,active|{t})[0],active|{t}) for c in p[4])
            return sizes[t]
        def visit(n,parent,active):
            t,place,m=self._target(n,active)
            world=parent.compose(place)
            if t in sources:
                if t not in known:
                    if size(t,set())>1000000: raise ValueError('too many shapes in '+t)
                    inner=list(self._draw(t,Transform(),None,set()))
                    solid=[x for x in inner if isinstance(x[2],SHARED)]
                    known[t]=(len(parts) if solid else -1),[x for x in inner if not isinstance(x[2],SHARED)]
                    if solid: parts.append(solid)
                part,rest=known[t]
                if len(shapes)+len(rest)>1000000: raise ValueError('too many shapes')
                if part>=0: copies.append((world,m,part))
                shapes.extend((world.compose(w),m or mat,data) for w,mat,data in rest)
            elif self.nodes[t][0]=='group':
                for child in self.nodes[t][1][4]: visit(child,world,active|{n})
            else: shapes.extend(self._draw(t,world,m,active|{n}-{t}))
        for n in self._roots(): visit(n,Transform(),set())
        return shapes,parts,copies

    def _roots(self):
        children={c for k,p in self.nodes.values() if k=='group' for c in p[4]}
        seen=set()
        for k,p in self.nodes.values():
            if k=='group':
                for child in p[4]:
                    if child in seen: raise ValueError('multiple parents '+child)
                    seen.add(child)
        # A disconnected cycle has no root, so check all parent chains as well.
        parents={c:n for n,(k,p) in self.nodes.items() if k=='group' for c in p[4]}
        for n in parents:
            chain=set()
            while n in parents:
                if n in chain: raise ValueError('parent cycle')
                chain.add(n)
                n=parents[n]
        return [n for n in self.nodes if n not in children]


def read_graph(root,path):
    mats,lights,nodes,ior,shaders,bumps,displacements,volumes,areas={},{},{},{},{},{},{},{},{}
    aspect=None
    clamp=None
    cam=cfg=grade=None
    lens=Lens()
    for kind,*parts in root[2:]:
        if kind=='camera' and cam is None:
            p=prop(parts,'from at up fov','aperture focus distortion')
            eye,at,up=(xyz(p[k]) for k in ('from','at','up'))
            fov=scalar(p['fov'])
            d=tuple(a-b for a,b in zip(eye,at))
            if not 0<fov<179 or dot(d,d)*dot(up,up)-dot(d,up)**2<1e-12:
                raise ValueError('invalid camera basis or FOV')
            cam=eye,at,up,fov
            bend=tuple(map(float,p.get('distortion',(0,))))
            if len(bend) not in (1,2): raise ValueError('distortion takes one or two numbers')
            lens=Lens(scalar(p.get('aperture',[0])),scalar(p['focus']) if 'focus' in p else None,(*bend,0.)[:2])
            if lens.focus is not None and not lens.aperture: raise ValueError('focus needs an aperture')
            continue
        if kind=='grade' and grade is None:
            p=prop(parts,'',' '.join(GRADE_FIELDS))
            grade=Grade(**{k:xyz(v) if k=='balance' else scalar(v) for k,v in p.items()})
            continue
        if kind=='render' and cfg is None:
            p=prop(parts,'height spp depth','aspect clamp')
            if 'aspect' in p:
                aspect=scalar(p.pop('aspect'))
                if not .25<=aspect<=4: raise ValueError('aspect must be in [0.25, 4]')
            if 'clamp' in p:
                clamp=scalar(p.pop('clamp'))
                if not 0<clamp<=1e6: raise ValueError('clamp must be in (0, 1e6]')
            cfg=Render(**{k:int(one(v)) for k,v in p.items()})
            if not (32<=cfg.height<=4096 and 1<=cfg.spp<=4096 and 0<=cfg.depth<=12):
                raise ValueError('render limits')
            continue
        name,*items=parts
        if not isinstance(name,str) or not name or name in mats or name in lights or name in nodes or name in volumes:
            raise ValueError('invalid or duplicate name')
        if kind=='material':
            p=prop(items,'color roughness metallic','ior shader bump displacement')
            c,r,m=xyz(p['color']),scalar(p['roughness']),scalar(p['metallic'])
            if min(c)<0 or not 0.02<=r<=1 or not 0<=m<=1:
                raise ValueError('invalid material')
            mats[name]=c,r,m
            if 'shader' in p:
                if 'ior' in p: raise ValueError('a material takes ior or shader, not both')
                source,*params=p['shader']
                if not isinstance(source,str) or not re.fullmatch(r'[A-Za-z0-9_./-]+',source):
                    raise ValueError('invalid shader name')
                # A .lisp file is relative to the scene. A bare name is looked up in a core or dr_sbcl.
                if source.endswith('.lisp'): source=(path.parent/source).resolve()
                shaders[name]=(source,
                               [(k,[float(x) for x in v]) for k,*v in params])
            if 'bump' in p:
                bump_items=p['bump']
                source_item=next((item for item in bump_items if item[0]=='shader'),None)
                if not source_item or len(source_item)<2:
                    raise ValueError('bump needs (shader NAME)')
                source=source_item[1]
                if not isinstance(source,str) or not re.fullmatch(r'[A-Za-z0-9_./-]+',source):
                    raise ValueError('invalid bump shader name')
                if source.endswith('.lisp'): source=(path.parent/source).resolve()
                params=[]
                for item in bump_items:
                    if item[0]=='param' and len(item)>=3:
                        params.append((item[1],[float(x) for x in item[2:]]))
                bumps[name]=(source,params)
            if 'displacement' in p:
                displacement_items=p['displacement']
                amplitudes=[item for item in displacement_items if item[0]=='amplitude']
                bounds=[item for item in displacement_items if item[0]=='lipschitz']
                if len(amplitudes)!=1 or len(amplitudes[0])!=2 or len(bounds)!=1 or len(bounds[0])!=2:
                    raise ValueError('displacement needs (amplitude VALUE) and (lipschitz BOUND)')
                amplitude=scalar(amplitudes[0][1:])
                lipschitz=scalar(bounds[0][1:])
                if not 0<amplitude<=10 or not 0<lipschitz<=10000:
                    raise ValueError('displacement amplitude must be in (0, 10] and lipschitz in (0, 10000]')
                shader_items=[item for item in displacement_items if item[0]=='shader']
                if len(shader_items)!=1 or len(shader_items[0])!=2:
                    raise ValueError('displacement needs exactly one (shader NAME)')
                source_item=shader_items[0]
                source=source_item[1]
                if not isinstance(source,str) or not re.fullmatch(r'[A-Za-z0-9_./-]+',source):
                    raise ValueError('invalid displacement shader name')
                if source.endswith('.lisp'): source=(path.parent/source).resolve()
                params=[]
                names=set()
                for item in displacement_items:
                    if item[0] in ('shader','amplitude','lipschitz'):
                        continue
                    if (item[0]!='param' or len(item)<3 or not isinstance(item[1],str)
                            or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*',item[1]) or item[1] in names):
                        raise ValueError('displacement parameters use unique (param NAME VALUE...) entries')
                    values=[float(x) for x in item[2:]]
                    if len(values) not in (1,3) or not all(map(math.isfinite,values)):
                        raise ValueError('displacement parameters need one or three finite numbers')
                    names.add(item[1])
                    params.append((item[1],values))
                displacements[name]=(source,params,amplitude,lipschitz)
            if 'ior' in p:
                ior[name]=scalar(p['ior'])
                if not 0.2<=ior[name]<=4: raise ValueError('ior must be in [0.2, 4]')
        elif kind=='light':
            p=prop(items,'color intensity','position direction rect disk sphere at up visible')
            key,=set(p)&{'position','direction'}
            v,c,i=xyz(p[key]),xyz(p['color']),scalar(p['intensity'])
            if min(c)<0 or i<0 or (key=='direction' and not dot(v,v)):
                raise ValueError('invalid light')
            lights[name]=key,v,c,i
            if set(p)&{'rect','disk','sphere','at','up','visible'}:
                if key!='position' or len(set(p)&{'rect','disk','sphere'})!=1:
                    raise ValueError('an area light needs a position and one of rect, disk and sphere')
                areas[name]=Area.parse(p,v)
        elif kind=='volume':
            if len(volumes)==8: raise ValueError('at most 8 volumes')
            volumes[name]=Volume.parse(items,path.parent)
        elif kind in ('object','instance','group'):
            required={'instance':'source','group':'children','object':''}[kind]
            opt={'instance':'material','group':'','object':'material sdf mesh radius blob blob-bulk curves spheres'}[kind]
            p=prop(items,required,'offset rotate scale '+opt)
            s=scalar(p.get('scale',[1]))
            if s<=0: raise ValueError('invalid scale')
            if kind=='object':
                if 'spheres' in p:
                    if root[1][1]!='0.3' or {'mesh','sdf','blob','blob-bulk','curves','radius'} & p.keys():
                        raise ValueError('spheres requires v0.3 and exclusive geometry')
                    data=Spheres.parse(p['spheres'],path.parent)
                elif 'curves' in p:
                    if root[1][1]!='0.3' or {'mesh','sdf','blob','blob-bulk','radius'} & p.keys():
                        raise ValueError('curves requires v0.3 and exclusive geometry')
                    data=Curves.parse(p['curves'],path.parent)
                elif 'blob-bulk' in p:
                    if root[1][1]!='0.3' or {'mesh','sdf','blob','radius'} & p.keys():
                        raise ValueError('blob-bulk requires v0.3 and exclusive geometry')
                    data=Bulk.parse(p['blob-bulk'],path.parent)
                elif 'blob' in p:
                    if root[1][1]!='0.3' or {'mesh','sdf','radius'} & p.keys():
                        raise ValueError('blob requires v0.3 and exclusive geometry')
                    data=Blob.parse(p['blob'])
                elif 'sdf' in p and 'mesh' not in p:
                    r=scalar(p.get('radius',[9]))
                    if r<=0: raise ValueError('invalid bound')
                    data=shape(one(p['sdf'])),r
                elif 'mesh' in p and 'sdf' not in p and 'radius' not in p:
                    data=(path.parent/one(p['mesh'])).resolve()
                else: raise ValueError('expected mesh or sdf')
            elif kind=='group':
                data=tuple(p['children'])
            else:
                data=one(p['source'])
            nodes[name]=kind,(xyz(p.get('offset',ZERO)),xyz(p.get('rotate',ZERO)),s,
                              one(p.get('material',[None])),data)
        else: raise ValueError('unknown field '+kind)
    graph=Graph(cam,cfg,mats,lights,nodes,root[1][1],ior,shaders,aspect,bumps,displacements,volumes,lens,grade,clamp,areas)
    if not cam or not cfg or not lights or not nodes:
        raise ValueError('expected camera, render, lights and objects')
    items,parts,copies=graph.split()   # also checks the nodes
    if not items and not copies: raise ValueError('expected camera, render, lights and objects')
    items+=[x for part in parts for x in part]+list({(m,k):(None,m,parts[k][0][2]) for _,m,k in copies if m}.values())
    for _,mat,data in items:
        if isinstance(data,Curves) and any(mat in d for d in (ior,shaders,bumps,displacements)):
            raise ValueError('curves need a material without ior, shader, bump or displacement')
        if isinstance(data,Spheres) and mat in displacements: raise ValueError('spheres need a material without displacement')
    return graph


def write_graph(g,path):
    path=Path(path).resolve()  # sources are resolved, so relative paths must be taken from the resolved folder
    quote=json.dumps
    def v(t): return ' '.join(map(str,t))
    def expr(t):
        if isinstance(t,list): return '('+' '.join(map(expr,t))+')'
        return str(t)
    eye,at,up,f=g.camera
    r=g.render
    shape=(f' (aspect {g.aspect})' if g.aspect else '')+(f' (clamp {g.clamp})' if g.clamp else '')
    lines=[f'(scene (version {g.version})',f'  (camera (from {v(eye)}) (at {v(at)}) (up {v(up)}) (fov {f}){g.lens.text()})',
           f'  (render (height {r.height}) (spp {r.spp}) (depth {r.depth}){shape})']
    if g.grade: lines.append('  '+g.grade.text())
    for name,(c,b,m) in g.materials.items():
        glass=f' (ior {g.ior[name]})' if name in g.ior else ''
        if name in g.shaders:
            source,params=g.shaders[name]
            values=''.join(f' ({k} {v(x)})' for k,x in params)
            glass=f' (shader {quote(os.path.relpath(source,path.parent) if isinstance(source,Path) else source)}{values})'
        bump=''
        if name in g.bumps:
            source,params=g.bumps[name]
            values=''.join(f' (param {k} {v(x)})' for k,x in params)
            bump=f' (bump (shader {quote(os.path.relpath(source,path.parent) if isinstance(source,Path) else source)}){values})'
        displacement=''
        if name in g.displacements:
            source,params,amplitude,lipschitz=g.displacements[name]
            values=''.join(f' (param {k} {v(x)})' for k,x in params)
            displacement=(f' (displacement (shader {quote(os.path.relpath(source,path.parent) if isinstance(source,Path) else source)}) '
                          f'(amplitude {amplitude}) (lipschitz {lipschitz}){values})')
        lines.append(f'  (material {quote(name)} (color {v(c)}) (roughness {b}) (metallic {m}){glass}{bump}{displacement})')
    for name,(k,a,c,i) in g.lights.items():
        lines.append(f'  (light {quote(name)} ({k} {v(a)}) (color {v(c)}) (intensity {i}){g.areas[name].text() if name in g.areas else ""})')
    for name,f in g.volumes.items():
        source=quote(os.path.relpath(f.source,path.parent) if isinstance(f.source,Path) else f.source)
        values=''.join(f' ({k} {v(x)})' for k,x in f.params)
        lines.append(f'  (volume {quote(name)} (shader {source}{values}) (min {v(f.lower)}) (max {v(f.upper)})'
                     f' (anisotropy {f.anisotropy}) (ambient {v(f.ambient)}) (steps {f.steps}) (shadow-steps {f.shadow_steps}))')
    for name,(kind,(pos,deg,s,mat,data)) in g.nodes.items():
        line=f'  ({kind} {quote(name)} (offset {v(pos)}) (rotate {v(deg)}) (scale {s})'
        if mat: line+=f' (material {quote(mat)})'
        if kind=='group': line+=' (children '+' '.join(map(quote,data))+')'
        elif kind=='instance': line+=f' (source {quote(data)})'
        elif isinstance(data,Bulk):
            file=quote(os.path.relpath(data.file,path.parent))
            line+=f' (blob-bulk (file {file})(format {data.fmt})(weight {data.weight})(threshold {data.threshold})(group {data.group}))'
        elif isinstance(data,Curves):
            file=quote(os.path.relpath(data.file,path.parent))
            line+=f' (curves (file {file}) (width {data.width}) (variation {data.variation}))'
        elif isinstance(data,Spheres):
            line+=f' (spheres (file {quote(os.path.relpath(data.file,path.parent))}) (format {data.fmt}) (radius {data.radius}))'
        elif isinstance(data,Blob):
            line+=f' (blob (iso {data.iso})'
            for pos,axes,power,weight in data.balls:
                line+=f'\n    (ball (pos {v(pos)}) (scale {v(axes)}) (super {v(power)}) (weight {weight}))'
            line+=')'
        elif isinstance(data,Path): line+=' (mesh '+quote(os.path.relpath(data,path.parent))+')'
        else: line+=f' (radius {data[1]}) (sdf {expr(data[0].expression())})'
        lines.append(line+')')
    path.write_text('\n'.join(lines)+'\n)\n')


def lens_code(g,num):
    """Lens and sample-ceiling constants, shared by the CPU and the GPU. Without them the renderer is unchanged."""
    lines=[]
    if g.lens.aperture:
        focus=g.lens.focus if g.lens.focus is not None else math.dist(*g.camera[:2])
        lines+=['#define ALAYA_APERTURE '+num(g.lens.aperture),'#define ALAYA_FOCUS '+num(focus)]
    if any(g.lens.distortion):
        lines+=[f'#define ALAYA_DISTORTION_{k} '+num(x) for k,x in zip('AB',g.lens.distortion)]
    if g.clamp: lines.append('#define ALAYA_CLAMP '+num(g.clamp))  # here so that the CPU and the device both get it
    return lines


def volume_code(g,vec,num):
    """C++ table of the volumes, shared by the CPU and the GPU. Shader slots follow the materials."""
    if not g.volumes: return ''
    v=list(g.volumes.values())
    lines=[f'#define ALAYA_VOLUMES {len(v)}',
           f'#define ALAYA_VOLUME_STEPS {max(x.steps for x in v)}',
           f'#define ALAYA_VOLUME_SHADOW_STEPS {max(x.shadow_steps for x in v)}',
           'FN VolumeBox volumeBox(int i){switch(i){']
    for i,x in enumerate(v):
        lines.append(f'case {i}:return VolumeBox{{{vec(x.lower)},{vec(x.upper)},{vec(x.ambient)},'
                     f'{num(x.anisotropy)},{len(g.materials)+i}}};')
    return '\n'.join(lines+['default:return VolumeBox{};}}'])+'\n'


def light_code(g,vec,num):
    """Sizes of the lights, shared by the CPU and the GPU. Without them the renderer is unchanged."""
    if not g.areas: return []
    lines=['#define ALAYA_AREA_LIGHTS 1','FN AreaLight areaLight(int i){switch(i){']
    for i,(name,(_,pos,_,_)) in enumerate(g.lights.items()):
        if name not in g.areas: continue
        a=g.areas[name]
        if a.shape=='sphere': shape,n,u,v,area=3,ZERO,(a.size[0],0,0),ZERO,math.pi*a.size[0]**2
        else:
            n,x,y=a.axes(pos)
            w,h=[s/2 for s in a.size] if a.shape=='rect' else a.size*2
            shape,area=(1,4*w*h) if a.shape=='rect' else (2,math.pi*w*h)
            u,v=[c*w for c in x],[c*h for c in y]
        lines.append(f'case {i}:return AreaLight{{{shape},{vec(n)},{vec(u)},{vec(v)},{num(area)},{int(a.visible)}}};')
    return [*lines,'default:return AreaLight{};}}']


def compile_graph(g,generate,vec,num,folder=None):
    """Generate only validated numeric literals. Pass paths as separate argv entries.

    With a folder, instances share their meshes and curves, and the placements are written there."""
    lines=['#define ALAYA_GRAPH 1',*lens_code(g,num),*light_code(g,vec,num)]
    if g.volumes: lines.append(volume_code(g,vec,num))
    if g.aspect: lines.append('#define ALAYA_ASPECT '+num(g.aspect))
    meshes,fields,assets=[],[],{}
    def table(typ,name,rows):
        lines.append(f'const vector<{typ}> {name}={{'+',\n'.join(rows)+'};')
    table('GraphMat','palette',['{'+vec(c)+','+num(r)+','+num(m)+','+num(g.ior.get(k,0))+'}'
                                for k,(c,r,m) in g.materials.items()])
    table('Emitter','emitters',['{'+vec(a)+','+vec([x*i for x in c])+','+str(int(k=='position'))+'}'
                              for k,a,c,i in g.lights.values()])
    eye,at,up,fov=g.camera
    lines.append(f'const F eyeG={vec(eye)}, aimG={vec(at)}, upG={vec(up)};')
    lines.append('const float lensScale='+num(4.4*math.tan(math.radians(fov/2)))+';')
    paths=[]
    blobs=[]
    bulk=[]
    loaders=[]
    hair=[]
    round_=[]
    slots={name:i for i,name in enumerate(g.materials)}
    def placement(w,mat): return '{'+','.join([vec(w.offset),*(vec(row) for row in w.rot),num(w.scale),str(slots.get(mat,-1))])+'}'
    shapes,parts,copies=g.split() if folder else (g.flatten(),[],[])
    for w,mat,data in shapes:
        disp_amp=g.displacements.get(mat,(None,None,0.,0.))[2]
        tr=placement(w,mat)
        if isinstance(data,Bulk):
            width={'xyzs':4,'xyzsw':5,'xyzs3r3':9}[data.fmt]
            loaders.append(f'blobFields.emplace_back(Placement{tr},1.f,readBulk(files[{len(bulk)}],{width},{num(data.weight)}),{num(disp_amp)});')
            bulk.append(data.file)
        elif isinstance(data,Curves):
            if not data.file.is_file(): raise FileNotFoundError(data.file)
            hair.append((tr,data))
        elif isinstance(data,Spheres):
            if not data.file.is_file(): raise FileNotFoundError(data.file)
            round_.append((tr,data))
        elif isinstance(data,Blob):
            balls=['{'+','.join((vec(pos),vec(axes),vec(power),num(weight)))+'}'
                   for pos,axes,power,weight in data.balls]
            blobs.append('{'+tr+','+num(data.iso)+',{'+','.join(balls)+'},'+num(disp_amp)+'}')
        elif isinstance(data,Path):
            if not data.is_file(): raise FileNotFoundError(data)
            paths.append(data)
            meshes.append(tr)
        else:
            if data not in assets:
                ns='asset'+str(len(assets))
                assets[data]=ns
                body=generate(data[0].expression(),ZERO,1,data[1],ZERO)
                lines.append('namespace '+ns+'{\n'+body+'}')
            fields.append('{'+tr+','+num(w.scale*data[1])+','+assets[data]+'::field}')
    table('Placement','placements',meshes)
    if bulk:
        lines.append('vector<BlobField> blobFields={'+','.join(blobs)+'};')
        lines.append('#define ALAYA_BULKS '+str(len(bulk)))
        lines.append('void loadBulkFiles(char **files){'+''.join(loaders)+'}')
        paths.extend(bulk)
    else:
        lines.append('#ifdef ALAYA_CUDA_TREE')
        lines.append('vector<BlobField> blobFields={'+','.join(blobs)+'};')
        lines.append('#else')
        table('BlobField','blobFields',blobs)
        lines.append('#endif')
    table('Implicit','implicits',fields)
    if hair or any(isinstance(x[2],Curves) for part in parts for x in part):
        table('Placement','hairPlacements',[tr for tr,_ in hair])
        table('F','hairShape',[vec((c.width,c.variation,0)) for _,c in hair])
        paths.extend(c.file for _,c in hair)
    def sphere_shape(c): return '{'+str(len(c.fmt))+','+num(c.radius)+'}'
    if round_ or any(isinstance(x[2],Spheres) for part in parts for x in part):
        lines.append('struct SphereFile { int width; float radius; };')
        table('Placement','spherePlacements',[tr for tr,_ in round_])
        table('SphereFile','sphereShape',[sphere_shape(c) for _,c in round_])
        paths.extend(c.file for _,c in round_)
    if copies:
        lines.append(f'constexpr int partCount={len(parts)};')
        solid=[(k,*x) for k,part in enumerate(parts) for x in part if isinstance(x[2],Path)]
        curved=[(k,*x) for k,part in enumerate(parts) for x in part if isinstance(x[2],Curves)]
        balls=[(k,*x) for k,part in enumerate(parts) for x in part if isinstance(x[2],Spheres)]
        for x in solid+curved+balls:
            file=getattr(x[3],'file',x[3])
            if not file.is_file(): raise FileNotFoundError(file)
        table('Placement','partMeshes',[placement(w,m) for _,w,m,_ in solid])
        table('int','partMeshOwner',[str(k) for k,*_ in solid])
        paths.extend(x[3] for x in solid)
        if curved:
            table('Placement','partHair',[placement(w,m) for _,w,m,_ in curved])
            table('F','partHairShape',[vec((c.width,c.variation,0)) for *_,c in curved])
            table('int','partHairOwner',[str(k) for k,*_ in curved])
            paths.extend(c.file for *_,c in curved)
        elif hair:
            for typ,name in (('Placement','partHair'),('F','partHairShape'),('int','partHairOwner')): table(typ,name,[])
        if balls or round_:
            table('Placement','partSpheres',[placement(w,m) for _,w,m,_ in balls])
            table('SphereFile','partSphereShape',[sphere_shape(c) for *_,c in balls])
            table('int','partSphereOwner',[str(k) for k,*_ in balls])
            paths.extend(c.file for *_,c in balls)
        file=Path(folder)/'placements.bin'
        file.write_bytes(b''.join(struct.pack('<13f2i',*w.rot[0],*w.rot[1],*w.rot[2],*w.offset,w.scale,slots.get(m,-1),k) for w,m,k in copies))
        paths.append(file)
    return '\n'.join(lines)+'\n',paths
