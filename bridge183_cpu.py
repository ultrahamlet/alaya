"""Local llama-server -> bounded JSON tool call -> Alaya MCP over stdio.

A plain prompt renders the sample pagoda. --scene PROMPT builds and edits any scene."""
import base64, fcntl, json, os, subprocess as sp, sys, time, threading, signal
from pathlib import Path
import urllib.request as url
from urllib.error import HTTPError
root=Path(__file__).resolve().parent
home=Path.home()
share=home/'llamAmpere/share'
class NoRedirect(url.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def api(path,body=None):
    key=home/'llamampere-install/api-key.txt'
    headers={'Content-Type':'application/json'}
    if key.is_file():headers['Authorization']='Bearer '+key.read_text().strip()
    req=url.Request('http://127.0.0.1:8080/'+(path if path=='props' else 'v1/'+path),None if body is None else json.dumps(body).encode(),headers)
    with url.build_opener(url.ProxyHandler({}),NoRedirect()).open(req,timeout=180) as r:
        return json.load(r)

def gpu():
    try:
        z=sp.check_output(['nvidia-smi','-i','0','--query-gpu=memory.total,memory.free','--format=csv,noheader,nounits'],timeout=3,stderr=sp.DEVNULL,text=True)
        total,free=map(int,z.strip().split(','))
        return total,free
    except Exception:return 0,0

def mcp(method,params,idx=1):
    msg=dict(jsonrpc='2.0',method=method,params=params)
    if idx:msg['id']=idx
    print(json.dumps(msg),file=proc.stdin,flush=True)
    if idx:
        r=json.loads(proc.stdout.readline())['result']
        if r.get('isError'):raise RuntimeError(r['content'][0]['text'][:450])
        return r

def plan(model,tool,prompt):
    props=tool['inputSchema']['properties']
    fields={k:v for k,v in props.items() if k!='backend'}
    schema=dict(type='object',properties=fields,additionalProperties=False)
    messages=[dict(role='system',content='Use alaya_render only. Render Horyuji. Angles in degrees. Omit unspecified options. Full view yaw 24 elevation 10 targetZ 15.7 span 39. Detail yaw 32 elevation 12 targetZ 15.5 span 12. No shell actions.'),
              dict(role='user',content=prompt)]
    common=dict(model=model,messages=messages,temperature=0,max_tokens=512,stream=False)
    name=tool['name']
    try:
        data=api('chat/completions',dict(common,tools=[dict(type='function',function=dict(name=name,description=tool['description'],parameters=schema))],tool_choice={'type':'function','function':{'name':name}}))
        fn=data['choices'][0]['message']['tool_calls'][0]['function']
        if fn['name']!=name:raise ValueError('wrong tool')
        args=fn['arguments']
        a=json.loads(args) if isinstance(args,str) else args
        mode='tool_calls'
    except (HTTPError,KeyError,IndexError,ValueError,TypeError):
        messages[0]['content']+=' Return just a JSON object of numeric arguments matching '+json.dumps(schema)
        data=api('chat/completions',dict(common,response_format={'type':'json_object'}))
        a=json.loads(data['choices'][0]['message']['content'])
        mode='JSON'
    if not isinstance(a,dict) or set(a)-set(fields):raise ValueError('unexpected parameters')
    for k,v in a.items():
        p=fields[k]
        if type(v) not in (float,int) or not p['minimum']<=v<=p['maximum']:raise ValueError(k)
        if p['type']=='integer':
            if int(v)!=v:raise ValueError(k)
            a[k]=int(v)
    return a,mode

def choose(models):
    ids={m['id'] for m in models if m.get('id')}
    loaded=set()
    excluded=set()
    for m in models:
        state=m.get('status')
        if isinstance(state,dict): state=state.get('value')
        print('Model:',m.get('id'),'status:',state or 'unknown',flush=True)
        if state in ('loaded','running','active') or m.get('loaded') is True:loaded.add(m['id'])
        if state in ('unloaded','loading','unloading','failed','sleeping') or m.get('loaded') is False:excluded.add(m['id'])
    candidates=(loaded or ids)-excluded
    if not candidates:return None
    if len(loaded)==1 and len(candidates)==1:return next(iter(candidates))
    def match(values):
        values=[str(v) for v in values if v]
        direct=candidates.intersection(values)
        if len(direct)==1:return next(iter(direct))
        names={Path(v).name.removesuffix('.gguf') for v in values}
        same={v for v in candidates if Path(v).name.removesuffix('.gguf') in names}
        if len(same)==1:return next(iter(same))
    try:
        props=api('props')
        for k in ('model_alias','model_name','model_path'):
            found=match([props.get(k)])
            if found:return found
    except Exception:pass
    try:
        pid=int(json.loads((home/'llamampere-install/server.json').read_text())['pid'])
        args=Path('/proc',str(pid),'cmdline').read_bytes().decode().split(chr(0))
        if 'llama-server' in Path(args[0]).name and '--port' in args and args[args.index('--port')+1]=='8080':
            for key in ('--alias','-a','--model','-m'):
                if key in args:
                    found=match(args[args.index(key)+1].split(','))
                    if found:return found
    except Exception:pass
    if len(ids)==1 and not excluded:return next(iter(ids))
    return None

def main(prompt):
    global proc
    os.umask(0o077)
    lock=open(root/'.bridge.lock','a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    share.mkdir(exist_ok=True,parents=True)
    total,first=gpu()
    print('GPU0 total/free MiB:',total,first,flush=True)
    models=api('models')['data']
    model=choose(models)
    if not model:print('Active model ambiguous. MCP CPU diagnostic only, no LLM request.',flush=True)
    print('llamAmpere model:',model,flush=True)
    cmd=[sys.executable,str(root/'resident.py'),'relay'] if (home/'.cache/alaya-mcp/worker.sock').is_socket() else [sys.executable,str(root/'server.py')]
    proc=sp.Popen(cmd,cwd=root,stdin=sp.PIPE,stdout=sp.PIPE,text=True,start_new_session=True,env=dict(os.environ,CUDA_VISIBLE_DEVICES=''))
    try:
        mcp('initialize',dict(protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='llamAmpere-Alaya',version='1')))
        mcp('notifications/initialized',{},0)
        tools=mcp('tools/list',{},2)['tools']
        tool=next(t for t in tools if t['name']=='alaya_render')
        samples=[];stop=threading.Event()
        def watch():
            while not stop.wait(.2):
                free=gpu()[1]
                samples.append(free)
        watcher=threading.Thread(target=watch,daemon=True);watcher.start()
        try:
            args,mode=plan(model,tool,prompt or '五重塔全体を斜め正面から描画して。') if model else ({'height':320,'spp':4},'MCP-only')
            if model and not prompt:args.update(height=800,spp=16,depth=2)
            before=gpu()[1]
            llm_min=min([first,before]+samples)
            backend='cpu'
            args['backend']=backend
            print('LLM minimum free MiB:',llm_min,'MCP:',mode,args,flush=True)
            split=len(samples)
            result=mcp('tools/call',dict(name='alaya_render',arguments=args),3)
        finally:
            stop.set();watcher.join()
        png=base64.b64decode(next(i['data'] for i in result['content'] if i['type']=='image'))
        if not png.startswith(b'\x89PNG'):raise ValueError('PNG')
        dest=share/('Alaya-'+time.strftime('%Y%m%d-%H%M%S')+'-'+str(os.getpid())+'.png')
        dest.write_bytes(png)
        free_min=min([before]+samples[split:])
        info=dict(model=model,backend=backend,totalMiB=total,initialFreeMiB=first,modelMinFreeMiB=llm_min,
                  beforeRenderMiB=before,renderMinFreeMiB=free_min,renderSamples=len(samples)-split,
                  parameters=args,image=str(dest),mode=mode)
        dest.with_suffix('.json').write_text(json.dumps(info,indent=2,ensure_ascii=False))
        print('Render minimum free MiB:',free_min,'samples:',len(samples)-split)
        print('Image:',dest)
        print('Report:',dest.with_suffix('.json'))
        print('LLM -> MCP -> CPU OK' if model else 'MCP -> CPU OK (LLM not connected)')
    finally:
        proc.stdin.close()
        try:proc.wait(timeout=5)
        except sp.TimeoutExpired:os.killpg(proc.pid,signal.SIGTERM)
def scene(prompt):
    """Let the loaded model use the scene tools, and leave the ZIP in llamAmpere's share."""
    from agent import run_agent
    os.umask(0o077)
    os.chdir(root)
    if not prompt:sys.exit('--scene needs a prompt')
    model=choose(api('models')['data'])
    if not model:sys.exit('Select one loaded llamAmpere model on port 8080.')
    share.mkdir(exist_ok=True,parents=True)
    dest=share/('Alaya-'+time.strftime('%Y%m%d-%H%M%S')+'-'+str(os.getpid())+'.zip')
    dest.write_bytes(Path(run_agent(prompt,model)['zip']).read_bytes())
    print('Scene:',dest)

if __name__=='__main__':
    if sys.argv[1:2]==['--scene']:scene(' '.join(sys.argv[2:]))
    else:main(' '.join(sys.argv[1:]))
