"""Renders the frames of film.py: python3 examples/orangutan/render_film.py FOLDER [HEIGHT SPP FIRST EVERY]   (OptiX backend)
The scene is compiled once; then the same program runs on the geometry of every frame. Finished pictures are kept."""
import os, re, shutil, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; ROOT = HERE.parents[1]; OUT = Path(sys.argv[1]).resolve()
HEIGHT, SPP, FIRST, EVERY = [int(a) for a in sys.argv[2:6]]+[1200, 64, 0, 1][len(sys.argv)-2:]
sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
CAMERA = '1.5 -12.2 2.9 .20 -.3 2.04 26.5 .04 11.2'; EXPOSURE = -.32
geo = OUT/'geo'; live = OUT/'live'; pic = OUT/f'pic{HEIGHT}'; pic.mkdir(parents=True, exist_ok=True)
def show(n):
    live.unlink(missing_ok=True); live.symlink_to(geo/f'{n:04d}')
frames = sorted(int(p.name) for p in geo.iterdir())[FIRST::EVERY]; show(frames[0])
text = (HERE/'Orangutan.alaya').read_text(); text = re.sub(r'\(render .*\n', f'(render (height {HEIGHT}) (spp {SPP}) (depth 12) (aspect 1.2) (clamp 8))\n', text)
text = re.sub(r'\(auto [\d.]+\)', f'(exposure {EXPOSURE})', text); scene = OUT/'film.alaya'
scene.write_text(re.sub(r'\(file "', '(file "live/', re.sub(r'\(mesh "', '(mesh "live/', text)))
import accelerator, sdf_render
from grade import develop
from run import png
from scene_ir import read_scene
kept = {}; real = subprocess.run
def catch(cmd, **k):
    if Path(str(cmd[0])).name != 'render': return real(cmd, **k)
    here = OUT/'program'; shutil.rmtree(here, ignore_errors=True); shutil.copytree(Path(cmd[0]).parent, here); old = str(Path(cmd[0]).parent)
    kept.update(cmd=[str(c).replace(old, str(here)) for c in cmd]); raise RuntimeError('compiled')
subprocess.run = catch
os.environ['BACKEND'] = 'optix'; graph = read_scene(scene)
try: sdf_render.output(graph, OUT/'x.pfm', 'optix', True)
except RuntimeError as e:
    if str(e) != 'compiled': raise
subprocess.run = real; dummy = OUT/'exists'; dummy.write_text(''); print(' '.join(kept['cmd']), flush=True)
begin = time.time()
for n in frames:
    out = pic/f'{n:04d}.png'
    if out.exists(): continue
    pfm = OUT/f'now{HEIGHT}.pfm'; pfm.unlink(missing_ok=True)
    (OUT/'list.txt').write_text(f'{CAMERA} {dummy}\n'*n+f'{CAMERA} {pfm}\n')           # the skipped lines give every frame its own noise
    now = [re.sub(r'/geo/\d{4}/', f'/geo/{n:04d}/', c) for c in kept['cmd']]
    r = real(now, env={**os.environ, 'ALAYA_RT_FRAMES': str(OUT/'list.txt')}, capture_output=True, text=True)
    if r.returncode or not pfm.exists(): raise SystemExit(r.stderr[-2000:])
    ppm = OUT/'now.ppm'; develop(pfm, ppm, graph.grade); png(ppm, OUT/'now.png'); (OUT/'now.png').replace(out)
    print(f'{n} {time.time()-begin:.0f} s', re.findall(r'frame \d+ [\d.]+ s', r.stderr), flush=True)
