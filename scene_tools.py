"""Versioned local Alaya MCP scenes. Client input never selects host paths."""
import base64
import json
import math
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from graph import Blob, read_graph
from scene_ir import parse, write_scene
from sdf_render import generate
from modeler_server import project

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

EDIT=dict(type='object',properties=dict(target=NAME,field=NAME,
          values=dict(type='array',minItems=1,maxItems=3,items=dict(type='number'))),
          required=['target','field','values'],additionalProperties=False)
TOOLS=[
 spec('scene_create','Start from Radio, Fusion or Studio, or supply a complete Alaya v0.3 source. Default Studio. Returns a persistent scene ID.',template=enum('Radio','Fusion','Studio'),source=SOURCE),
 spec('scene_read','Read editable scene source and object names. To recover earlier IDs omit id for a recent list.',id=ID),
 spec('scene_edit','Fork id. Send changes [{target,field,values}] or full replacement source. Targets are object/group/material/light names or camera/render. Fields include offset, rotate, scale, color, roughness, metallic, from, at, fov, intensity. Use returned id.', ['id'],id=ID,source=SOURCE,changes=dict(type='array',items=EDIT,minItems=1,maxItems=40)),
 spec('solid','Fork id. Add or replace one named mesh using Sculta-Pipe, e.g. part = box(2,1,1) | bevel(vertical,0.1,segs=3). Existing mesh available as load("input.obj",yup=false). New objects start at the origin.', ['id','name','code'],id=ID,name=NAME,code=dict(type='string',minLength=1,maxLength=8192),material=NAME),
 spec('scene_render','Render id using Alaya. Returns PNG, actual backend and image statistics. Defaults to a CPU preview; optionally compare against a previous render ID.', ['id'],id=ID,height=integer(64,1280),spp=integer(1,96),depth=integer(0,6),backend=enum('cpu','cuda','metal','auto'),compare=ID),
 spec('scene_export','Save editable scene and referenced OBJ assets as a ZIP on the MCP host. Returns its path and size.', ['id'],id=ID)
]


def validate(v,p):
    kind=p['type']
    if kind=='object':
        if not isinstance(v,dict) or set(v)-p['properties'].keys() or set(p['required'])-v.keys():
            raise ValueError('invalid or missing arguments')
        for k,x in v.items():validate(x,p['properties'][k])
    elif kind=='array':
        if not isinstance(v,list) or not p['minItems']<=len(v)<=p['maxItems']:raise ValueError('array size')
        for x in v:validate(x,p['items'])
    elif kind=='string':
        if not isinstance(v,str) or not p.get('minLength',0)<=len(v)<=p.get('maxLength',65536) or not re.fullmatch(p.get('pattern',r'[\s\S]*'),v):
            raise ValueError('invalid string or ID')
        if 'enum' in p and v not in p['enum']:raise ValueError('invalid option')
    elif kind=='integer':
        if type(v)!=int or not p['minimum']<=v<=p['maximum']:raise ValueError('integer out of range')
    elif type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1e6:raise ValueError('invalid number')


def result(**data):
    return [dict(type='text',text=json.dumps(data,ensure_ascii=False))]


def read(id):
    folder=STORE/id
    if not (folder/'Scene.alaya').is_file():raise ValueError('unknown scene ID')
    return (folder/'Scene.alaya').read_text(),{p.name:p.read_text() for p in folder.glob('*.obj')}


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
    g=read_graph(root,folder/'Scene.alaya')
    if len(g.nodes)>128:raise ValueError('too many objects')
    for _,_,obj in g.flatten():
        if isinstance(obj,tuple):generate(obj[0].expression(),(0,0,0),1,obj[1],(0,0,0))
    return g


def save(src,assets,parent=None):
    id=secrets.token_hex(8)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        p=Path(tmp)
        g=checked(src,p)
        if sum(len(v) for v in assets.values())>12000000:raise ValueError('asset limit')
        project(dict(source=src,assets=assets),p,'open')
        (p/'Scene.alaya').write_text(src)
        (p/'parent').write_text(parent or '')
        p.rename(STORE/id)
    return result(id=id,parent=parent,nodes=list(g.nodes),materials=list(g.materials))


def patch(src,changes):
    root=parse(src)
    for change in changes:
        name,key,v=change['target'],change['field'],change['values']
        matches=[x for x in root[2:] if (x[0] if x[0] in ('render','camera') else x[1])==name]
        if len(matches)!=1:raise ValueError('unknown or ambiguous target '+name)
        node=matches[0]
        allowed={'camera':'from at up fov','light':'position direction color intensity',
                 'render':'height spp depth','material':'color metallic roughness'}
        if key not in allowed.get(node[0],'offset rotate scale').split():raise ValueError('unsupported field '+key)
        part=next((x for x in node if isinstance(x,list) and x[0]==key),None)
        if part is None:
            if key not in ('offset','rotate','scale'):raise ValueError('missing field '+key)
            part=[key];node.append(part)
        if node[0]=='render' and any(int(x)!=x for x in v):raise ValueError('integer render setting required')
        part[1:]=[str(int(x) if int(x)==x else x) for x in v]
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
    from modeler.sculta import worker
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
    if original.startswith('# AlayaSculta1 '):original=original.partition('\n')[2]
    recipe=json.dumps(dict(code=code,input=original))
    with tempfile.TemporaryDirectory(dir=STORE) as d:
        js=Path(d)/'solid.mjs'
        js.write_text(worker()+"""
import {readFileSync} from 'node:fs'
try {
 const raw=await solid(JSON.parse(readFileSync(0,'utf8')))
 if(raw.length>4000000)throw Error('mesh too large')
 process.stdout.write(raw)
} catch(e){console.error(e.message);process.exitCode=1}
""")
        raw=process(['node','--max-old-space-size=384',str(js)],recipe,25)
    assets[mesh[1]]='# AlayaSculta1 '+recipe+'\n'+raw
    return serialize(root)


def render(id,a):
    folder=STORE/id
    from sdf_render import output
    from run import png
    from dataclasses import replace
    scene=checked((folder/'Scene.alaya').read_text(),folder)
    scene.render=replace(scene.render,height=a.get('height',320),spp=a.get('spp',4),depth=a.get('depth',2))
    ppm=folder/'frame.ppm'
    backend=output(scene,ppm,backend=a.get('backend','cpu'))
    png(ppm,folder/'frame.png')
    print(backend)


def frame(id,a):
    if os.environ.get('ALAYA_CPU_ONLY')=='1':a=dict(a,backend='cpu')
    rid=secrets.token_hex(8)
    src,assets=read(id)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        p=Path(tmp)
        (p/'Scene.alaya').write_text(src)
        for k,v in assets.items():(p/k).write_text(v)
        start=time.monotonic()
        backend=process([sys.executable,'scene_tools.py',p.name],json.dumps(a),300).strip()
        raw=(p/'frame.ppm').read_bytes()
        _,size,_,pixels=raw.split(b'\n',3)
        meta=dict(id=id,render_id=rid,backend=backend,seconds=round(time.monotonic()-start,3),
                  size=size.decode(),mean_rgb=[round(sum(pixels[k::3])/(len(pixels)//3),2) for k in range(3)],
                  clipped_channels=round((pixels.count(0)+pixels.count(255))/len(pixels),6))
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
        src=args.get('source') or (ROOT/'examples'/(args.get('template','Studio')+'.alaya')).read_text()
        return save(src,{})
    if name=='alaya_scene_read' and not id:
        recent=sorted(STORE.glob('*/Scene.alaya'),key=lambda p:p.stat().st_mtime,reverse=True)
        return result(ids=[p.parent.name for p in recent[:20]])
    src,assets=read(id)
    if name=='alaya_scene_read':
        return result(id=id,source=src,parent=(STORE/id/'parent').read_text(),assets=list(assets))
    if name=='alaya_scene_edit':
        if ('changes' in args)==('source' in args):raise ValueError('choose changes or source')
        return save(args.get('source') or patch(src,args['changes']),assets,id)
    if name=='alaya_solid':return save(solid(src,assets,args),assets,id)
    if name=='alaya_scene_render':return frame(id,args)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        _,archive=project(dict(source=src,assets=assets),Path(tmp),'save')
        dest=STORE/id/'Scene.zip'
        temp=Path(tmp)/'Scene.zip'
        temp.write_bytes(archive);temp.replace(dest)
        return result(id=id,zip=str(dest),bytes=len(archive))


if __name__=='__main__':
    render(sys.argv[1],json.load(sys.stdin))
