"""Evaluate bounded batches with Bob or Sculta and join OBJ indices."""
import subprocess, pathlib, os, platform, sys
from tempfile import TemporaryDirectory

P = pathlib.Path


def engine():
    default = 'bob' if sys.platform == 'linux' and platform.machine() == 'x86_64' else 'sculta'
    name = os.environ.get('ALAYA_MODELER', default)
    if name not in ('bob', 'sculta'):
        raise ValueError(f'ALAYA_MODELER must be bob or sculta, got {name!r}')
    return name


def command(name):
    if name == 'bob':
        if sys.platform != 'linux' or platform.machine() != 'x86_64':
            raise RuntimeError('The bundled Bob setup requires Linux x86-64; use ALAYA_MODELER=sculta.')
        bob = P('build/bob').resolve()
        if not bob.is_file() or not os.access(bob, os.X_OK):
            raise RuntimeError(f'Bob is missing or not executable at {bob}; see "Build the pagoda" in README.md or set ALAYA_MODELER=sculta.')
        return [str(bob)]
    cli = P(os.environ.get('SCULTA_JS','build/sculta-main/bin/sculta.mjs')).resolve()
    return ['node', str(cli)]


def evaluate(lines, dest, cmd, work):
    base=0
    script, mesh = work/'batch.sculta', work/'batch.obj'
    with dest.open('w') as output:
        for i in range(0,len(lines),400):
            chunk = lines[i:i+400]
            script.write_text(''.join(chunk))
            if mesh.exists():
                mesh.unlink()
            subprocess.run([*cmd,'eval','--scene','--out',str(mesh),str(script)],check=True,stdout=subprocess.DEVNULL)
            count=parts=0
            for line in mesh.read_text().splitlines():
                if line.startswith('v '): count+=1
                elif line.startswith('o '): parts+=1
                elif line.startswith('f '):
                    line='f '+' '.join(str(base+int(t)) for t in line.split()[1:])
                else: continue
                print(line,file=output)
            if parts!=len(chunk) or not count: raise ValueError((parts,len(chunk)))
            base+=count
        for line in P('build/roof.obj').read_text().splitlines():
            if line.startswith('f '): line='f '+' '.join(str(base+int(t)) for t in line.split()[1:])
            print(line,file=output)
    print('Generated vertices:',base)


def build_tower(cmd):
    with TemporaryDirectory(prefix='tower-', dir='build') as temp:
        work = P(temp)
        dest = work/'tower.obj'
        evaluate(P('build/tower.sculta').read_text().splitlines(True),dest,cmd,work)
        dest.replace('build/tower.obj')


if __name__=='__main__':
    name = engine()
    print(f'Alaya modeler={name}', flush=True)
    build_tower(command(name))
