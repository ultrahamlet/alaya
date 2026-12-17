"""MCP animations: folder import, keyframes, preview, background MP4 (needs a DR volume core and ffmpeg)."""
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
os.environ['ALAYA_CPU_ONLY']='1'
box=tempfile.TemporaryDirectory()
ROOT=Path(box.name).resolve()
(ROOT/'in').mkdir();(ROOT/'export').mkdir()
os.environ['ALAYA_IMPORT']=str(ROOT/'in')
os.environ['ALAYA_EXPORT']=str(ROOT/'export')
import resident
import animation_tools as anim
import scene_tools as tools

SCENE="""(scene (version 0.3) (camera (from 0 -9 3) (at 0 0 2) (up 0 0 1) (fov 36))
 (render (height 320) (spp 4) (depth 0))
 (light "sun" (direction 0 1 -.4) (color 1 1 1) (intensity 2))
 (material "ground" (color .8 .8 .9) (roughness .9) (metallic 0))
 (object "floor" (material "ground") (radius 12) (sdf (plane (normal 0 1 0) (distance 0))))
 (object "ball" (material "ground") (offset 2 0 1) (scale 2) (radius 1) (sdf (sphere (radius .5)))))"""
def puff(name,x,tint):
    return dict(name=name,lobes=[dict(center=[x,0,2],radius=[.8,.7,.8]),dict(center=[x,0,3],radius=[.4,.4,.4])],
                dr_volume=dict(shader='volumetriccloud',tint=tint,params={'coverage':.9,'density-gain':8}))
VOLUMES=[puff('a',-1,[1,1,1]),puff('b',1,[.2,.5,1])]

def call(name,**args):
    r=resident.dispatch(json.dumps(dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name='alaya_'+name,arguments=args))))['result']
    return bool(r.get('isError')),r['content']
def ok(name,**args):
    bad,content=call(name,**args)
    assert not bad,content[0]['text']
    return json.loads(content[0]['text'])
def fails(expected,name,**args):
    bad,content=call(name,**args)
    assert bad and expected in content[0]['text'],(expected,content[0]['text'])
def wait(job,*states):
    for _ in range(600):
        info=ok('animation_status',job=job)
        if info['state'] in states:return info
        assert info['state'] in ('rendering','cancelling'),info
        time.sleep(.2)
    raise AssertionError('job did not finish')
near=lambda a,b:all(abs(x-y)<1e-5 for x,y in zip(a,b))

scene=ok('scene_volumes',id=ok('scene_create',source=SCENE)['id'],volumes=VOLUMES)['id']
src,stored=tools.read(scene)[0],tools.volumes_of(scene)

# Keyframes: the numbers first, because pictures hide small mistakes.
m=anim.Motion(src,stored,[
    dict(targets=['a'],keys=[dict(t=0,move=[0,0,0]),dict(t=1,move=[2,0,0],ease='linear'),dict(t=2,move=[0,0,4],ease='hold')]),
    dict(targets=['b'],pivot=[1,0,2],keys=[dict(t=0,rotate=[0,90,0],scale=[1,1,1],params={'density-gain':2}),dict(t=1,scale=[1,1,.5],tint=[1,0,0],params={'density-gain':4})]),
    dict(targets=['b#1'],keys=[dict(t=0,move=[0,0,1])]),
    dict(targets=['ball'],keys=[dict(t=0,move=[0,0,1],scale=[2,2,2])],wave=dict(move=[1,0,0],period=4)),
    dict(targets=['camera'],keys=[dict(t=0,fov=36),dict(t=1,fov=20,**{'from':[0,-8,3]})])])
def volume(t,n):return next(v for v in m.at(t)[1]['volumes'] if v['name']==n)
assert near(volume(.5,'a')['lobes'][0]['center'],[0,0,2]) and near(volume(.5,'a')['dr_volume']['params']['phase'],[1,0,0])
assert near(volume(1.9,'a')['lobes'][0]['center'],[1,0,2]) and near(volume(2,'a')['lobes'][0]['center'],[-1,0,6])
b=volume(1,'b')
assert near(b['lobes'][1]['center'],[1.5,0,3]) and near(b['lobes'][1]['radius'],[.4,.4,.2]),b
assert b['dr_volume']['params']['density-gain']==4 and b['dr_volume']['tint']==[1,0,0]
assert stored==tools.volumes_of(scene),'the original must not change'
# Something that shrinks while it moves stays around its own center.
w=anim.Motion(src,stored,[dict(targets=['a'],keys=[dict(t=0,move=[0,0,5])]),dict(targets=['a#0'],keys=[dict(t=0,scale=[.5,.5,.1])])]).at(0)[1]
assert near(next(v for v in w['volumes'] if v['name']=='a')['lobes'][0]['center'],[-1,0,7])
graph=anim.scenes.checked(m.at(1)[0],ROOT)
assert near(graph.nodes['ball'][1][0],[3,0,2]) and graph.nodes['ball'][1][2]==4
assert "(fov 20" in m.at(1)[0] and "(from 0.0 -8.0 3.0)" in m.at(1)[0]

made=ok('animation_create',id=scene,seconds=.5,fps=12,tracks=[
    dict(targets=['a'],keys=[dict(t=0,move=[-1,0,0]),dict(t=.4,move=[0,0,0])]),dict(targets=['ball'],wave=dict(move=[0,0,.5],period=.5))])
assert made['frames']==6
bad,content=call('animation_render',animation=made['animation'],preview=[0,.2,.4],height=64,spp=1)
assert not bad and base64.b64decode(content[1]['data']).startswith(b'\x89PNG'),content[0]
size=dict(height=64,spp=1,grid_scale=.35)
job=ok('animation_render',animation=made['animation'],**size)
assert job['state'] in ('rendering','done')
done=wait(job['job'],'done')
assert Path(done['exported']).read_bytes()==Path(done['mp4']).read_bytes() and done['progress']=='6/6 frames'
probe=subprocess.run(['ffprobe','-v','error','-count_frames','-show_entries','stream=nb_read_frames,r_frame_rate,width,height','-of','csv=p=0',done['mp4']],
                     capture_output=True,text=True,check=True).stdout
assert probe.strip()=='112,64,12/1,6',probe
frames=sorted((tools.STORE/job['job']).glob('[0-9]*.png'))
assert len({p.read_bytes() for p in frames})==6,'every frame must differ'
assert ok('animation_render',animation=made['animation'],**size)['state']=='done' and len(list((ROOT/'export').iterdir()))==1

# A scene without volumes uses the normal renderer.
plain=ok('animation_create',id=ok('scene_create',source=SCENE)['id'],seconds=.1,fps=20,tracks=[dict(targets=['ball'],keys=[dict(t=0,move=[0,0,0]),dict(t=.05,move=[0,0,1])])])
assert not call('animation_render',animation=plain['animation'],preview=[0,.05],height=64,spp=1)[0]

# A prepared folder is loaded as it is, and gives the same pixels as the scene tools.
data=ROOT/'in/My film/data';(data/'frames').mkdir(parents=True)
(data/'Scene.alaya').write_text(src)
for i in range(3):(data/f'frames/{i:04d}.json').write_text(json.dumps(m.at(i/3)[1]))
(data/'Animation.json').write_text(json.dumps(dict(fps=10,**size)))
assert ok('animation_create')['folders']==['My film']
film=ok('animation_create',folder='My film',scene_at=.1)
assert film['fps']==10 and film['settings']['height']==64
job=ok('animation_render',animation=film['animation'])['job'];done=wait(job,'done')
assert 'My-film_' in done['exported']
same=ok('scene_render',id=film['scene'],**size)
assert Path(same['png']).read_bytes()==(tools.STORE/job/'0001.png').read_bytes()

# Cancel, the busy answer, and continuing afterwards.
long=ok('animation_create',id=scene,seconds=4,fps=24,tracks=[dict(targets=['a','b'],wave=dict(move=[0,0,.2],period=2))])['animation']
job=ok('animation_render',animation=long,height=96,spp=1)['job']
fails('still rendering','animation_render',animation=film['animation'],height=80)
assert ok('animation_render',animation=long,height=96,spp=1)['job']==job
time.sleep(3)
assert ok('animation_status',job=job,cancel=True)['state'] in ('cancelling','cancelled')
stopped=wait(job,'cancelled');count=int(stopped['progress'].split('/')[0])
assert count<96 and 'mp4' not in stopped
for _ in range(50):
    if anim.locked() is None:break
    time.sleep(.1)
kept={p.name:p.stat().st_mtime_ns for p in (tools.STORE/job).glob('[0-9]*.png')}
assert ok('animation_render',animation=long,height=96,spp=1)['job']==job
# The runner dies (as when the service restarts): reported as stopped, not as rendering forever.
subprocess.run(['pkill','-KILL','-f',f'animation_tools.py {job}'],check=True)
assert wait(job,'stopped')['next']
assert all((tools.STORE/job/n).stat().st_mtime_ns==t for n,t in kept.items())
assert any(j['job']==job for j in ok('animation_status')['jobs'])

# Nothing outside the import folder can be named or linked to.
for name in ('../in','/etc','.hidden','a/b',''):assert call('animation_create',folder=name)[0],name
fails('unknown folder','animation_create',folder='nothing')
(ROOT/'secret.json').write_text((data/'frames/0000.json').read_text())
(data/'frames/0002.json').unlink();(data/'frames/0002.json').symlink_to(ROOT/'secret.json')
fails('not a file inside','animation_create',folder='My film')
(data/'frames/0002.json').unlink();(data/'frames/0003.json').write_text('{}')
fails('without gaps','animation_create',folder='My film')
(data/'frames/0003.json').rename(data/'frames/0002.json')
fails('frame 2','animation_create',folder='My film')
shutil.move(data,ROOT/'moved');(ROOT/'in/My film/data').symlink_to(ROOT/'moved')
assert ok('animation_create')['folders']==[]

def wrong(expected,*tracks):fails(expected,'animation_create',id=scene,seconds=1,tracks=list(tracks))
still=[dict(t=0,move=[0,0,0])]
wrong('unknown target',dict(targets=['c'],keys=still));wrong('unknown target',dict(targets=['a#2'],keys=still))
wrong('needs keys or wave',dict(targets=['a']));wrong('must increase',dict(targets=['a'],keys=still*2))
wrong('wrong parameter',dict(targets=['a'],keys=[dict(t=0,params={'nothing':1})]))
wrong('wrong parameter',dict(targets=['a'],keys=[dict(t=0,params={'phase':1})]))
wrong('whole volumes',dict(targets=['a#0'],keys=[dict(t=0,tint=[1,1,1])]))
wrong('evenly',dict(targets=['ball'],keys=[dict(t=0,scale=[1,2,1])]))
wrong('must be positive',dict(targets=['a'],keys=[dict(t=0,scale=[1,0,1])]))
wrong('tint must be',dict(targets=['a'],keys=[dict(t=0,tint=[2,0,0])]))
wrong('own track',dict(targets=['camera'],keys=still));wrong('are for camera',dict(targets=['a'],keys=[dict(t=0,fov=3)]))
fails('last moment','animation_render',animation=long,preview=[9])
fails('unknown animation','animation_render',animation='0'*16);fails('unknown job','animation_status',job='0'*16)
print('PASS MCP animation: keyframes, preview, MP4, folder import, cancel, resume and limits')
