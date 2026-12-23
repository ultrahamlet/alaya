"""Offline build and render driver for macOS and Linux."""
from pathlib import Path
from subprocess import run
import hashlib, os, sys, zipfile, struct, zlib
os.chdir(Path(__file__).resolve().parent)
build=Path('build')
build.mkdir(exist_ok=True)

def png(src, target):
    def chunk(tag, data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))
    with open(src,'rb') as f:
        assert f.readline()==b'P6\n'
        w,h=map(int,f.readline().split())
        assert f.readline()==b'255\n'
        pixels=f.read()
    assert len(pixels)==3*w*h
    rows=b''.join(b'\0'+pixels[i:i+w*3] for i in range(0,len(pixels),w*3))
    Path(target).write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))

def compile_cpp(name):
    run([os.getenv('CXX','c++'),'-O3','-std=c++17','-pthread',name+'.cpp','-o','build/'+name],check=True)

def kernel(curve=1):
    from kernel import build_tower, command, engine
    name = engine()
    cmd = command(name)
    if name == 'sculta' and 'SCULTA_JS' not in os.environ:
        src=Path('sculta-main.zip')
        if hashlib.sha256(src.read_bytes()).hexdigest()!='706d733aef994b6994557c154c1bbd2bda82eedc8e907d6c1137203b6fb589d4':
            raise ValueError('Sculta archive checksum mismatch')
        with zipfile.ZipFile(src) as z:
            z.extractall(build)
    print(f'Alaya modeler={name}', flush=True)
    compile_cpp('model')
    run(['build/model',str(curve)],check=True)
    build_tower(cmd)

def renderer(backend):
    if backend not in ('cpu','metal','cuda'):
        raise ValueError('backend')
    exe=build/backend
    # Every header the renderer includes, not a hand-written few: a stale
    # binary draws the previous code without saying so.
    files=['render.cpp','run.py',*sorted(map(str,Path('.').glob('*.hpp'))),*sorted(map(str,Path('.').glob('*.h')))]+{'cpu':[],'metal':['metal.mm'],'cuda':['cuda.cu']}[backend]
    if not exe.exists() or any(Path(f).stat().st_mtime>exe.stat().st_mtime for f in files):
        args=[os.getenv('CXX','c++'),'-O3','-std=c++17','-pthread','render.cpp']
        if backend=='metal':
            args+=['-DGPU','-fobjc-arc','metal.mm','-framework','Metal','-framework','Foundation']
        if backend=='cuda':
            args=['nvcc','-O3','-std=c++17','-DGPU','-arch=native','render.cpp','cuda.cu']
        run(args+['-o',str(exe)],check=True)
    return str(exe)

if __name__=='__main__':
    args=sys.argv[1:]
    mode=args[0] if args else 'cached'
    if mode=='build':
        kernel(float(os.getenv('CURVE','1')))
    elif mode not in ('cached','detail'):
        sys.exit('python3 run.py [build|cached|detail] [height spp yaw elevation targetZ span depth sun texture exposure]')
    settings=args[1:] or ('900 64 32 12 15.5 12 3 -51 1 .88' if mode=='detail' else '800 16').split()
    run([renderer(os.getenv('BACKEND','cpu')),'build/tower.obj','build/result.ppm',*settings],check=True)
    png('build/result.ppm','build/result.png')
    print((build/'result.png').resolve())
