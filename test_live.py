from modeler_server import project,Path,TemporaryDirectory
import subprocess,json
for name in ['Fusion','Studio']:
    with TemporaryDirectory(dir='build') as tmp:
        data=project(dict(source=Path('examples',name+'.alaya').read_text()),Path(tmp),'open')[1]
        calls=subprocess.check_output(['node','modeler/test_live.mjs'],input=data)
        Path('build',name+'GL.json').write_bytes(calls)
        print('PASS',name,len(json.loads(calls)),'draw calls, geometry and shader cache')
