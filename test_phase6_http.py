"""Exercise HTTP parsing and MCP dispatch in memory, without a listener."""
import io
import json
from types import SimpleNamespace
from unittest.mock import patch
import resident
import streamable_http as http

class Client:
    def __init__(self,key,request):
        body=json.dumps(request).encode()
        headers=('POST /mcp HTTP/1.1\r\nHost: 127.0.0.1:8765\r\n'
                 'Origin: http://127.0.0.1:18880\r\nContent-Type: application/json\r\n'
                 f'X-Alaya-Key: {key}\r\nContent-Length: {len(body)}\r\n\r\n')
        self.reader=io.BytesIO(headers.encode()+body)
        self.response=b''
    def makefile(self,*args):return self.reader
    def sendall(self,b):self.response+=b

def post(method,params,key='sample'):
    c=Client(key,dict(jsonrpc='2.0',id=1,method=method,params=params))
    with patch.object(http,'forward',lambda req:json.dumps(resident.dispatch(json.dumps(req))).encode()):
        http.Handler(c,('127.0.0.1',1),SimpleNamespace(secret=b'sample'))
    status,body=c.response.split(b'\r\n\r\n')
    assert status.startswith(b'HTTP/1.1 200' if key=='sample' else b'HTTP/1.1 403')
    return json.loads(body)

assert 'error' in post('tools/list',{},'wrong')
assert len(post('tools/list',{})['result']['tools'])==10
def call(name,**args):
    return post('tools/call',dict(name=name,arguments=args))['result']['content']
scene=json.loads(call('alaya_scene_create',template='Fusion')[0]['text'])
assert call('alaya_scene_render',id=scene['id'],height=128,spp=1)[1]['data'].startswith('iVBOR')
print('PASS HTTP handler, key rejection, 10 tools and Fusion PNG')
