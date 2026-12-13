"""Stateless Streamable HTTP /mcp facade for Alaya's private Unix socket."""
import base64, hmac, http.client, json, os, socket, sys, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
PORT=8765
ORIGINS={'http://127.0.0.1:18880','http://localhost:18880','http://127.0.0.1:8080','http://localhost:8080'}
VERSIONS={'2024-11-05','2025-03-26','2025-06-18','2025-11-25'}
BASE=Path.home()/'.cache/alaya-mcp'
SECRET=BASE/'http.key'
def forward(req):
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
        s.settimeout(3600)
        s.connect(str(BASE/'worker.sock'))
        s.sendall(json.dumps(req).encode()+b'\n')
        with s.makefile('rb') as f:
            data=f.readline()
        if not data:raise OSError('empty MCP response')
        return data

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def reply(self,status,data=b''):
        self.send_response(status)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Connection','close')
        self.close_connection=True
        self.send_header('Cache-Control','no-store')
        if data:self.send_header('Content-Type','application/json')
        if status==405:self.send_header('Allow','POST, OPTIONS')
        origin=self.headers.get('Origin')
        if origin in ORIGINS:
            self.send_header('Access-Control-Allow-Origin',origin)
            self.send_header('Vary','Origin')
            self.send_header('Access-Control-Allow-Methods','POST, GET, DELETE, OPTIONS')
            self.send_header('Access-Control-Allow-Headers','Content-Type, Accept, X-Alaya-Key, MCP-Protocol-Version, MCP-Session-Id, Last-Event-ID, MCP-Method, MCP-Name')
        self.end_headers()
        if data:self.wfile.write(data)
    def fail(self,status,detail):
        return self.reply(status,json.dumps(dict(jsonrpc="2.0",id=None,error=dict(code=-32000,message="Alaya HTTP "+str(status)+" - "+detail))).encode())
    def handle_mcp(self):
        if self.path!='/mcp':return self.fail(404,'Use /mcp')
        if self.headers.get('Host') not in ('127.0.0.1:8765','localhost:8765'):return self.fail(403,'Host rejected')
        if 'Origin' in self.headers and self.headers['Origin'] not in ORIGINS:return self.fail(403,'Origin rejected. Open http://127.0.0.1:18880/')
        if self.command=='OPTIONS':return self.reply(204)
        if not hmac.compare_digest(self.headers.get('X-Alaya-Key','').encode(),self.server.secret):return self.fail(403,'X-Alaya-Key missing or invalid. Paste the key in Custom Headers.')
        if self.command!='POST':return self.fail(405,'POST required')
        if self.headers.get('MCP-Protocol-Version','2025-03-26') not in VERSIONS:return self.fail(400,'Unsupported MCP-Protocol-Version')
        if self.headers.get_content_type()!='application/json':return self.fail(415,'Expected application/json')
        if 'Transfer-Encoding' in self.headers:return self.fail(400,'Chunked requests not supported')
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<=131072:return self.fail(413,'Invalid request length')
            req=json.loads(self.rfile.read(size))
            if not isinstance(req,dict) or req.get('jsonrpc')!='2.0':return self.fail(400,'Invalid JSON-RPC request')
            if 'id' not in req or 'method' not in req:
                if 'method' in req or 'result' in req or 'error' in req:return self.reply(202)
                return self.fail(400,'Invalid JSON-RPC request')
            if not isinstance(req['method'],str):return self.fail(400,'Invalid JSON-RPC request')
        except (ValueError,TypeError,RecursionError):return self.fail(400,'Invalid JSON-RPC request')
        try:data=forward(req)
        except OSError:return self.fail(503,'Alaya worker unavailable. Check alaya-mcp.service')
        self.reply(200,data)
    do_OPTIONS=do_POST=do_GET=do_DELETE=handle_mcp

def check(key,render=True):
    def send(method,obj,expected,**extra):
        c=http.client.HTTPConnection('127.0.0.1',PORT,timeout=90)
        headers={'Origin':'http://127.0.0.1:18880','Content-Type':'application/json','X-Alaya-Key':key,'Accept':'application/json, text/event-stream'}
        headers.update(extra)
        c.request(method,'/mcp',json.dumps(obj),headers)
        r=c.getresponse();data=r.read();c.close()
        if r.status!=expected:raise RuntimeError((method,r.status,expected,data[:240]))
        if data and expected==200:
            res=json.loads(data)
            if 'error' in res:raise RuntimeError(res['error'])
            return res['result']
    send('OPTIONS',{},204,**{'X-Alaya-Key':''})
    send('POST',{},403,Origin='https://invalid.example')
    send('POST',{},403,**{'X-Alaya-Key':'wrong'})
    send('GET',{},405)
    def request(i,m,**p):
        return send('POST',dict(jsonrpc='2.0',id=i,method=m,params=p),200)
    assert request(1,'initialize',protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='test',version='1'))['serverInfo']['name']=='alaya'
    send('POST',dict(jsonrpc='2.0',method='notifications/initialized'),202)
    names={t['name'] for t in request(2,'tools/list')['tools']}
    assert {'alaya_status','alaya_rebuild','alaya_render','alaya_scene_create','alaya_scene_render','alaya_solid'}<=names
    assert not request(3,'tools/call',name='alaya_status',arguments={}).get('isError')
    if render:
        result=request(4,'tools/call',name='alaya_render',arguments=dict(height=128,spp=2,backend='cpu'))
        assert base64.b64decode(result['content'][1]['data']).startswith(b'\x89PNG')
    print('Alaya Streamable HTTP OK',sorted(names),'CPU PNG OK' if render else 'SSH tunnel OK')

if __name__=='__main__':
    if sys.argv[1]=='serve':
        with ThreadingHTTPServer(('127.0.0.1',PORT),Handler) as srv:
            srv.secret=SECRET.read_bytes().strip()
            if len(srv.secret)!=64:raise ValueError('invalid key')
            srv.serve_forever()
    elif sys.argv[1]=='client':check(sys.stdin.read().strip(),False)
    else:
        for i in range(30):
            try:check(SECRET.read_text().strip());break
            except ConnectionRefusedError:
                if i==29:raise
                time.sleep(.2)
