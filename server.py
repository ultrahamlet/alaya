"""Local MCP stdio server. Only numeric controls, no arbitrary commands or paths."""
import base64, json, math, os, subprocess, sys
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
fields=dict(height=(480,64,1600),spp=(12,1,128),yaw=(24,-360,360),
            elevation=(10,-80,80),targetZ=(15.7,0,36),span=(39,1,70),
            depth=(2,0,6),sun=(-51,-360,360),texture=(1,0,1),exposure=(.88,.05,4))
def schema(key,spec):
    d,a,b=spec
    return dict(type='integer' if key in ('height','spp','depth') else 'number',default=d,minimum=a,maximum=b)
params={k:schema(k,v) for k,v in fields.items()}
params['backend']=dict(type='string',enum=['cpu','metal','cuda'],default='cpu')
def tool(name,desc,props):
    return dict(name=name,description=desc,inputSchema=dict(type='object',properties=props,additionalProperties=False))
tools=[tool('alaya_render','Render tower to PNG. Angles in degrees, span and targetZ in metres. depth controls indirect bounces.',params),
       tool('alaya_rebuild','Regenerate tower with Sculta, replacing generated mesh, and render preview. curve scales the eave lift.',dict(curve=schema('curve',(1,.4,1.4)))),
       tool('alaya_status','Report cached scene size and available build tools.',{})]
def text(s):
    return dict(type='text',text=s)
def call(name,args):
    import shutil
    props=next(t['inputSchema']['properties'] for t in tools if t['name']==name)
    if not isinstance(args,dict) or set(args)-set(props): raise ValueError('unknown arguments')
    a={k:args.get(k,p['default']) for k,p in props.items()}
    for k,v in a.items():
        p=props[k]
        if 'enum' in p:
            if v not in p['enum']: raise ValueError(k)
        elif type(v) not in (int,float) or not math.isfinite(v) or not p['minimum']<=v<=p['maximum'] or p['type']=='integer' and type(v)!=int:
            raise ValueError(k)
    if name=='alaya_status':
        return [text(json.dumps(dict(objBytes=Path('build/tower.obj').stat().st_size,node=shutil.which('node'),nvcc=shutil.which('nvcc'),platform=sys.platform)))]
    rebuild=name=='alaya_rebuild'
    env=dict(os.environ,BACKEND=a.get('backend','cpu'),CURVE=str(a.get('curve',1)))
    cmd=['build','320','4'] if rebuild else ['cached']+[str(a[k]) for k in fields]
    result=subprocess.run([sys.executable,'run.py',*cmd],env=env,capture_output=True,text=True)
    if result.returncode: raise RuntimeError(result.stderr[-1200:])
    return [text(result.stdout+result.stderr),dict(type='image',mimeType='image/png',data=base64.b64encode(Path('build/result.png').read_bytes()).decode())]
for line in sys.stdin:
    reply={'jsonrpc':'2.0','id':None}
    try:
        req=json.loads(line)
        if 'id' not in req: continue
        reply['id']=req['id']
        p=req.get('params',{})
        m=req['method']
        if m=='initialize':
            version=p.get('protocolVersion')
            if version not in ('2024-11-05','2025-03-26','2025-06-18','2025-11-25'):version='2025-06-18'
            reply['result']=dict(protocolVersion=version,capabilities={'tools':{}},serverInfo=dict(name='alaya',version='0.2.0'))
        elif m=='ping':reply['result']={}
        elif m=='tools/list':reply['result']=dict(tools=tools)
        elif m=='tools/call':
            try:reply['result']=dict(content=call(p['name'],p.get('arguments',{})))
            except Exception as exc:reply['result']=dict(isError=True,content=[text(str(exc) or 'unknown tool')])
        else:reply['error']=dict(code=-32601,message='method not found')
    except Exception as err:reply['error']=dict(code=-32600,message=str(err))
    print(json.dumps(reply),flush=True)
