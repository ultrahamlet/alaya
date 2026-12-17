"""MCP animations: prepared frame folders or keyframes, rendered to MP4 in the background."""
import base64
import copy
import fcntl
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import scene_tools as scenes
from graph import rotation
from scene_tools import ID, NAME, ROOT, STORE, VEC, enum, integer, number, record, result, spec

MAX_FRAMES=1440
LOCK=STORE/'animation.lock'
FOLDER=dict(type='string',pattern=r'[^/\\\x00-\x1f.][^/\\\x00-\x1f]{0,99}')
KEY=record(['t'],t=number(0,60),ease=enum('smooth','linear','hold'),move=VEC,rotate=VEC,scale=VEC,
           tint=VEC,params=dict(type='object'),at=VEC,fov=number(1,150),**{'from':VEC})
WAVE=record(['period'],period=number(.05,60),move=VEC,rotate=VEC,phase=number(-1,1),start=number(0,60),end=number(0,60))
TRACK=record(['targets'],targets=dict(type='array',minItems=1,maxItems=32,items=NAME),pivot=VEC,
             keys=dict(type='array',minItems=1,maxItems=64,items=KEY),wave=WAVE)
EXAMPLE=dict(id='0123456789abcdef',seconds=4,tracks=[
    dict(targets=['body','eyes'],wave=dict(move=[0,0,.12],period=2),
         keys=[dict(t=0,move=[6,0,0]),dict(t=1.5,move=[0,0,0]),dict(t=2.5,rotate=[0,0,0]),dict(t=3,rotate=[0,15,0]),dict(t=3.5,rotate=[0,0,0])]),
    dict(targets=['eyes'],keys=[dict(t=2,scale=[1,1,1]),dict(t=2.1,scale=[1,1,.1]),dict(t=2.2,scale=[1,1,1])]),
    dict(targets=['camera'],keys=[dict(t=0,fov=40),dict(t=4,fov=34)])])
CREATE_HELP='''Make an animation, in one of two ways. Returns an animation id for alaya_animation_render.
1. folder: load a prepared folder on the MCP host exactly as it is (data/Scene.alaya and data/frames/0000.json, 0001.json ...). Never copy such frame data by hand. Call with no arguments to list the folders. scene_at (seconds) also returns that moment as a scene id, to edit or to animate with tracks.
2. id, seconds and tracks: animate a scene with keyframes. A track moves its targets together: volume names, one lobe of a volume as name#0 (counting from 0), object, instance or group names, or camera alone.
Keys hold t (seconds) and any of: move (offset from the original place), rotate (degrees around X, Y, Z), scale ([1,1,1] is the original size), tint and params (volumes), from, at and fov (camera only). Each field is interpolated between the keys that give it and held before the first and after the last. ease is how to arrive at a key: smooth (default), linear or hold.
wave adds a sine wave of move or rotate with a period in seconds; phase is in turns, start and end limit it. Several tracks may share a target; their changes add up in the order given.
Volumes and lobes turn and scale around pivot (default: the center of the targets), which follows them when earlier tracks move them. Lobes keep their axes when turned. Objects turn around their own origin and scale evenly. Volume motion also runs.
fps defaults to 24.
Example: '''+json.dumps(EXAMPLE,separators=(',',':'))
SIZE=dict(height=integer(64,1280),spp=integer(1,96),depth=integer(0,6),grid_scale=number(.35,1))
TOOLS=[
 spec('animation_create',CREATE_HELP,folder=FOLDER,scene_at=number(0,60),id=ID,seconds=number(.05,60),
      tracks=dict(type='array',minItems=1,maxItems=64,items=TRACK),fps=integer(1,60)),
 spec('animation_render','Render an animation from alaya_animation_create. With preview (seconds of up to 8 moments) returns one picture of those moments now; check it before the full render. Without preview starts an MP4 in the background and returns a job id at once; a long one takes many minutes. Calling again with the same settings never starts twice: it reports the job, or continues it if it stopped. One job runs at a time. '
      'Sizes default to those stored with a prepared folder, else 480 high and 8 spp; a preview defaults to 240 high and 4 spp.',
      ['animation'],animation=ID,preview=dict(type='array',minItems=1,maxItems=8,items=number(0,60)),**SIZE),
 spec('animation_status','Progress of a background render: state, frames done, seconds left, and when done the MP4 path with a picture of 8 moments. Wait for about the seconds left before asking again. cancel=true stops it; finished frames are kept. Omit job for a list.',job=ID,cancel=dict(type='boolean')),
]


# Keyframes

def blend(keys,field,t,get=lambda k,f:k.get(f)):
    """Value of one field at t, or None when no key gives it."""
    points=[(k['t'],get(k,field),k.get('ease','smooth')) for k in keys if get(k,field) is not None]
    if not points:return None
    if t<=points[0][0]:return points[0][1]
    for (t0,a,_),(t1,b,ease) in zip(points,points[1:]):
        if t<t1:
            u=0 if ease=='hold' else (t-t0)/(t1-t0)
            if ease=='smooth':u=u*u*(3-2*u)
            return [x+(y-x)*u for x,y in zip(a,b)] if isinstance(a,list) else a+(b-a)*u
    return points[-1][1]


def pose(track,t):
    """Offset, degrees and scale of a track at t."""
    keys=track.get('keys',[])
    move,turn,scale=(blend(keys,f,t) or d for f,d in (('move',[0,0,0]),('rotate',[0,0,0]),('scale',[1,1,1])))
    wave=track.get('wave')
    if wave and wave.get('start',0)<=t<=wave.get('end',math.inf):
        # Ease in and out of a wave that starts or ends on the way.
        edge=min(.25,wave['period']/4)
        fade=min(1,(t-wave['start'])/edge if 'start' in wave else 1,(wave['end']-t)/edge if 'end' in wave else 1)
        s=fade*math.sin(2*math.pi*(t/wave['period']+wave.get('phase',0)))
        move=[a+b*s for a,b in zip(move,wave.get('move',[0,0,0]))]
        turn=[a+b*s for a,b in zip(turn,wave.get('rotate',[0,0,0]))]
    return move,turn,scale


def box(lobes):
    return scenes.around([([c-r for c,r in zip(l['center'],l['radius'])],[c+r for c,r in zip(l['center'],l['radius'])]) for l in lobes])


def center(lobes):
    b=box(lobes)
    return [(x+y)/2 for x,y in zip(b['min'],b['max'])]


def turned(point,pivot,move,turn,scale):
    q=[(x-c)*s for x,c,s in zip(point,pivot,scale)]
    return [sum(m*x for m,x in zip(row,q))+c+d for row,c,d in zip(rotation(turn),pivot,move)]


class Motion:
    """Checks tracks against a scene once, then gives the scene and volumes at any time."""
    def __init__(self,src,volumes,tracks):
        self.src,self.volumes,self.tracks=src,volumes,[]
        nodes={x[1]:x for x in scenes.parse(src)[2:] if x[0] in ('object','instance','group')}
        self.camera={x[0]:x[1:] for x in next(x for x in scenes.parse(src)[2:] if x[0]=='camera')[1:]}
        self.places={n:{x[0]:[float(v) for v in x[1:]] for x in node[2:] if isinstance(x,list) and x[0] in ('offset','rotate','scale')}
                     for n,node in nodes.items()}
        names={v['name']:v for v in volumes['volumes']} if volumes else {}
        self.shaders=scenes.volume_shaders() if volumes else {}
        for track in tracks:
            if 'keys' not in track and 'wave' not in track:raise ValueError('a track needs keys or wave')
            keys=track.get('keys',[])
            if any(b['t']<=a['t'] for a,b in zip(keys,keys[1:])):raise ValueError('key times must increase')
            fields={f for k in keys for f in k}-{'t','ease'}
            if 'wave' in track and track['wave'].get('end',math.inf)<=track['wave'].get('start',0):raise ValueError('wave end must be after start')
            if 'camera' in track['targets'] and 'camera' not in nodes:
                if len(track['targets'])>1 or 'wave' in track or not fields<={'from','at','fov'}:
                    raise ValueError('camera needs its own track with from, at and fov keys')
                self.tracks.append((track,'camera',None));continue
            if fields&{'from','at','fov'}:raise ValueError('from, at and fov are for camera')
            rest=[];items=[]
            for target in track['targets']:
                volume,_,index=target.partition('#')
                if target in names and target in nodes:raise ValueError(f'{target} is both a volume and an object; rename one')
                if target in nodes:items.append(('node',target,None))
                elif target in names:items.append(('volume',target,None));rest+=names[target]['lobes']
                elif volume in names and index.isdecimal() and int(index)<len(names[volume]['lobes']):
                    items.append(('lobe',volume,int(index)));rest.append(names[volume]['lobes'][int(index)])
                else:raise ValueError(f'unknown target {target}; choose from '+', '.join([*names,*nodes,'camera']))
            kinds={k for k,_,_ in items}
            if fields&{'tint','params'} and kinds!={'volume'}:raise ValueError('tint and params are for whole volumes')
            if 'node' in kinds and any(len(set(k.get('scale',[1])))>1 for k in keys):raise ValueError('objects scale evenly: give three equal numbers')
            if any(min(k.get('scale',[1]))<=0 for k in keys):raise ValueError('scale must be positive')
            params={p for k in keys for p in k.get('params',{})}
            for p in params:
                for _,n,_ in items:
                    kind=self.shaders[names[n]['dr_volume']['shader'].lower().replace('-','_')]['params'].get(p.lower())
                    if kind not in ('f','p','c') or any(isinstance(k['params'][p],list)!=(kind!='f') for k in keys if p in k.get('params',{})):
                        raise ValueError(f'{n}: wrong parameter {p[:40]}')
                for k in keys:
                    v=k.get('params',{}).get(p,0)
                    scenes.validate(v,VEC if isinstance(v,list) else number(-100000,100000))
            # The pivot relative to the targets' center, so that it follows them when earlier tracks move them.
            pivot=[p-c for p,c in zip(track['pivot'],center(rest))] if rest and 'pivot' in track else [0,0,0]
            self.tracks.append((track,items,pivot))

    def at(self,t):
        volumes=copy.deepcopy(self.volumes)
        names={v['name']:v for v in volumes['volumes']} if volumes else {}
        changes=[];places={}
        moved=set()
        for track,items,pivot in self.tracks:
            keys=track.get('keys',[])
            if items=='camera':
                for f in ('from','at','fov'):
                    value=blend(keys,f,t)
                    if value is not None:changes.append(dict(target='camera',field=f,values=value if f!='fov' else [value]))
                continue
            move,turn,scale=pose(track,t)
            rest=[l for kind,n,i in items if kind!='node' for l in (names[n]['lobes'] if kind=='volume' else [names[n]['lobes'][i]])]
            if rest:pivot=[p+c for p,c in zip(pivot,center(rest))]
            for kind,name,index in items:
                if kind=='node':
                    p=places.setdefault(name,copy.deepcopy(self.places[name]))
                    p['offset']=[a+b for a,b in zip(p.get('offset',[0,0,0]),move)]
                    p['rotate']=[a+b for a,b in zip(p.get('rotate',[0,0,0]),turn)]
                    p['scale']=[p.get('scale',[1])[0]*scale[0]]
                    continue
                v=names[name];moved.add(name)
                for l in v['lobes'] if kind=='volume' else [v['lobes'][index]]:
                    l['center']=turned(l['center'],pivot,move,turn,scale)
                    l['radius']=[r*s for r,s in zip(l['radius'],scale)]
                if kind=='lobe':continue
                config=v['dr_volume'];params=config.setdefault('params',{})
                declared=self.shaders[config['shader'].lower().replace('-','_')]['params']
                key=lambda want:next((k for k in params if k.lower()==want),want)
                if 'origin' in declared:   # the source of smoke and fire goes with its lobes
                    params[key('origin')]=turned(params.get(key('origin'),[0,0,0]),pivot,move,turn,scale)
                elif 'scale' in declared:  # the cloud pattern goes with the cloud
                    size=params.get(key('scale'),1)
                    params[key('phase')]=[a+b*size for a,b in zip(params.get(key('phase'),[0,0,0]),move)]
                tint=blend(keys,'tint',t)
                if tint is not None:config['tint']=tint
                for p in {p for k in keys for p in k.get('params',{})}:
                    params[key(p.lower())]=blend(keys,p,t,lambda k,f:k.get('params',{}).get(f))
        for name in moved:
            # Keep the room that the bounds had around the lobes, so the sampling grid stays steady.
            v=names[name];old=next(x for x in self.volumes['volumes'] if x['name']==name)
            was,now=box(old['lobes']),box(v['lobes'])
            v['bounds']=dict(min=[n+b-w-1e-6 for n,b,w in zip(now['min'],old['bounds']['min'],was['min'])],
                             max=[n+b-w+1e-6 for n,b,w in zip(now['max'],old['bounds']['max'],was['max'])])
        for name,p in places.items():changes+=[dict(target=name,field=f,values=v) for f,v in p.items()]
        src=self.src
        for i in range(0,len(changes),40):src=scenes.patch(src,changes[i:i+40])
        return src,volumes


# Storage: one folder per animation, with a scene and volume file per frame.

def import_root():
    path=os.environ.get('ALAYA_IMPORT')
    return Path(path).expanduser().resolve() if path else None


def inside(root,path):
    """A regular file that is really under root, whatever links say."""
    real=path.resolve()
    return real.is_file() and real.is_relative_to(root)


def importable():
    root=import_root()
    if not root or not root.is_dir():return []
    return sorted(p.name for p in root.iterdir() if re.fullmatch(FOLDER['pattern'],p.name) and inside(root,p/'data/Scene.alaya') and (p/'data/frames').is_dir())


def load_folder(name):
    """Scene, meshes, frames and defaults of a prepared folder. Nothing in it is ever run."""
    root=import_root()
    if not root:raise ValueError('this server has no import folder (ALAYA_IMPORT)')
    if name not in importable():raise ValueError('unknown folder; available: '+(', '.join(importable()) or 'none'))
    data=root/name/'data'
    def text(path,limit):
        if not inside(root,path):raise ValueError(f'{path.name} is not a file inside the folder')
        if path.stat().st_size>limit:raise ValueError(f'{path.name} is too large')
        return path.read_text()
    src=text(data/'Scene.alaya',65536)
    assets={p.name:text(p,12000000) for p in sorted(data.glob('*.obj'))}
    files=sorted(p for p in (data/'frames').iterdir() if re.fullmatch(r'\d{4}\.json',p.name))
    if not 1<=len(files)<=MAX_FRAMES:raise ValueError(f'expected 1-{MAX_FRAMES} frames')
    if [p.stem for p in files]!=[f'{i:04d}' for i in range(len(files))]:raise ValueError('frames must be numbered 0000.json, 0001.json, ... without gaps')
    info={}
    if (data/'Animation.json').exists():
        info=json.loads(text(data/'Animation.json',4096))
        scenes.validate(info,record(fps=integer(1,60),**SIZE))
    return src,assets,[json.loads(text(p,262144)) for p in files],info


VOLUMES=next(t for t in scenes.TOOLS if t['name']=='alaya_scene_volumes')['inputSchema']['properties']
VOLUMES=record(['volumes'],**{k:v for k,v in VOLUMES.items() if k not in ('id','remove')})


def create(args):
    if not args:
        return result(folders=importable(),next='call again with one folder, or with id, seconds and tracks')
    settings={}
    if 'folder' in args:
        if set(args)&{'id','seconds','tracks'}:raise ValueError('choose folder, or id with seconds and tracks')
        src,assets,frames,info=load_folder(args['folder'])
        fps=args.get('fps',info.pop('fps',24));settings=info
        meta=dict(folder=args['folder'],run_time=False)
    else:
        if 'scene_at' in args:raise ValueError('scene_at needs folder')
        if not {'id','seconds','tracks'}<=args.keys():raise ValueError('give folder, or id with seconds and tracks')
        src,assets=scenes.read(args['id'])
        fps=args.get('fps',24);count=max(1,round(args['seconds']*fps))
        if count>MAX_FRAMES:raise ValueError(f'at most {MAX_FRAMES} frames')
        frames=range(count)
        meta=dict(scene=args['id'],tracks=args['tracks'],run_time=True)
    id=secrets.token_hex(8)
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        p=Path(tmp)
        scenes.project(dict(source=src,assets=assets),p,'open')
        graph=scenes.checked(src,p)
        (p/'Base.alaya').write_text(src)
        motion=None if 'folder' in args else Motion(src,scenes.volumes_of(args['id']),args['tracks'])
        for i,data in enumerate(frames):
            try:
                if motion:
                    now,data=motion.at(i/fps)
                    if now!=src:(p/f'{i:04d}.alaya').write_text(now)
                    if data:
                        from cloud_render import multi_volume_source
                        multi_volume_source(data)
                else:
                    scenes.validate(data,VOLUMES)
                    data=scenes.volume_settings(data,graph)
            except (ValueError,KeyError,TypeError) as exc:raise ValueError(f'frame {i} ({i/fps:.2f} s): {exc}')
            if data:(p/f'{i:04d}.json').write_text(json.dumps(data))
        meta.update(frames=len(frames),fps=fps,settings=settings,warnings=scenes.ignored(graph) if data else [])
        (p/'Animation.json').write_text(json.dumps(meta))
        for mesh in p.glob('*.obj'):mesh.chmod(0o600)
        p.rename(STORE/id)
    extra={}
    if 'scene_at' in args:
        i=round(args['scene_at']*fps)
        if i>=len(frames):raise ValueError('scene_at is after the end')
        extra['scene']=json.loads(scenes.save(src,assets,volumes=json.loads((STORE/id/f'{i:04d}.json').read_text()))[0]['text'])['id']
    return result(animation=id,frames=len(frames),fps=fps,seconds=round(len(frames)/fps,3),**extra,
                  **({'settings':settings} if settings else {}),warnings=meta['warnings'])


def animation(id):
    path=STORE/id/'Animation.json'
    if not path.is_file():raise ValueError('unknown animation ID')
    return STORE/id,json.loads(path.read_text())


# Rendering

def draw(folder,meta,i,settings,work,target):
    """Render one frame exactly as alaya_scene_render does."""
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        p=Path(tmp)
        own=folder/f'{i:04d}.alaya'
        shutil.copyfile(own if own.is_file() else folder/'Base.alaya',p/'Scene.alaya')
        if (folder/f'{i:04d}.json').is_file():shutil.copyfile(folder/f'{i:04d}.json',p/'Volume.json')
        for mesh in folder.glob('*.obj'):shutil.copyfile(mesh,p/mesh.name)
        args=dict(settings,time=i/meta['fps'] if meta['run_time'] else 0)
        scenes.process([sys.executable,'scene_tools.py',str(p.relative_to(STORE))],json.dumps(args),900)
        (p/'frame.png').replace(target)


def ffmpeg(*args):
    done=subprocess.run(['ffmpeg','-v','error','-y',*map(str,args)],stdin=subprocess.DEVNULL,capture_output=True,text=True)
    if done.returncode:raise RuntimeError('ffmpeg: '+done.stderr[-400:])


def sheet(pictures,target,width=None):
    """Pictures side by side, four to a row."""
    scale=f',scale={width}:-2' if width else ''
    # The tile filter needs a full last row to be drawn, and pads it by itself.
    ffmpeg(*(x for p in pictures for x in ('-i',p)),'-filter_complex',
           ''.join(f'[{i}]' for i in range(len(pictures)))+f'concat=n={len(pictures)}:v=1:a=0{scale},tile={min(4,len(pictures))}x{-(-len(pictures)//4)}',
           '-frames:v',1,target)


def image(path):
    return [dict(type='image',mimeType='image/png',data=base64.b64encode(path.read_bytes()).decode())]


def workers():
    return max(1,min(8,(os.cpu_count() or 1)//4))


def preview(id,args):
    folder,meta=animation(id)
    frames=[round(t*meta['fps']) for t in args['preview']]
    last=(meta['frames']-1)/meta['fps']
    if max(frames)>=meta['frames']:raise ValueError(f'the last moment is {last:.2f} s')
    settings=dict(dict(height=240,spp=4),**{k:args[k] for k in SIZE if k in args})
    if settings['height']>480:raise ValueError('preview height is at most 480')
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        out=[Path(tmp)/f'{n}.png' for n in range(len(frames))]
        with ThreadPoolExecutor(workers()) as pool:
            list(pool.map(lambda f,o:draw(folder,meta,f,settings,tmp,o),frames,out))
        target=folder/'preview.png'
        sheet(out,target)
    return result(animation=id,seconds=[round(f/meta['fps'],3) for f in frames],order='left to right, then down',png=str(target))+image(target)


def renderer():
    """Changes when the renderer does, so that frames of two versions never mix."""
    h=hashlib.sha256()
    for p in sorted([*ROOT.glob('*.hpp'),*ROOT.glob('*.h'),*ROOT.glob('*.cpp'),*(ROOT/n for n in ('cloud_render.py','graph.py','sdf_render.py'))]):h.update(p.read_bytes())
    return h.hexdigest()


def locked():
    """Id of the job that is rendering now, if any. The runner holds the lock for as long as it lives."""
    if not LOCK.exists():return None
    with open(LOCK) as f:
        try:fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB)
        except BlockingIOError:return f.read().strip()
    return None


def state_of(job):
    path=STORE/job/'Job.json'
    if not path.is_file():raise ValueError('unknown job ID')
    info=json.loads(path.read_text())
    if info['state']=='rendering' and locked()!=job:
        info=json.loads(path.read_text())   # it may have finished just now
        if info['state']=='rendering':info['state']='stopped'
    return info


def write(path,data):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data));temp.replace(path)


def start(id,args):
    folder,meta=animation(id)
    settings={**dict(height=480,spp=8),**meta['settings'],**{k:args[k] for k in SIZE if k in args}}
    job=hashlib.sha256(json.dumps([id,settings,renderer()],sort_keys=True).encode()).hexdigest()[:16]
    if (STORE/job/'Job.json').is_file() and state_of(job)['state'] in ('rendering','done'):return report(job)
    if not shutil.which('ffmpeg'):raise ValueError('ffmpeg is not installed on this host')
    with open(LOCK,'a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError(f'job {locked()} is still rendering; wait for it, or cancel it with alaya_animation_status')
        lock.truncate(0);lock.write(job);lock.flush()
        out=STORE/job;out.mkdir(mode=0o700,exist_ok=True)
        (out/'cancel').unlink(missing_ok=True)
        done=len(list(out.glob('[0-9]*.png')))
        write(out/'Job.json',dict(job=job,animation=id,state='rendering',frames=meta['frames'],settings=settings,started=time.time(),kept=done))
        # The child inherits the lock, and the system drops it however the child ends.
        with open(out/'log.txt','w') as log:
            subprocess.Popen([sys.executable,'animation_tools.py',job],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=log,stderr=log,
                             pass_fds=[lock.fileno()],start_new_session=True)
    return report(job)


def export(video,job,name):
    """Copy the result to the host's export folder, without replacing anything."""
    folder=os.environ.get('ALAYA_EXPORT')
    if not folder:return {}
    folder=Path(folder).expanduser()
    if not folder.is_dir():return dict(warning=f'export folder {folder} is not available; the MP4 is only at its own path')
    stem=re.sub(r'[^\w-]+','-',name).strip('-') or 'animation'
    for n in range(100):
        target=folder/f"{stem}_{job[:8]}{f'-{n}' if n else ''}.mp4"
        try:
            with open(target,'xb') as f,open(video,'rb') as g:shutil.copyfileobj(g,f)
            return dict(exported=str(target))
        except FileExistsError:continue
        except OSError as exc:return dict(warning=f'could not copy to {folder}: {exc.strerror}')
    return dict(warning='could not find a free name in the export folder')


def run(job):
    """The background process: render what is missing, then encode."""
    out=STORE/job;path=out/'Job.json';info=json.loads(path.read_text())
    os.nice(10)
    try:
        folder,meta=animation(info['animation'])
        shutil.rmtree(out/'work',ignore_errors=True);(out/'work').mkdir()
        failed=[]
        def one(i):
            target=out/f'{i:04d}.png'
            if failed or target.is_file() or (out/'cancel').exists():return
            try:draw(folder,meta,i,info['settings'],out/'work',target)
            except Exception as exc:failed.append(f'frame {i}: {exc}')
        with ThreadPoolExecutor(workers()) as pool:list(pool.map(one,range(meta['frames'])))
        shutil.rmtree(out/'work')
        if failed:raise RuntimeError(failed[0])
        if (out/'cancel').exists():info['state']='cancelled'
        else:
            ffmpeg('-framerate',meta['fps'],'-i',out/'%04d.png','-vf','pad=ceil(iw/2)*2:ceil(ih/2)*2','-c:v','libx264','-crf',16,'-preset','slow',
                   '-pix_fmt','yuv420p','-movflags','+faststart',out/'Animation.mp4')
            n=min(8,meta['frames'])
            sheet([out/f'{round(k*(meta["frames"]-1)/max(1,n-1)):04d}.png' for k in range(n)],out/'sheet.png',320)
            info.update(state='done',mp4=str(out/'Animation.mp4'),**export(out/'Animation.mp4',job,meta.get('folder','animation')))
    except Exception as exc:info.update(state='failed',error=str(exc)[-600:])
    info['seconds']=round(time.time()-info['started'],1)
    write(path,info)


def report(job):
    info=state_of(job);out=STORE/job
    done=len(list(out.glob('[0-9]*.png')))
    data={k:info[k] for k in ('job','animation','state','settings','seconds','mp4','exported','warning','error') if k in info}
    data['progress']=f"{done}/{info['frames']} frames"
    if info['state']=='rendering':
        if (out/'cancel').exists():data['state']='cancelling'
        elif done>info['kept']:
            data['seconds_left']=round((time.time()-info['started'])/(done-info['kept'])*(info['frames']-done))
    if info['state'] in ('stopped','cancelled'):data['next']='call alaya_animation_render with the same settings to continue'
    return result(**data)+(image(out/'sheet.png') if info['state']=='done' else [])


def status(args):
    if 'job' not in args:
        if 'cancel' in args:raise ValueError('cancel needs job')
        jobs=sorted(STORE.glob('*/Job.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:10]
        return result(jobs=[dict(job=p.parent.name,state=state_of(p.parent.name)['state']) for p in jobs])
    if args.get('cancel') and state_of(args['job'])['state']=='rendering':(STORE/args['job']/'cancel').touch()
    return report(args['job'])


def call(name,args):
    scenes.validate(args,next(t for t in TOOLS if t['name']==name)['inputSchema'])
    STORE.mkdir(mode=0o700,parents=True,exist_ok=True)
    if name=='alaya_animation_create':return create(args)
    if name=='alaya_animation_status':return status(args)
    return preview(args['animation'],args) if 'preview' in args else start(args['animation'],args)


if __name__=='__main__':run(sys.argv[1])
