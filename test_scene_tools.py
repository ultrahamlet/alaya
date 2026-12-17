"""MCP descriptions, edits and shader checks against the real host core (needs a DR core)."""
import json
import os
os.environ['ALAYA_CPU_ONLY']='1'
import resident
import scene_tools as tools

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

def edit(id,target,field,**how):
    return ok('scene_edit',id=id,changes=[dict(target=target,field=field,**how)])['id']

# The example the model is given must itself be a valid scene.
base=ok('scene_create',source=tools.EXAMPLE)['id']
first=ok('scene_render',id=base,height=96,spp=2)
assert first['size']=='144 96' and first['backend']=='cpu',first
names=ok('scene_read',id=base)['names']
assert names['group']==['pair'] and 'lamp' in names['light'] and 'glass' in names['material']

def source(id):return ok('scene_read',id=id)['source']
assert '(ior 1.3)' in source(edit(base,'glass','ior',values=[1.3]))
assert '(ior' not in source(edit(base,'glass','ior',remove=True))
assert '(aspect 2.0)' in source(edit(base,'render','aspect',values=[2]))
assert '(radius 1.5)' in source(edit(base,'ball','radius',values=[1.5]))
swapped=source(edit(base,'sun','position',values=[1,2,3]))
assert '"sun" (position 1.0 2.0 3.0)' in swapped and 'direction' not in swapped
assert '(torus' in source(edit(base,'blob','sdf',expression='(sdf (torus (major 1) (minor .2)))'))
assert '(children "ball")' in source(edit(base,'pair','children',expression='(children "ball")'))
assert '(material "glass")' in source(edit(base,'base','material',expression='(material "glass")'))
new=edit(base,'wood','shader',expression='(shader "marble")')
new=edit(new,'water','displacement',expression='(displacement (shader "waterwave") (amplitude .1) (lipschitz 6.2) (param freq 2))')
assert ok('scene_render',id=new,height=96,spp=2,compare=first['render_id'])['mae']>0

def bad_edit(expected,target,field,**how):
    fails(expected,'scene_edit',id=base,changes=[dict(target=target,field=field,**how)])
bad_edit('needs an expression','wood','shader',values=[1])
bad_edit('give one of','glass','ior')
bad_edit('give one of','glass','ior',values=[1],remove=True)
bad_edit('expression must be','wood','shader',expression='(ior 1.5)')
bad_edit('unsupported field spp; material has','wood','spp',values=[1])
bad_edit('missing field','wood','ior',remove=True)
bad_edit('missing field','camera','fov',remove=True)
bad_edit('unsupported field mesh','base','mesh',expression='(mesh "../x.obj")')

# Shader references may not name host files or carry text into generated C++.
for spec in ('(shader "/tmp/x.lisp")','(shader "../x.lisp")','(shader "x.lisp")','(shader "a/b")'):
    bad_edit('not a file','wood','shader',expression=spec)
for field in ('bump','displacement'):
    bad_edit('not a file','water',field,expression=f'({field} (shader "/tmp/x.lisp") (amplitude .1) (lipschitz 1))')
bad_edit('no numeric parameter','wood','shader',expression='(shader "wood" ("KS\\", 1, {0}}; int x; //" 1))')
bad_edit('no numeric parameter','water','bump',expression='(bump (shader "dimpled") (param "X\\"" 1))')
bad_edit('unknown shader','wood','shader',expression='(shader "nosuchshader")')
bad_edit('is a bump shader','wood','shader',expression='(shader "dimpled")')
bad_edit('takes three numbers','wood','shader',expression='(shader "wood" (light-wood 1))')
fails('not a file','scene_create',source=tools.EXAMPLE.replace('"wood" (ring','"x.lisp" (ring'))

# Status and schemas describe this host, not every host.
info=ok('status')
assert info['backends']==['cpu'] and 'wood' in info['shaders']['surface'] and 'waterwave' in info['shaders']['displacement']
assert 'ring-scale' in ok('status',shader='wood')['params']
fails('unknown shader','status',shader='nosuchshader')
assert 'bumpmap' not in info['shaders']['bump']  # image textures: the renderer cannot load it
fails('choose cpu','scene_render',id=base,backend='cuda')
print('PASS MCP descriptions, edits, shader checks and status')
