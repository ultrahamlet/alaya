"""Phase 2B integration checks including scene serialization and CPU images."""
from pathlib import Path
from tempfile import TemporaryDirectory
from scene_ir import read_scene, write_scene, Render
from sdf_render import output

source=Path('examples/Studio.alaya')
g=read_scene(source)
flat=list(g.flatten())
assert len(flat)==7 and flat[2][2] is flat[1][2]
assert abs(flat[2][0].offset[0]-1.93185165)<1e-6
assert flat[2][1]=='ink' and flat[1][1]=='jade'
assert flat[-1][2]==flat[-2][2] and flat[-1][0].scale==.65
with TemporaryDirectory(dir='build') as d:
    p=Path(d)/'scene.alaya'
    write_scene(g,p)
    assert read_scene(p)==g
    text=source.read_text()
    for old,new in [('(source "core")','(source "absent")'),
                    ('(children "halo"','(children "orbit"'),
                    ('(children "halo"','(children "left"'),
                    ('(material "jade")','(material "bad")'),
                    ('(fov 34)','(fov 180)')]:
        p.write_text(text.replace(old,new))
        try: read_scene(p)
        except ValueError: continue
        raise AssertionError(new)
    def render(obj):
        obj.render=Render(96,2,1)
        target=p.with_suffix('.ppm')
        output(obj,target)
        return target.read_bytes()
    image=render(g)
    h=read_scene(source)
    h.lights.pop('rim')
    assert image!=render(h)
    h=read_scene(source)
    h.camera=(*h.camera[:3],52)
    assert image!=render(h)
    h=read_scene(source)
    h.materials['jade']=h.materials['ink']
    assert image!=render(h)
    h=read_scene(source)
    h.nodes={n:o for n,o in h.nodes.items() if n in ('base','step')}
    assert image!=render(h)
    h=read_scene(source)
    h.nodes.pop('base')
    h.nodes.pop('step')
    assert image!=render(h)
print('PASS graph round-trip, transforms, references, lighting, FOV, PBR, OBJ-only and SDF-only')
