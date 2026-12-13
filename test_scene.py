"""Run from Alaya-Mac with python3 test_scene.py. No SQM installation required."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from scene_ir import from_ssq, read_scene, write_scene, Render
from sdf_render import output

with TemporaryDirectory(dir='build') as tmp:
    base=Path(tmp)
    ssq=base/'source.ssq'
    ssq.write_text('''(scene ; selected object only
    (object "other" (sdf (plane)))
    (object "球" (sdf (translate (t 0 0 0)
      (smooth-union (k 0.4) (sphere (radius 3))
          (sphere (center 3 0 0) (radius 2)))))))''')
    original=from_ssq(ssq,'球',render=Render(96,2,1))
    path=base/'scene.alaya'
    write_scene(original,path)
    ssq.unlink()
    loaded=read_scene(path)
    assert loaded==original
    output(original,base/'a.png')
    output(loaded,base/'b.png')
    assert (base/'a.png').read_bytes()==(base/'b.png').read_bytes()
    hybrid=read_scene(Path('examples/Hybrid.alaya'))
    write_scene(hybrid,path)
    assert read_scene(path)==hybrid
    escaped=replace(original,name='a "quoted" ; name')
    write_scene(escaped,path)
    assert read_scene(path)==escaped
    text=path.read_text()
    for bad in [text+'(',text.replace('version 0.1','version 2'),
                text.replace('(sun 42)','(sun 1)(sun 2)'),
                text.replace('(sun 42)','(unknown 42)'),
                text.replace('(scale 1)','(scale 0)')]:
        path.write_text(bad)
        try:
            read_scene(path)
        except ValueError:
            continue
        raise AssertionError('invalid scene accepted')
    print('PASS SSQ import, IR, PNG identity, mesh relocation, escaping, invalid inputs')
