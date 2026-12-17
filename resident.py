"""Local MCP stdio server. Shared dispatcher for stdio and the resident MCP worker."""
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
params['backend']=dict(type='string',enum=['cpu'],default='cpu')
def tool(name,desc,props):
    return dict(name=name,description=desc,inputSchema=dict(type='object',properties=props,additionalProperties=False))
tools=[tool('alaya_render','Render the sample Horyuji pagoda only, to PNG. For any other scene use alaya_scene_create and alaya_scene_render. Angles in degrees, span and targetZ in metres. depth controls indirect bounces.',params),
       tool('alaya_rebuild','Regenerate the sample pagoda with Sculta, replacing generated mesh, and render preview. curve scales the eave lift.',dict(curve=schema('curve',(1,.4,1.4)))),
       tool('alaya_status','Report usable backends, render limits, DR shader names by kind and build tools. Give shader for the parameters of one shader.',
            dict(shader=dict(type='string',minLength=1,maxLength=80)))]
import animation_tools, scene_tools
tools.extend(scene_tools.TOOLS+animation_tools.TOOLS)
def text(s):
    return dict(type='text',text=s)
def call(name,args):
    import shutil
    if any(t["name"]==name for t in scene_tools.TOOLS):return scene_tools.call(name,args)
    if any(t["name"]==name for t in animation_tools.TOOLS):return animation_tools.call(name,args)
    schema_=next(t['inputSchema'] for t in tools if t['name']==name)
    props=schema_['properties']
    if name=='alaya_status':
        scene_tools.validate(args,dict(schema_,required=[]))
        info=scene_tools.status(args)
        if 'shader' not in args:
            info=dict(version='4.0.0-preview',objBytes=Path('build/tower.obj').stat().st_size if Path('build/tower.obj').exists() else 0,node=shutil.which('node'),nvcc=shutil.which('nvcc'),platform=sys.platform,**info)
        return [text(json.dumps(info))]
    if not isinstance(args,dict) or set(args)-set(props): raise ValueError('unknown arguments')
    a={k:args.get(k,p['default']) for k,p in props.items()}
    for k,v in a.items():
        p=props[k]
        if 'enum' in p:
            if v not in p['enum']: raise ValueError(k)
        elif type(v) not in (int,float) or not math.isfinite(v) or not p['minimum']<=v<=p['maximum'] or p['type']=='integer' and type(v)!=int:
            raise ValueError(k)
    rebuild=name=='alaya_rebuild'
    env=dict(os.environ,BACKEND=a.get('backend','cpu'),CURVE=str(a.get('curve',1)))
    cmd=['build','320','4'] if rebuild else ['cached']+[str(a[k]) for k in fields]
    if env['BACKEND']=='cuda':
        from accelerator import check_cuda
        check_cuda()
    result=subprocess.run([sys.executable,'run.py',*cmd],env=env,capture_output=True,text=True)
    if result.returncode: raise RuntimeError(result.stderr[-1200:])
    return [text(result.stdout+result.stderr),dict(type='image',mimeType='image/png',data=base64.b64encode(Path('build/result.png').read_bytes()).decode())]
import threading
job=threading.Lock()
def dispatch(line):
    reply={'jsonrpc':'2.0','id':None}
    try:
        req=json.loads(line)
        if 'id' not in req:return None
        reply['id']=req['id']
        p=req.get('params',{})
        m=req['method']
        if m=='initialize':
            version=p.get('protocolVersion')
            if version not in ('2024-11-05','2025-03-26','2025-06-18','2025-11-25'):version='2025-06-18'
            reply['result']=dict(protocolVersion=version,capabilities={'tools':{}},serverInfo=dict(name='alaya',version='4.0.0-preview'))
        elif m=='ping':reply['result']={}
        elif m=='tools/list':reply['result']=dict(tools=tools)
        elif m=='tools/call':
            try:
                with job:reply['result']=dict(content=call(p['name'],p.get('arguments',{})))
            except Exception as exc:reply['result']=dict(isError=True,content=[text(str(exc) or 'unknown tool')])
        else:reply['error']=dict(code=-32601,message='method not found')
    except Exception as err:reply['error']=dict(code=-32600,message=str(err))
    return reply
import socketserver, socket, threading, time
sockpath=Path.home()/'.cache/alaya-mcp/worker.sock'
def connect():
    c=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    c.connect(str(sockpath))
    return c

class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(3600)
        try:
            for line in self.rfile:
                reply=dispatch(line)
                if reply is not None:
                    self.wfile.write((json.dumps(reply)+'\n').encode())
        except (OSError,TimeoutError):pass

class Daemon(socketserver.ThreadingUnixStreamServer):
    daemon_threads=True

def relay():
    with connect() as c,c.makefile('rb') as f:
        for line in sys.stdin.buffer:
            req=json.loads(line)
            c.sendall(line)
            if 'id' in req:
                response=f.readline()
                if not response:raise RuntimeError('Alaya MCP disconnected')
                sys.stdout.buffer.write(response)
                sys.stdout.buffer.flush()

def test():
    for i in range(50):
        try:
            s=connect()
            break
        except OSError:
            if i==49:raise
            time.sleep(.2)
    with s,s.makefile('rb') as f:
        for index,(m,p) in enumerate([('initialize',{}),('tools/list',{}),('tools/call',dict(name='alaya_render',arguments=dict(height=128,spp=2,backend='cpu')))]):
            s.sendall((json.dumps(dict(jsonrpc='2.0',id=index,method=m,params=p))+'\n').encode())
            result=json.loads(f.readline())['result']
            if index==0:s.sendall(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
            if index==1:assert len(result['tools'])==len(tools)
            if index==2:assert base64.b64decode(result['content'][1]['data']).startswith(b'\x89PNG')
    print('Alaya MCP: CPU PNG OK')

if __name__=='__main__':
    if sys.argv[1]=='relay':relay()
    elif sys.argv[1]=='test':test()
    elif sys.argv[1]=='serve':
        import fcntl
        os.umask(0o077)
        sockpath.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        sockpath.parent.chmod(0o700)
        lock=open(sockpath.parent/'worker.lock','a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        sockpath.unlink(missing_ok=True)
        with Daemon(str(sockpath),Handler) as daemon:daemon.serve_forever()
