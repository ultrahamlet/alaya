"""Local-only Alaya Modeler. No arbitrary filesystem routes or writes to originals."""
import argparse
import io
import json
import os
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from modeler.sculta import worker
from modeler.solid import evaluate as evaluate_solid
from kernel import engine
from scene_ir import parse, Render
from graph import read_graph
from sdf_render import output

UI=Path('modeler')
SQM=Path(os.environ.get('SQM_ROOT',Path.home()/'sqm'))/'sdfmodeler/js/sexpr.js'
LOCK=threading.Lock()
LIMIT=32*1024*1024


def project(data,folder,action,meta=None):
    src=data['source']
    root=parse(src)
    if root[0]!='scene' or root[1] not in (['version','0.2'],['version','0.3']):
        raise ValueError('編集対象は Alaya v0.2 / v0.3 です')
    if any(isinstance(x,list) and x and x[0]=="blob-bulk" for node in root[2:] for x in node[2:]):
        raise ValueError("blob-bulk requires the local CLI")
    g=read_graph(root,folder/'scene.alaya')
    assets={}
    for _,_,mesh in g.flatten():
        if not isinstance(mesh,Path): continue
        if mesh.parent!=folder.resolve() or mesh.suffix.lower()!='.obj':
            raise ValueError('OBJ はシーンと同じ階層のファイル名を指定してください')
        name=mesh.name
        if name in assets: continue
        raw=data.get('assets',{}).get(name)
        if raw is None and name in {p.name for p in Path('examples').glob('*.obj')}:
            raw=(Path('examples')/name).read_text()
        if not isinstance(raw,str):
            raise ValueError('OBJ も一緒に選択してください  '+name)
        assets[name]=raw
        mesh.write_text(raw)
    if action=='open':
        return 'application/json',json.dumps(dict(tree=root,assets=assets)).encode()
    if action=='save':
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('Scene.alaya',src)
            for name,raw in assets.items(): z.writestr(name,raw)
        return 'application/zip',buf.getvalue()
    if action=='preview':
        g.render=Render(448,4,1)
    elif g.render.height>2048 or g.render.spp>256:
        raise ValueError('ブラウザ版は高さ 2048、256 spp 以下で実行してください')
    target=folder/'frame.png'
    backend=data.get('backend','cpu') if action=='render' else 'cpu'
    if backend not in ('cpu','metal','cuda','auto'):
        raise ValueError('invalid backend')
    with LOCK:
        actual=output(g,target,backend=backend)
    if meta is not None:
        meta['X-Alaya-Backend']=actual
    return 'image/png',target.read_bytes()


class Handler(BaseHTTPRequestHandler):
    def send(self,mime,body,status=200,meta=None):
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(body)))
        for k,v in (meta or {}).items():
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(body)

    def valid(self):
        port=self.server.server_port
        host=self.headers.get('Host','')
        return host in (f'127.0.0.1:{port}',f'localhost:{port}') and self.headers.get('Origin','http://'+host)=='http://'+host

    def do_GET(self):
        if not self.valid(): return self.send_error(403)
        path=urlsplit(self.path).path
        files={'/':('text/html; charset=utf-8',UI/'index.html'),
               '/live.js':('text/javascript',UI/'live.js'),
               '/style.css':('text/css',UI/'style.css')}
        if path=='/sculta-worker.js':
            return self.send('text/javascript',worker().encode())
        if path=='/app.js':
            config=('const serverSolidEngine='+json.dumps(engine())+';\n').encode()
            return self.send('text/javascript',config+(UI/'app.js').read_bytes()+b'\n'+(UI/'solid.js').read_bytes()+b'\n'+(UI/'convert.js').read_bytes())
        if path=='/sexpr.js':
            return self.send('text/javascript',SQM.read_bytes() if SQM.is_file() else b'export const serializePretty=null;')
        for name in ('Fusion','Studio','Radio'):
            files['/'+name+'.alaya']=('text/plain',Path('examples')/(name+'.alaya'))
        if path not in files: return self.send_error(404)
        mime,file=files[path]
        self.send(mime,file.read_bytes())

    def do_POST(self):
        if not self.valid() or self.headers.get('Content-Type')!='application/json':
            return self.send_error(403)
        if self.path not in ['/open','/save','/preview','/render','/solid']: return self.send_error(404)
        if self.path=='/solid' and not self.headers.get('Origin'):
            return self.send_error(403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<=LIMIT: raise ValueError('32 MiB まで対応')
            data=json.loads(self.rfile.read(n))
            if self.path=='/solid':
                if engine()!='bob': return self.send_error(404)
                if not isinstance(data,dict): raise ValueError('Invalid solid recipe')
                with LOCK:
                    raw=evaluate_solid(data)
                return self.send('text/plain; charset=utf-8',raw.encode())
            with TemporaryDirectory(dir='build') as tmp:
                meta={}
                response=project(data,Path(tmp),self.path[1:],meta)
        except Exception as exc:
            return self.send('text/plain; charset=utf-8',str(exc).encode(),400)
        self.send(*response,meta=meta)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--port',type=int,default=8643)
    ap.add_argument('--no-browser',action='store_true')
    args=ap.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',args.port),Handler)
    url=f'http://127.0.0.1:{server.server_port}/'
    print(url,flush=True)
    if not args.no_browser: webbrowser.open(url)
    server.serve_forever()
