"""End-to-end MCP stdio test, including a real Sculta WASM evaluation."""
import base64,json,subprocess,sys,zipfile
from pathlib import Path
from scene_ir import parse
from graph import read_graph

def run():
    p=subprocess.Popen([sys.executable,'server.py'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    def rpc(method,**params):
        print(json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params)),file=p.stdin,flush=True)
        return json.loads(p.stdout.readline())['result']
    def tool(key,bad=False,**params):
        r=rpc('tools/call',name='alaya_'+key,arguments=params)
        assert bool(r.get('isError'))==bad,str(r)[:400]
        if bad:return
        info=json.loads(r['content'][0]['text'])
        if key=='scene_render':
            assert base64.b64decode(r['content'][1]['data'])==Path(info['png']).read_bytes()
            print(info,flush=True)
        return info
    try:
        print(rpc('initialize',protocolVersion='2025-06-18')['serverInfo'])
        assert len(rpc('tools/list')['tools'])==10
        tool('scene_read',bad=True,id='../etc/passwd')
        tool('scene_create',bad=True,source=Path('examples/Radio.alaya').read_text().replace('radio-cone.obj','../bad.obj'))
        src=Path('examples/Fusion.alaya').read_text()
        blob=tool('scene_create',source=src)['id']
        assert tool('scene_read',id=blob)['source']==src
        initial=tool('scene_create',template='Radio')['id']
        before=tool('scene_read',id=initial)['source']
        height,spp=(640,48) if '--demo' in sys.argv else (128,3)
        a=tool('scene_render',id=initial,height=height,spp=spp)
        modified=tool('scene_edit',id=initial,changes=[
            dict(target='enamel',field='color',values=[.87,.73,.49]),
            dict(target='camera',field='from',values=[-6,11,5.5]),
            dict(target='brass',field='roughness',values=[.31])
        ])['id']
        tool('scene_edit',bad=True,id=modified,changes=[dict(target='camera',field='fov',values=[200])])
        tool('scene_render',bad=True,id=modified,backend='command')
        part=tool('solid',id=modified,name='badge',material='brass',
            code='part = box(0.78,0.07,0.22) | bevel(vertical,0.025,segs=3)')['id']
        final=tool('scene_edit',id=part,changes=[dict(target='badge',field='offset',values=[-1.26,1.03,2.97])])['id']
        b=tool('scene_render',id=final,height=height,spp=spp,compare=a['render_id'])
        assert b['mae']>1 and b['backend']=='cpu'
        assert tool('scene_read',id=initial)['source']==before
        assert tool('scene_read',id=final)['parent']==part
        out=tool('scene_export',id=final)
        with zipfile.ZipFile(out['zip']) as z:
            g=read_graph(parse(z.read('Scene.alaya').decode()),Path('Scene.alaya'))
            assert len(list(g.flatten()))==13
            assert any(n.startswith('part-') for n in z.namelist())
        print('PASS scene revisions, Sculta, PNG and ZIP',out,flush=True)
    finally:
        p.stdin.close()
        p.wait(timeout=5)

if __name__=='__main__':run()
