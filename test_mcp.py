import subprocess, json, sys, base64, pathlib
p=subprocess.Popen([sys.executable,'server.py'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
def msg(m,params={},idx=1):
    d=dict(jsonrpc='2.0',method=m,params=params)
    if idx:d['id']=idx
    print(json.dumps(d),file=p.stdin,flush=True)
    if idx:
        v=json.loads(p.stdout.readline())
        assert v['id']==idx
        return v['result']
assert msg('initialize',dict(protocolVersion='2025-06-18',capabilities={},clientInfo={'name':'test','version':'1'}))['protocolVersion']=='2025-06-18'
msg('notifications/initialized',idx=None)
assert len(msg('tools/list')['tools'])==13
def call(name,**args):
    return msg('tools/call',dict(name=name,arguments=args))
print(call('alaya_status'))
assert call('alaya_render',height=-1)['isError']
assert call('alaya_render',backend='no')['isError']
assert call('alaya_rebuild',curve=20)['isError']
if '--build' in sys.argv:
    assert not call('alaya_rebuild',curve=1).get('isError')
a=call('alaya_render',height=192,spp=3)
assert not a.get('isError'),a
data=base64.b64decode(a['content'][1]['data'])
assert data.startswith(b'\x89PNG') and len(data)>1000
print('MCP PNG',len(data),'OK')
p.stdin.close()
assert p.wait()==0
