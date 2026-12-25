"""Strict parity tests. Default exercises device functions on the host."""
import sys
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from accelerator import check_cuda
from scene_ir import read_scene, Render
from sdf_render import output

backend=sys.argv[1] if len(sys.argv)>1 else 'reference'
if backend not in ('metal','cuda','optix','reference'):
    raise SystemExit('python3 test_phase5.py [reference|metal|cuda|optix]')
with patch('accelerator.subprocess.check_output',return_value='1497\n'):
    try: check_cuda()
    except RuntimeError as e: assert '3072' in str(e)
    else: raise AssertionError('low VRAM not blocked')
if backend in ('cuda','optix'):check_cuda()
for name in ['Fusion','Studio','Radio','Hybrid','Implicit']:
    scene=read_scene(Path('examples',('Hybrid' if name=='Implicit' else name)+'.alaya'))
    if name=='Implicit':
        scene=replace(scene,mesh=None)
    if name=='Hybrid' and not scene.mesh.is_file():
        print('SKIP Hybrid: build/tower.obj absent')
        continue
    scene=replace(scene,render=Render(144,5,2))
    def pixels(mode):
        out=Path('build',f'{name}-{mode}.ppm')
        actual=output(scene,out,backend=mode,strict=True)
        assert actual==mode
        raw=out.read_bytes().split(b'\n',3)[-1]
        assert len(raw)==108*144*3 and max(raw)>min(raw)
        return raw
    a,b=pixels('cpu'),pixels(backend)
    mae=sum(abs(x-y) for x,y in zip(a,b))/len(a)
    print(f'{name} CPU vs {backend} MAE {mae:.6f} / 255',flush=True)
    assert mae < (1 if backend=='reference' else 6)
