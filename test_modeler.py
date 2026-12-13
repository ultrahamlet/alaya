"""Socket-free round trip through the Alaya Modeler backend and UI handlers."""
from modeler_server import SQM,project,Path,TemporaryDirectory,io,zipfile,json
from scene_ir import read_scene
import subprocess

data={'source':Path('examples/Fusion.alaya').read_text()}
with TemporaryDirectory(dir='build') as d:
    folder=Path(d)
    result=json.loads(project(data,folder,'open')[1])
    fallback='data:text/javascript,export%20const%20serializePretty%3Dnull'
    for serializer in [fallback]+([SQM.as_uri()] if SQM.is_file() else []):
        result['serializer']=serializer
        changed=json.loads(subprocess.check_output(['node','modeler/test.mjs'],input=json.dumps(result).encode()))
        archive=project(changed,folder,'save')[1]
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            assert set(z.namelist())=={'Scene.alaya','plinth.obj'}
            assert b'-2.25' in z.read('plinth.obj')
            z.extractall(folder)
        graph=read_scene(folder/'Scene.alaya')
        assert len(graph.nodes)==6
        assert graph.nodes['flow'][1][-1].balls[0][-1]==4
        assert graph.nodes['orbit'][1][-1][0].params[0][1]==(2.6,)
    for action in ('preview','render'):
        changed['source']=changed['source'].replace('(height 960)','(height 128)').replace('(spp 96)','(spp 2)')
        mime,png=project(changed,folder,action)
        assert mime=='image/png' and png.startswith(b'\x89PNG')
        assert int.from_bytes(png[20:24],'big')==(448 if action=='preview' else 128)
    for bad in ['../other.obj','/tmp/out.obj','absent.obj']:
        try: project({'source':data['source'].replace('plinth.obj',bad)},folder,'open')
        except ValueError: continue
        raise AssertionError(bad)
    print('PASS edit OBJ/SDF/Blob, create, undo/redo, ZIP, reload, preview, render, path checks')
