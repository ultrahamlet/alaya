import http.client
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import scene_tools
from modeler.solid import evaluate

presets = Path('modeler/solid.js').read_text().split('function unpack')[0]
presets = re.findall(r"'([^']+)':'([^']+)'",presets)
assert len(presets)==9
for label,expr in presets:
    assert evaluate(dict(code='part = '+expr,input='')).startswith('# bob'),label
print('9 Bob presets')

def call(name,args):
    return json.loads(scene_tools.call(name,args)[0]['text'])

with TemporaryDirectory(dir='build') as tmp:
    scene_tools.STORE = Path(tmp).resolve()
    initial = call('alaya_scene_create',{'template':'Studio'})['id']
    first = call('alaya_solid',{'id':initial,'name':'part','code':'part = box(3,3,1)'})['id']
    edited = call('alaya_solid',{'id':first,'name':'part',
        'code':'part = load("input.obj",yup=false) | cut(cyl(.4,2))'})['id']
    _,assets = scene_tools.read(edited)
    bob = [v for v in assets.values() if '\n# bob\n' in v and 'cut(cyl' in v]
    assert len(bob)==1 and bob[0].count('\nf ')>6
    outside = scene_tools.STORE/'outside.obj'
    outside.write_text(bob[0].partition('\n')[2])
    try:
        evaluate(dict(code=f'part = load("{outside}",yup=false)',input=''))
    except ValueError as exc:
        assert 'Permission denied' in str(exc),exc
    else:
        raise AssertionError('Bob read outside the job directory')
print('MCP add and edit; filesystem boundary')

with subprocess.Popen([sys.executable,'modeler_server.py','--port','0','--no-browser'],
                      stdout=subprocess.PIPE,text=True) as server:
    try:
        url=server.stdout.readline().strip()
        port=int(url.split(':')[-1].strip('/'))
        conn=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
        for origin,status in [(None,403),(url.rstrip('/'),200)]:
            headers={'Content-Type':'application/json'}
            if origin: headers['Origin']=origin
            conn.request('POST','/solid',json.dumps({'code':'part = box(1,2,3)','input':''}),headers)
            res=conn.getresponse()
            data=res.read()
            assert res.status==status,(res.status,data)
            if origin: assert data.startswith(b'# bob')
        conn.request('GET','/app.js',headers={'Origin':url.rstrip('/')})
        res=conn.getresponse()
        assert res.status==200
        subprocess.run(['node','--input-type=module','--check'],input=res.read(),check=True)
    finally:
        server.terminate()
print('Web route, origin check, UI JavaScript')

os.environ['ALAYA_MODELER']='sculta'
assert '\nf ' in evaluate(dict(code='part = box(1,2,3) | extrude(top,.5)',input=''))
print('Sculta legacy recipe')
