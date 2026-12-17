"""Clouds, fog, smoke and fire through the MCP tools (needs a DR volume core)."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile
os.environ['ALAYA_CPU_ONLY']='1'
import resident
import scene_tools as tools

SCENE="""(scene (version 0.3) (camera (from -4 -17 4) (at 1 10 7) (up 0 0 1) (fov 42))
 (render (height 320) (spp 4) (depth 0))
 (light "sun" (direction -.4 .7 -.6) (color 1 .8 .6) (intensity 2.6))
 (material "ground" (color .2 .22 .16) (roughness .9) (metallic 0))
 (material "brick" (color .4 .18 .12) (roughness .9) (metallic 0))
 (object "land" (material "ground") (offset 0 40 -.5) (radius 90) (sdf (box (half 60 .5 60))))
 (object "chimney" (material "brick") (offset 0 0 1.5) (radius 4) (sdf (box (half .6 1.5 .6)))))"""

def call(name,**args):
    r=resident.dispatch(json.dumps(dict(jsonrpc='2.0',id=1,method='tools/call',
        params=dict(name='alaya_'+name,arguments=args))))['result']
    return bool(r.get('isError')),r['content'][0]['text']
def ok(name,**args):
    bad,text=call(name,**args)
    assert not bad,text
    return json.loads(text)
def fails(expected,name,**args):
    bad,text=call(name,**args)
    assert bad and expected in text,(expected,text)
def render(id,**args):return ok('scene_render',id=id,height=128,spp=2,**args)

plain=ok('scene_create',source=SCENE)['id']
fails('need a scene with volumes','scene_render',id=plain,time=1)
example=tools.VOLUME_EXAMPLE

# The example given to the model, with every default filled in and kept with the scene.
made=ok('scene_volumes',id=plain,**example)
assert made['volumes']==['cloud','smoke','fire'] and made['parent']==plain and not made['warnings']
id=made['id']
stored=ok('scene_read',id=id)['volumes']
assert stored['sun']==[.4,-.7,.6] and all('bounds' in v for v in stored['volumes'])
assert 'volumes' not in ok('scene_read',id=plain)
still=render(id)
assert still['size']=='226 128' and still['backend']=='cpu',still
assert render(id,compare=still['render_id'])['mae']==0
assert render(id,time=2,compare=still['render_id'])['mae']>.1

# Each volume is visible, and fire lights the scene.
for volume in example['volumes']:
    rest=[v for v in example['volumes'] if v is not volume]
    other=ok('scene_volumes',id=id,volumes=rest)['id']
    assert render(other,compare=still['render_id'])['mae']>.1,volume['name']
dark=copy.deepcopy(example);del dark['volumes'][2]['direct_light']
assert render(ok('scene_volumes',id=id,**dark)['id'],compare=still['render_id'])['mae']>.05
haze=ok('scene_volumes',id=id,**example,god_rays=dict(density=.01),volume_bounce_samples=2,
        heat_haze=dict(bounds=dict(min=[2,-5,1],max=[6,-2,5])))['id']
assert render(haze,grid_scale=.5,compare=still['render_id'])['mae']>.1

# Edits keep the volumes, export is usable by the CLI, and remove restores the normal renderer.
edited=ok('scene_edit',id=id,changes=[dict(target='brick',field='color',values=[.1,.2,.5])])
assert edited['volumes']==made['volumes']
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile(ok('scene_export',id=edited['id'])['zip']) as z:z.extractall(tmp)
    folder=Path(tmp)
    subprocess.run(['./alaya','clouds',folder/'Scene.alaya',folder/'Volume.json',folder/'out.png','--height','64','--spp','1'],
                   check=True,capture_output=True)
    assert (folder/'out.png').read_bytes().startswith(b'\x89PNG')
removed=ok('scene_volumes',id=edited['id'],remove=True)
assert 'volumes' not in removed and render(removed['id'])['size']=='96 128'
shaded=ok('scene_edit',id=id,changes=[dict(target='brick',field='shader',expression='(shader "brick")')])
assert 'brick' in shaded['warnings'][0] and 'brick' in render(shaded['id'])['warnings'][0]

for name in tools.VOLUME_TEMPLATES:
    info=ok('scene_create',template=name)
    assert info['volumes'] and render(info['id'],grid_scale=.35)['mean_rgb'],name

def bad(expected,change):
    data=copy.deepcopy(example);change(data['volumes'][0],data)
    fails(expected,'scene_volumes',id=plain,**data)
bad('unknown volume shader',lambda v,d:v['dr_volume'].update(shader='wood'))
bad('has no parameter',lambda v,d:v['dr_volume']['params'].update({'X"':1}))
bad('takes one number',lambda v,d:v['dr_volume']['params'].update(scale=[1,1,1]))
bad('takes three numbers',lambda v,d:v['dr_volume']['params'].update(phase=1))
bad('finite number',lambda v,d:v['dr_volume']['params'].update(scale='1;'))
bad('volume names',lambda v,d:v.update(name='a"b'))
bad('unique',lambda v,d:v.update(name='fire'))
bad('fit inside',lambda v,d:v.update(bounds=dict(min=[0,0,0],max=[1,1,1])))
bad('motion',lambda v,d:v.update(motion=dict(nothing=[1,0,0])))
bad('direct_light',lambda v,d:(d['volumes'][2].pop('direct_light'),d.update(volume_bounce_samples=2)))
bad('sun direction',lambda v,d:d.update(sun=[0,0,0]))
bad('missing arguments: lobes',lambda v,d:v.pop('lobes'))
fails('give volumes','scene_volumes',id=plain)
fails('outside','scene_render',id=id,grid_scale=.1)

info=ok('status')
assert info['shaders']['volume']==['volumetriccloud','volumetricfire','volumetricfog','volumetricsmoke','volumetricsmokepuffs']
assert 'coverage' in ok('status',shader='volumetriccloud')['params']
print('PASS MCP volumes: defaults, motion, light, edit, export, templates and validation')
