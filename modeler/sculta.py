"""Reuse the exact Sculta engine and Web API from the project archive."""
import base64
import functools
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

@functools.lru_cache(maxsize=1)
def worker():
    root=Path(__file__).resolve().parents[1]
    archive=root/'sculta-main.zip'
    if hashlib.sha256(archive.read_bytes()).hexdigest()!='706d733aef994b6994557c154c1bbd2bda82eedc8e907d6c1137203b6fb589d4':
        raise ValueError('Sculta archive checksum mismatch')
    with ZipFile(archive) as z:
        js=z.read('sculta-main/lib/edge.mjs').decode()
        wasm=base64.b64encode(z.read('sculta-main/wasm/sculta.wasm')).decode()
        license=z.read('sculta-main/LICENSE').decode()
    return ('/* Sculta GPL-3.0-or-later https://github.com/wrong-nebula/sculta\n'+
            license+'*/\n'+js+'\nconst binary='+json.dumps(wasm)+';\n'+
            (root/'modeler/worker.js').read_text())
