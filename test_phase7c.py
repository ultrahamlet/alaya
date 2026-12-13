"""Strict packed octree parity tests. A device error must never become a CPU pass."""
import struct
import sys
import tempfile
from pathlib import Path
from dataclasses import replace
from scene_ir import read_scene,Render
from sdf_render import output

def compare(source,backend):
    scene=replace(read_scene(source),render=Render(144,4,2))
    def pixels(mode):
        path=Path('build',f'{source.stem}-{mode}.ppm')
        actual=output(scene,path,mode,True)
        assert actual==mode
        data=path.read_bytes().split(b'\n',3)[3]
        assert len(data)==108*144*3 and max(data)>min(data)
        return data
    a,b=pixels('cpu'),pixels(backend)
    mae=sum(abs(x-y) for x,y in zip(a,b))/len(a)
    print(source.stem,'CPU vs',backend,'MAE',round(mae,6),'/ 255',flush=True)
    assert mae<(1 if backend=='reference' else 6)

def main():
    backend=sys.argv[1] if len(sys.argv)>1 else 'reference'
    if backend not in ('metal','cuda','reference'):raise SystemExit('expected metal, cuda or reference')
    src=Path('examples/Bulk50k.alaya')
    compare(src,backend)
    with tempfile.TemporaryDirectory(dir='build') as tmp:
        folder=Path(tmp)
        (folder/'a.f32').write_bytes(struct.pack('<9f',0,0,0,1.65,.44,.55,10,32,21))
        (folder/'b.f32').write_bytes(struct.pack('<10f',0,0,0,1.5,4,.1,.4,0,.7,-3))
        # Inline fields precede file-backed fields in the host tree root table.
        mixed=folder/'MixedFields.alaya'
        mixed.write_text(src.read_text().split(' (object "wave"')[0]+'''
 (object "rot" (material "aqua")(offset 0 0 1.4)(blob-bulk (file "a.f32")(format xyzs3r3)(weight 4)))
 (object "inline" (material "gold")(offset 0 0 3)
   (blob (iso 1.3)(ball (pos 0 0 0)(scale 1.8 1 1)(weight 3)(super 4 2 2))))
 (object "signed" (material "aqua")(offset 0 0 4.6)(blob-bulk (file "b.f32")(format xyzsw)))
 (instance "duplicate" (source "rot")(offset 1.7 0 3)(rotate 0 90 0)(scale .6)))''')
        compare(mixed,backend)

if __name__=='__main__':main()
