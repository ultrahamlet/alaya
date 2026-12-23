"""Shared solid evaluator for the local web editor and MCP."""
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from kernel import command, engine
from modeler.sculta import worker

ROOT = Path(__file__).resolve().parents[1]
MAX_OBJ = 4_000_000
MARKER = '# AlayaSculta1 '


def evaluate(recipe):
    code, mesh = recipe.get('code'), recipe.get('input')
    if not isinstance(code, str) or not 1 <= len(code) <= 8192:
        raise ValueError('Solid code must contain 1–8192 characters')
    if not isinstance(mesh, str) or len(mesh.encode()) > MAX_OBJ:
        raise ValueError('Invalid input OBJ or mesh too large')
    name = engine()
    build = ROOT/'build'
    build.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix='solid-', dir=build) as tmp:
        folder = Path(tmp)
        if name == 'bob':
            bob, = command(name)
            (folder/'part.pipe').write_text(code, encoding='utf-8')
            if mesh:
                (folder/'input.obj').write_text(mesh, encoding='utf-8')
            args = [sys.executable, '-I', str(Path(__file__).with_name('bob_sandbox.py')),
                    bob]
            raw = run_bob(args, folder)
        else:
            js = folder/'solid.mjs'
            js.write_text(worker()+"""
import {readFileSync} from 'node:fs'
try {
 const raw=await solid(JSON.parse(readFileSync(0,'utf8')))
 if(raw.length>4000000)throw Error('mesh too large')
 process.stdout.write(raw)
} catch(e){console.error(e.message);process.exitCode=1}
""", encoding='utf-8')
            run = subprocess.run(['node','--max-old-space-size=384',str(js)],
                                 input=json.dumps(recipe), capture_output=True, text=True, timeout=15)
            if run.returncode:
                raise ValueError(run.stderr.strip()[-750:] or 'Sculta failed')
            raw = run.stdout
        if not re.search(r'^v ',raw,re.M) or not re.search(r'^f ',raw,re.M):
            raise ValueError('面のない形状です')
        return raw


def run_bob(args, folder):
    log = folder/'bob.log'
    with log.open('wb') as out:
        result = subprocess.run(args,cwd=folder,stdin=subprocess.DEVNULL,stdout=out,
                                stderr=subprocess.STDOUT,env={},timeout=15)
    obj = folder/'part.obj'
    if result.returncode or not obj.is_file():
        with log.open('rb') as f:
            message = f.read(2048).decode(errors='replace').strip()
        raise ValueError(message or f'Bob failed (exit {result.returncode})')
    if obj.stat().st_size > MAX_OBJ:
        raise ValueError('mesh too large')
    return obj.read_text(encoding='utf-8')
