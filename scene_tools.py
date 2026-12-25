"""Versioned local Alaya MCP scenes. Client input never selects host paths."""
import base64
import json
import math
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from grade import FIELDS as GRADE_FIELDS
from graph import Blob, read_graph
from scene_ir import parse, write_scene
from sdf_render import generate
from modeler_server import project
from modeler.solid import MARKER, evaluate as evaluate_solid

ROOT=Path(__file__).resolve().parent
STORE=ROOT/'build'/'agent'
ID=dict(type='string',pattern='^[0-9a-f]{16}$')
SOURCE=dict(type='string',minLength=1,maxLength=65536)
NAME=dict(type='string',minLength=1,maxLength=80)

def spec(suffix,description,required=(),**props):
    return dict(name='alaya_'+suffix,description=description,
                inputSchema=dict(type='object',properties=props,required=list(required),additionalProperties=False))

def enum(*values):
    return dict(type='string',enum=list(values))

def integer(a,b):
    return dict(type='integer',minimum=a,maximum=b)

def backends():
    """What this host can actually run. The service sets ALAYA_CPU_ONLY=1."""
    if os.environ.get('ALAYA_CPU_ONLY')=='1':return ['cpu']
    gpu='metal' if sys.platform=='darwin' else 'cuda' if shutil.which('nvcc') else None
    return ['cpu',gpu,'auto'] if gpu else ['cpu']

EXAMPLE="""(scene (version 0.3)
 (camera (from 0 -8 4) (at 0 0 1) (up 0 0 1) (fov 35))
 (render (height 480) (spp 16) (depth 3) (aspect 1.5))
 (light "sun" (direction 1 1 -2) (color 1 .95 .9) (intensity 2))
 (light "lamp" (position 2 -3 4) (color 1 .8 .6) (intensity 20))
 (material "wood" (color .9 .9 .9) (roughness .5) (metallic 0) (shader "wood" (ring-scale 14)))
 (material "glass" (color .9 1 1) (roughness .1) (metallic 0) (ior 1.5))
 (material "water" (color .1 .4 .6) (roughness .2) (metallic 0)
  (displacement (shader "waterwave") (amplitude .035) (lipschitz 6.2) (param freq .9)))
 (object "base" (material "wood") (radius 4) (sdf (box (half 2 .2 2))))
 (object "ball" (material "glass") (offset -1 0 1) (radius 1) (sdf (sphere (radius .7))))
 (object "blob" (material "water")
  (blob (iso 1) (ball (pos 1 0 1) (scale 1 1 1) (weight 3)) (ball (pos 1 0 1.6) (scale .8 .8 .8) (weight 3))))
 (instance "ball2" (source "ball") (offset 0 -1 .8) (scale .5))
 (group "pair" (children "ball" "ball2") (rotate 0 0 20)))"""
SYNTAX="""World is Z-up; scale is uniform; rotate is XYZ degrees. Every name is unique. Fields by kind:
material: color, roughness .02-1, metallic 0-1; optional ior (glass, not with shader), shader, bump (no effect on glass; dimpled or bumpy), displacement (SDF and blob only). Shaders are DR names listed by alaya_status; .lisp files are not accepted. shader arguments are (name value); bump and displacement use (param name value). Surface shaders also take (space-scale s).
light: direction (travel direction) or position, color, intensity. A position light becomes an area light with soft shadows by (rect width height), (disk radius) or (sphere radius); rect and disk also need (at x y z), the point they face, and shine on that side only; (visible 0) hides it from the camera. render: height spp depth, optional aspect (width/height .25-4, default .75) and clamp (ceiling on one sample's brightness, e.g. 6; removes white dots near lamps in fog, off by default).
camera options: (aperture r) lens radius in scene units, blurs what is out of focus; (focus d) distance in focus, default the at point; (distortion a b) bends straight lines, positive = barrel, typically .05-.3.
grade (optional, one per scene): develops the finished picture, all fields optional: (exposure stops) (auto key) automatic brightness, typically .2; (balance r g b) (bloom 0-1) (vignette v) (saturation 1) (fringe .0006) (grain .013) (despeckle 4).
volume (CPU or CUDA; not together with scene_volumes): a box of fog drawn with surface shaders and object shadows. (volume "fog" (shader "volumetricfog" (density .05)) (min x y z) (max x y z)), optional anisotropy, ambient, steps, shadow-steps.
object: one of sdf (optional bounding radius, default 9), blob or mesh; sdf and blob need a material. New meshes come from alaya_solid.
sdf: sphere (radius r); box (half x y z); ellipsoid (radii x y z); torus (major R) (minor r); capsule (a x y z) (b x y z) (radius r); plane (normal x y z) (distance d); all but capsule and plane take (center x y z). Two children: union, intersection, subtract, smooth-union (k r), smooth-subtract (k r). One child: translate (t x y z), rotate (deg x y z), scale (s k), mirror (normal x y z). SDF local axes are Y-up: local (x,y,z) becomes (-x,-z,y).
blob: metaballs that fuse within one object. ball scale is the influence radius, larger than the visible surface; optional (super x y z) exponents 2-16.
Example:
"""+EXAMPLE
def number(a,b):
    return dict(type='number',minimum=a,maximum=b)

VEC=dict(type='array',minItems=3,maxItems=3,items=dict(type='number'))
BOUNDS=dict(type='object',properties=dict(min=VEC,max=VEC),required=['min','max'],additionalProperties=False)
def record(required=(),**props):
    return dict(type='object',properties=props,required=list(required),additionalProperties=False)
VOLUME=record(['name','lobes','dr_volume'],name=NAME,
    lobes=dict(type='array',minItems=1,maxItems=96,items=record(['center','radius'],center=VEC,radius=VEC)),
    dr_volume=record(['shader'],shader=NAME,params=dict(type='object'),tint=VEC),
    bounds=BOUNDS,motion=dict(type='object'),
    direct_light=record(strength=number(0,100),radius=number(.01,100)),scatter_emission=dict(type='boolean'))
GOD_RAYS=record(bounds=BOUNDS,density=number(0,1),bottom=dict(type='number'),top=dict(type='number'),
    intensity=number(0,8),anisotropy=number(0,.95),cloud_shadows=dict(type='boolean'))
HEAT_HAZE=record(['bounds'],bounds=BOUNDS,strength=number(0,.25),noise_scale=number(.01,100),velocity=VEC)
VOLUME_EXAMPLE=dict(volumes=[
    dict(name='cloud',lobes=[dict(center=[-9,45,17],radius=[9,6,4]),dict(center=[-3,46,20],radius=[7,6,5]),
                             dict(center=[4,45,17],radius=[8,6,4])],
         dr_volume=dict(shader='volumetriccloud',tint=[.98,.97,.95],
                        params={'phase':[8.5,0,0],'scale':.65,'coverage':.59,'density-gain':2.4,'edge-width':.58}),
         motion=dict(phase=[.6,.1,0])),
    dict(name='smoke',lobes=[dict(center=[3,0,7.5],radius=[5,4,5.5])],
         dr_volume=dict(shader='volumetricsmoke',tint=[.32,.39,.52],
                        params={'origin':[0,0,3],'wind':[3,0,0],'height':9,'base-radius':.4,'spread':1.4,'density':1.8,'phase':[0,0,0]}),
         motion=dict(phase=[1.6,.3,2.8])),
    dict(name='fire',lobes=[dict(center=[4,-3,1.2],radius=[1.2,1.1,1.2])],
         dr_volume=dict(shader='volumetricfire',tint=[.22,.13,.07],
                        params={'origin':[4,-3,.2],'height':1.9,'base-radius':.8,'density':4.8,'intensity':1.6}),
         direct_light=dict(strength=2,radius=.3))])
VOLUME_HELP='''Fork id. Set clouds, fog, smoke or fire on a scene; scene_render then draws them. Replaces all earlier volume settings (scene_read returns them); remove=true deletes them. Coordinates are world space, Z-up.
Each volume has lobes (ellipsoids whose union limits where it exists) and dr_volume {shader, params, tint}. Shaders: volumetriccloud, volumetricfog, volumetricsmoke, volumetricsmokepuffs, volumetricfire; alaya_status with shader lists params. For smoke and fire, params.origin is the source point and a lobe must enclose the plume from there to its top. Optional per volume: bounds (default: around the lobes), motion {point param: velocity per second} used by scene_render time, direct_light {strength, radius} so that fire lights the scene, scatter_emission so that smoke catches that light.
sun points toward the sun (default: opposite the first directional light). god_rays adds sunbeams through haze; keep density near .01. heat_haze refracts what is seen through its bounds. volume_bounce_samples 0-8 needs direct_light.
A scene with volumes has an evening sky, no automatic ground (add a large flat object), no indirect light, and draws DR shader, bump and displacement materials as plain color; glass shows a daytime sky. Image width defaults to 16:9.
Example: '''+json.dumps(VOLUME_EXAMPLE,separators=(',',':'))
# Scenes with volumes: the scene, and the settings as the CLI reads them.
VOLUME_TEMPLATES=dict(MixedValley=('clouds/MixedValley','clouds/MixedValleyAll'),
                      Kiln=('smoke/Kiln','smoke/KilnCalm'),Furnace=('fire/Furnace','fire/FurnaceOn'))
EDIT=dict(type='object',properties=dict(target=NAME,field=NAME,
          values=dict(type='array',minItems=1,maxItems=3,items=dict(type='number')),
          expression=dict(type='string',minLength=3,maxLength=32768),
          remove=dict(type='boolean')),
          required=['target','field'],additionalProperties=False)
TOOLS=[
 spec('scene_create','Start from a template or supply a complete Alaya v0.3 source. Default Studio. Returns a persistent scene ID. Templates with volumes: MixedValley (clouds, fog, smoke over mountains), Kiln (chimney smoke), Furnace (fire). Add clouds, fog, smoke or fire to any scene with alaya_scene_volumes. To animate, use alaya_animation_create. Not available through MCP: blob-bulk files.\n'+SYNTAX,template=enum('Radio','Fusion','Studio',*VOLUME_TEMPLATES),source=SOURCE),
 spec('scene_read','Read editable scene source with object, material and light names. To recover earlier IDs omit id for a recent list.',id=ID),
 spec('scene_edit','Fork id. Send changes or full replacement source. Use the returned id. Each change names a target (object, instance, group, material or light name, or camera, render or grade), a field, and exactly one of: values (1-3 numbers), expression (the whole field in scene syntax) or remove=true (optional fields). '
  'Number fields: camera from at up fov aperture focus distortion; grade exposure auto balance bloom vignette saturation fringe grain despeckle; render height spp depth aspect clamp; light position direction color intensity rect disk sphere at up visible; material color roughness metallic ior; object, instance and group offset rotate scale; sdf object radius. '
  'Expression fields: material shader bump displacement; object sdf blob material; instance source material; group children. '
  'Example: {"target":"enamel","field":"shader","expression":"(shader \\"wood\\" (ring-scale 14))"}. Syntax is in alaya_scene_create. To add or delete an object, light or material send source.', ['id'],id=ID,source=SOURCE,changes=dict(type='array',items=EDIT,minItems=1,maxItems=40)),
 spec('solid','Fork id. Add or replace one mesh using the configured Bob-Pipe or Sculta-Pipe engine, e.g. part = box(2,1,1) | bevel(vertical,0.1,segs=3). Existing mesh available as load("input.obj",yup=false). New objects start at the origin.', ['id','name','code'],id=ID,name=NAME,code=dict(type='string',minLength=1,maxLength=8192),material=NAME),
 spec('scene_volumes',VOLUME_HELP,['id'],id=ID,volumes=dict(type='array',minItems=1,maxItems=8,items=VOLUME),
      sun=VEC,god_rays=GOD_RAYS,heat_haze=HEAT_HAZE,volume_bounce_samples=integer(0,8),remove=dict(type='boolean')),
 spec('scene_render','Render id using Alaya. Returns PNG, actual backend and image statistics. height, spp and depth default to 320, 4 and 2; the render values stored in the scene are not used here, except aspect. Optionally compare against a previous render ID of the same size. For scenes with volumes: time moves them (seconds), grid_scale .35-1 trades detail for speed, and depth has no effect. '
  +('This server renders on the CPU only.' if backends()==['cpu'] else 'Defaults to CPU. GPU supports waterwave as the only displacement and no bump.'), ['id'],id=ID,height=integer(64,1280),spp=integer(1,96),depth=integer(0,6),backend=enum(*backends()),compare=ID,time=number(0,100000),grid_scale=number(.35,1)),
 spec('scene_export','Save editable scene and referenced OBJ assets, and Volume.json if it has volumes, as a ZIP on the MCP host. Returns its path and size.', ['id'],id=ID)
]


def validate(v,p):
    kind=p['type']
    if kind=='object':
        if not isinstance(v,dict):raise ValueError('expected an object')
        if 'properties' not in p:return
        wrong=[*(set(v)-p['properties'].keys()),*(set(p['required'])-v.keys())]
        if wrong:raise ValueError('invalid or missing arguments: '+', '.join(sorted(k[:40] for k in wrong)))
        for k,x in v.items():validate(x,p['properties'][k])
    elif kind=='array':
        if not isinstance(v,list) or not p['minItems']<=len(v)<=p['maxItems']:raise ValueError('array size')
        for x in v:validate(x,p['items'])
    elif kind=='string':
        if not isinstance(v,str) or not p.get('minLength',0)<=len(v)<=p.get('maxLength',65536) or not re.fullmatch(p.get('pattern',r'[\s\S]*'),v):
            raise ValueError('invalid string or ID')
        if 'enum' in p and v not in p['enum']:raise ValueError('invalid option '+v[:40]+'; choose '+', '.join(p['enum']))
    elif kind=='boolean':
        if type(v)!=bool:raise ValueError('expected true or false')
    elif kind=='integer':
        if type(v)!=int or not p['minimum']<=v<=p['maximum']:raise ValueError('integer out of range')
    elif type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1e6:raise ValueError('invalid number')
    elif not p.get('minimum',v)<=v<=p.get('maximum',v):
        raise ValueError(f"{v} is outside {p['minimum']} to {p['maximum']}")


def result(**data):
    return [dict(type='text',text=json.dumps(data,ensure_ascii=False))]


def read(id):
    folder=STORE/id
    if not (folder/'Scene.alaya').is_file():raise ValueError('unknown scene ID')
    return (folder/'Scene.alaya').read_text(),{p.name:p.read_text() for p in folder.glob('*.obj')}


def check_shaders(g):
    """Allow only shaders already in the host's core, with arguments they declare.

    A .lisp path would build and run a host file, and argument names are copied
    into generated C++, so both are checked before anything is compiled.
    """
    uses=[('surface',m,*v) for m,v in g.shaders.items()]+[('bump',m,*v) for m,v in g.bumps.items()]
    uses+=[('displacement',m,*v[:2]) for m,v in g.displacements.items()]
    uses+=[('volume',m,v.source,v.params) for m,v in g.volumes.items()]
    if not uses:return
    import dr_lisp
    known=dr_lisp.catalog()
    if not known:raise ValueError('no DR shader core on this host')
    for kind,material,source,params in uses:
        if not isinstance(source,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',source):
            raise ValueError(f'{material}: use a DR shader name, not a file')
        entry=known.get(source.lower().replace('-','_'))
        if not entry:raise ValueError(f'{material}: unknown shader {source}; alaya_status lists them')
        if entry['kind']!=kind:raise ValueError(f"{material}: {source} is a {entry['kind']} shader, not {kind}")
        declared=dict(entry['params'])
        if kind=='surface':declared.update({'space-scale':'f','space-axes':'p'})
        for key,values in params:
            type_=declared.get(key.lower()) if isinstance(key,str) else None
            if type_ not in ('f','p','c'):
                names=', '.join(k for k,t in declared.items() if t!='s')
                raise ValueError(f'{material}: {source} has no numeric parameter {str(key)[:40]}; it has {names}')
            if len(values)!=(1 if type_=='f' else 3) or not all(map(math.isfinite,values)):
                raise ValueError(f"{material}: {key} takes {'one number' if type_=='f' else 'three numbers'}")


def volume_shaders():
    """Volume shaders in the core that cloud_render loads, which is not the surface shaders' core."""
    import dr_lisp
    from dr_core import resolve_core
    try:core=resolve_core(os.environ.get('DR_CORE'))
    except OSError:return {}
    # shader.core also has an older kind of volume shader that does not write a density.
    return {k:v for k,v in dr_lisp.catalog([core]).items() if v['kind']=='volume' and k.startswith('volumetric')}


def around(boxes):
    """Smallest bounds holding every (lower, upper) pair."""
    lower,upper=zip(*boxes)
    return dict(min=[min(c) for c in zip(*lower)],max=[max(c) for c in zip(*upper)])


def volume_settings(args,g):
    """Fill in defaults and check everything cloud_render would read. Returns its JSON."""
    import copy
    from cloud_render import multi_volume_source
    out=copy.deepcopy({k:args[k] for k in ('sun','volumes','god_rays','heat_haze','volume_bounce_samples') if k in args})
    known=volume_shaders()
    if not known:raise ValueError('no DR volume shader core on this host')
    for volume in out['volumes']:
        name,config=volume['name'],volume['dr_volume']
        entry=known.get(config['shader'].lower().replace('-','_'))
        if not entry:raise ValueError(f"{name}: unknown volume shader {config['shader']}; choose "+', '.join(sorted(known)))
        for key,value in config.get('params',{}).items():
            type_=entry['params'].get(key.lower())
            if type_ not in ('f','p','c'):
                raise ValueError(f"{name}: {config['shader']} has no parameter {key[:40]}; it has "+', '.join(entry['params']))
            if isinstance(value,list)!=(type_!='f'):
                raise ValueError(f"{name}: {key} takes {'one number' if type_=='f' else 'three numbers'}")
        if 'bounds' not in volume:
            # A little room, so that rounding cannot push a lobe outside.
            volume['bounds']=around([([c-1.001*r for c,r in zip(l['center'],l['radius'])],
                                      [c+1.001*r for c,r in zip(l['center'],l['radius'])]) for l in volume['lobes']])
    if 'sun' not in out:
        light=next((v for kind,v,_,_ in g.lights.values() if kind=='direction'),None)
        out['sun']=[-x for x in light] if light else [.4,-.6,.5]
    if 'god_rays' in out and 'bounds' not in out['god_rays']:
        out['god_rays']['bounds']=around([(v['bounds']['min'],v['bounds']['max']) for v in out['volumes']])
    try:multi_volume_source(out)
    except (KeyError,TypeError) as exc:raise ValueError(f'invalid volume settings: {exc}')
    return out


def volumes_of(id):
    path=STORE/id/'Volume.json'
    return json.loads(path.read_text()) if path.is_file() else None


def ignored(g):
    """Say what the volume renderer leaves out, instead of drawing it wrong in silence."""
    names=sorted({*g.shaders,*g.bumps,*g.displacements})
    return [f"With volumes, DR shaders, bump and displacement are not drawn: {', '.join(names)}"] if names else []


def template(name):
    """Source, OBJ assets and volume settings of a built-in example."""
    if name not in VOLUME_TEMPLATES:return (ROOT/'examples'/(name+'.alaya')).read_text(),{},None
    scene,volume=(ROOT/'examples'/p for p in VOLUME_TEMPLATES[name])
    src=scene.with_suffix('.alaya').read_text()
    settings=json.loads(volume.with_suffix('.json').read_text())
    if 'volumes' not in settings:
        settings=dict(sun=settings['sun'],volumes=[dict(name=name.lower(),**{k:settings[k] for k in ('bounds','lobes','dr_volume')})])
    meshes={part[1] for node in parse(src)[2:] for part in node[2:] if part[0]=='mesh'}
    # MCP scenes keep their meshes beside them, so drop any folder from the paths.
    for m in meshes:src=src.replace(json.dumps(m),json.dumps(Path(m).name))
    return src,{Path(m).name:(scene.parent/m).read_text() for m in meshes},settings


def checked(src,folder):
    if len(src)>65536 or src.count('(')>3000:raise ValueError('scene too large')
    root=parse(src)
    if root[0]!='scene' or root[1] not in (['version','0.2'],['version','0.3']):
        raise ValueError('expected Alaya scene v0.2 or v0.3')
    for item in root[2:]:
        if item[0]=='object':
            for part in item[2:]:
                if part[0]=='mesh' and not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}\.obj',part[1]):
                    raise ValueError('only managed OBJ filenames')
    if any(isinstance(x,list) and x and x[0]=="blob-bulk" for node in root[2:] for x in node[2:]):
        raise ValueError("blob-bulk requires the local CLI")
    if any(isinstance(x,list) and x and x[0] in ("curves","spheres") for node in root[2:] for x in node[2:]):
        raise ValueError("curves and spheres require the local CLI")
    g=read_graph(root,folder/'Scene.alaya')
    if len(g.nodes)>128:raise ValueError('too many objects')
    check_shaders(g)
    for obj in [p[4] for k,p in g.nodes.values() if k=='object']:
        if isinstance(obj,tuple):generate(obj[0].expression(),(0,0,0),1,obj[1],(0,0,0))
    return g


def save(src,assets,parent=None,volumes=None):
    id=secrets.token_hex(8)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        p=Path(tmp)
        g=checked(src,p)
        if sum(len(v) for v in assets.values())>12000000:raise ValueError('asset limit')
        project(dict(source=src,assets=assets),p,'open')
        (p/'Scene.alaya').write_text(src)
        (p/'parent').write_text(parent or '')
        extra={}
        if volumes:
            (p/'Volume.json').write_text(json.dumps(volumes))
            extra=dict(volumes=[v['name'] for v in volumes['volumes']],warnings=ignored(g))
        p.rename(STORE/id)
    return result(id=id,parent=parent,nodes=list(g.nodes),materials=list(g.materials),**extra)


# Number fields, then fields given as an expression.
PLACE='offset rotate scale'.split()
FIELDS=dict(camera=('from at up fov aperture focus distortion'.split(),[]),grade=(GRADE_FIELDS,[]),render=('height spp depth aspect clamp'.split(),[]),
            light=('position direction color intensity rect disk sphere at up visible'.split(),[]),
            material=('color roughness metallic ior'.split(),'shader bump displacement'.split()),
            object=(PLACE+['radius'],'sdf blob material'.split()),
            volume=('min max anisotropy ambient steps shadow-steps'.split(),['shader']),
            instance=(PLACE,'source material'.split()),group=(PLACE,['children']))

def patch(src,changes):
    root=parse(src)
    for change in changes:
        name,key=change['target'],change['field']
        if sum(k in change for k in ('values','expression','remove'))!=1 or change.get('remove') is False:
            raise ValueError('give one of values, expression or remove=true for '+key)
        singles=('render','camera','grade')
        if name=='grade' and not any(x[0]=='grade' for x in root[2:]):root.append(['grade'])
        matches=[x for x in root[2:] if (x[0] if x[0] in singles else x[1])==name]
        if len(matches)!=1:raise ValueError('unknown or ambiguous target '+name)
        node=matches[0]
        numeric,other=FIELDS[node[0]]
        if key not in numeric+other:
            raise ValueError(f"unsupported field {key}; {node[0]} has {', '.join(numeric+other)}")
        if 'remove' in change:
            if not any(isinstance(x,list) and x[0]==key for x in node):raise ValueError('missing field '+key)
            part=None
        elif 'expression' in change:
            part=parse(change['expression'])
            if part[0]!=key:raise ValueError(f'expression must be ({key} ...)')
        else:
            v=change['values']
            if key in other:raise ValueError(f'{key} needs an expression')
            if node[0]=='render' and key not in ('aspect','clamp') and any(int(x)!=x for x in v):raise ValueError('integer render setting required')
            part=[key,*(str(int(x) if int(x)==x else x) for x in v)]
        # A light has one of position or direction, and an object one kind of geometry.
        drop={key}
        if part:
            for rivals in (('position','direction'),('rect','disk','sphere'),('sdf','blob','mesh')):
                if key in rivals:drop.update(rivals)
            if key=='blob':drop.add('radius')
        at=next((i for i,x in enumerate(node) if isinstance(x,list) and x[0]==key),len(node))
        keep=lambda xs:[x for x in xs if not isinstance(x,list) or x[0] not in drop]
        node[:]=keep(node[:at])+([part] if part else [])+keep(node[at+1:])
    return serialize(root)


def serialize(root):
    def expr(x):
        if not isinstance(x,list):return json.dumps(x,ensure_ascii=False)
        return '('+' '.join(expr(item) for item in x)+')'
    # Rebuild via the validated IR to quote names and write numeric fields canonically.
    with tempfile.TemporaryDirectory(dir=STORE) as d:
        p=Path(d)/'Scene.alaya'
        g=checked(expr(root),p.parent)
        write_scene(g,p)
        return p.read_text()


def status(args):
    """What this server can do now, read from the host rather than written down here."""
    import dr_lisp
    known={**dr_lisp.catalog(),**volume_shaders()}
    if 'shader' in args:
        name=args['shader'].lower().replace('-','_')
        if name not in known:raise ValueError('unknown shader '+args['shader'])
        types=dict(f='number',p='point (3 numbers)',c='color (3 numbers)',s='string (not settable)')
        return dict(shader=name,kind=known[name]['kind'],
                    params={k:types.get(t,t) for k,t in known[name]['params'].items()})
    limits=next(t for t in TOOLS if t['name']=='alaya_scene_render')['inputSchema']['properties']
    return dict(backends=backends(),
                renderLimits={k:limits[k]['maximum'] for k in ('height','spp','depth')},
                shaders={kind:sorted(n for n,e in known.items() if e['kind']==kind)
                         for kind in ('surface','bump','displacement')}|{'volume':sorted(volume_shaders())},
                notAvailable=['blob-bulk files','custom .lisp shaders'])


def process(cmd,data,timeout):
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          start_new_session=True,text=True)
    try:
        out,err=proc.communicate(data,timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid,signal.SIGKILL)
        proc.wait()
        raise RuntimeError('Alaya job timed out')
    if proc.returncode:raise ValueError(err[-750:] or 'Alaya job failed')
    return out


def solid(src,assets,args):
    root=parse(src)
    name=args['name']
    node=next((x for x in root[2:] if x[0]=='object' and x[1]==name),None)
    original=''
    if node:
        mesh=next((x for x in node[2:] if x[0]=='mesh'),None)
        if not mesh:raise ValueError('name already used by non-mesh geometry')
        original=assets[mesh[1]]
    else:
        mesh=['mesh','']
        node=['object',name,mesh]
        root.append(node)
    if 'material' in args:
        node[:]=[x for x in node if not isinstance(x,list) or x[0]!='material']
        node.append(['material',args['material']])
    mesh[1]='part-'+secrets.token_hex(5)+'.obj'
    code=args['code']
    if 'input.obj' not in code:original=''
    if original.startswith(MARKER):original=original.partition('\n')[2]
    recipe=dict(code=code,input=original)
    raw=evaluate_solid(recipe)
    assets[mesh[1]]=MARKER+json.dumps(recipe)+'\n'+raw
    return serialize(root)


def render(id,a):
    folder=STORE/id
    from sdf_render import output
    from run import png
    from dataclasses import replace
    scene=checked((folder/'Scene.alaya').read_text(),folder)
    scene.render=replace(scene.render,height=a.get('height',320),spp=a.get('spp',4),depth=a.get('depth',2))
    ppm=folder/'frame.ppm'
    if (folder/'Volume.json').is_file():
        subprocess.run([sys.executable,'cloud_render.py',folder/'Scene.alaya',folder/'Volume.json',ppm,
                        '--height',str(scene.render.height),'--spp',str(scene.render.spp),
                        '--time',str(a.get('time',0)),'--volume-grid-scale',str(a.get('grid_scale',1))],
                       check=True,stdout=subprocess.DEVNULL)
        backend='cpu'
    else:backend=output(scene,ppm,backend=a.get('backend','cpu'))
    png(ppm,folder/'frame.png')
    print(backend)


def frame(id,a):
    if os.environ.get('ALAYA_CPU_ONLY')=='1':a=dict(a,backend='cpu')
    rid=secrets.token_hex(8)
    src,assets=read(id)
    volumes=volumes_of(id)
    if volumes and a.get('backend','cpu') not in ('cpu','auto'):raise ValueError('volumes render on the CPU only')
    if not volumes and {'time','grid_scale'}&a.keys():raise ValueError('time and grid_scale need a scene with volumes')
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        p=Path(tmp)
        (p/'Scene.alaya').write_text(src)
        for k,v in assets.items():(p/k).write_text(v)
        if volumes:(p/'Volume.json').write_text(json.dumps(volumes))
        start=time.monotonic()
        backend=process([sys.executable,'scene_tools.py',p.name],json.dumps(a),300).strip()
        raw=(p/'frame.ppm').read_bytes()
        _,size,_,pixels=raw.split(b'\n',3)
        meta=dict(id=id,render_id=rid,backend=backend,seconds=round(time.monotonic()-start,3),
                  size=size.decode(),mean_rgb=[round(sum(pixels[k::3])/(len(pixels)//3),2) for k in range(3)],
                  clipped_channels=round((pixels.count(0)+pixels.count(255))/len(pixels),6))
        if volumes:meta['warnings']=ignored(checked(src,p))
        if 'compare' in a:
            prev=STORE/a['compare']/'frame.ppm'
            if not prev.is_file():raise ValueError('unknown render ID')
            old=prev.read_bytes().split(b'\n',3)
            if old[1]!=size:raise ValueError('compare requires equal frame size')
            meta['mae']=round(sum(abs(x-y) for x,y in zip(pixels,old[3]))/len(pixels),6)
        picture=(p/'frame.png').read_bytes()
        out=STORE/rid
        out.mkdir(mode=0o700)
        for file in ('frame.ppm','frame.png'):(p/file).rename(out/file)
        meta['png']=str(out/'frame.png')
        return result(**meta)+[dict(type='image',mimeType='image/png',data=base64.b64encode(picture).decode())]


def call(name,args):
    tool=next(t for t in TOOLS if t['name']==name)
    validate(args,tool['inputSchema'])
    STORE.mkdir(mode=0o700,parents=True,exist_ok=True)
    id=args.get('id')
    if name=='alaya_scene_create':
        if 'source' in args and 'template' in args:raise ValueError('choose source or template')
        if 'source' in args:return save(args['source'],{})
        src,assets,volumes=template(args.get('template','Studio'))
        return save(src,assets,volumes=volumes)
    if name=='alaya_scene_read' and not id:
        recent=sorted(STORE.glob('*/Scene.alaya'),key=lambda p:p.stat().st_mtime,reverse=True)
        return result(ids=[p.parent.name for p in recent[:20]])
    src,assets=read(id)
    volumes=volumes_of(id)
    if name=='alaya_scene_volumes':
        if ('volumes' in args)==('remove' in args) or args.get('remove') is False:
            raise ValueError('give volumes, or remove=true')
        if 'remove' in args:
            if len(args)>2:raise ValueError('remove=true takes only id')
            return save(src,assets,id)
        with tempfile.TemporaryDirectory(dir=STORE) as tmp:
            return save(src,assets,id,volume_settings(args,checked(src,Path(tmp))))
    if name=='alaya_scene_read':
        names={k:[] for k in ('object','instance','group','material','light')}
        for x in parse(src)[2:]:
            if x[0] in names:names[x[0]].append(x[1])
        return result(id=id,source=src,names=names,parent=(STORE/id/'parent').read_text(),assets=list(assets),**(dict(volumes=volumes) if volumes else {}))
    if name=='alaya_scene_edit':
        if ('changes' in args)==('source' in args):raise ValueError('choose changes or source')
        return save(args.get('source') or patch(src,args['changes']),assets,id,volumes)
    if name=='alaya_solid':return save(solid(src,assets,args),assets,id,volumes)
    if name=='alaya_scene_render':return frame(id,args)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        _,archive=project(dict(source=src,assets=assets),Path(tmp),'save')
        dest=STORE/id/'Scene.zip'
        temp=Path(tmp)/'Scene.zip'
        temp.write_bytes(archive)
        if volumes:
            # ./alaya clouds Scene.alaya Volume.json out.png
            with zipfile.ZipFile(temp,'a',zipfile.ZIP_DEFLATED) as z:z.writestr('Volume.json',json.dumps(volumes,indent=1))
        temp.replace(dest)
        return result(id=id,zip=str(dest),bytes=len(archive))


if __name__=='__main__':
    render(sys.argv[1],json.load(sys.stdin))
