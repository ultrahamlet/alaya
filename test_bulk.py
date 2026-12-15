"""Phase 7A: packed records versus explicit Alaya balls, using the CPU renderer."""
import struct, tempfile, subprocess
from pathlib import Path
from scene_ir import read_scene,write_scene
from graph import compile_graph
from sdf_render import output,generate,vec,num

def near(a,b,tol=1):
    """Same size and no byte further apart than tol."""
    return len(a)==len(b) and all(abs(x-y)<=tol for x,y in zip(a,b))

def main():
    with tempfile.TemporaryDirectory(dir='build') as d:
        p=Path(d)
        src=p/'scene.alaya'
        raw=p/'test bulk.f32'
        head=Path('examples/Fusion.alaya').read_text().split('  (object "pedestal"')[0]
        head=head.replace('960','96').replace('spp 96','spp 2')
        def draw(body):
            src.write_text(head+'(object "a" (material "aqua") '+body+'))')
            g=read_scene(src)
            write_scene(g,p/'copy.alaya')
            assert read_scene(p/'copy.alaya')==g
            out=p/'frame.ppm'
            output(g,out,'cpu')
            return out.read_bytes()
        ref=draw('(blob (iso 1)(ball (pos 0 0 3)(scale 2 2 2)(weight 6)))')
        for fmt,rec in [('xyzs',[2]),('xyzsw',[2,6]),('xyzs3r3',[2,2,2,0,0,0])]:
            raw.write_bytes(struct.pack('<3f'+'f'*len(rec),0,0,3,*rec))
            body=f'(blob-bulk (file "{raw.name}")(format {fmt})(weight {4 if fmt=="xyzsw" else 6})(threshold 0.42)(group 1))'
            assert draw(body)==ref,fmt
        raw.write_bytes(struct.pack('<9f',0,0,3,2,1,1,0,0,90))
        rot=draw(body)
        assert not near(rot,ref)
        # Turning (2,1,1) a quarter turn about z is an axis swap, but not bit for
        # bit: cosf of 90 degrees is about -4.4e-8, so a pixel can land on the
        # other side of a rounding step. Two bytes of 20736 move by one level.
        assert near(rot,draw('(blob (iso 1)(ball (pos 0 0 3)(scale 1 2 1)(weight 6)))'))
        # Exercise invalid inputs against the very same compiled binary.
        src.write_text(head+'(object "a" (material "aqua") '+body+'))')
        code,paths=compile_graph(read_scene(src),generate,vec,num)
        assert len(code)<4096 and paths==[raw.resolve()]
        (p/'field.inc').write_text(code)
        subprocess.run(['c++','-std=c++17','-pthread','-DALAYA_SDF','-I'+d,
                        'render.cpp','-o',p/'check'],check=True)
        for bad in [b'',b'123',struct.pack('<9f',0,0,0,-1,1,1,0,0,0),
                    struct.pack('<9f',0,float('nan'),0,1,1,1,0,0,0)]:
            raw.write_bytes(bad)
            result=subprocess.run([p/'check','-',p/'bad.ppm','64','1','0','0','0','1',
                                   '1','0','1','1',raw],capture_output=True)
            assert result.returncode and b'blob-bulk' in result.stderr,result
        print('PASS xyzs, xyzsw, xyzs3r3, rotated ellipsoid and round trips')
if __name__=='__main__':main()
