"""Evaluate bounded batches with official Sculta and join OBJ indices."""
import subprocess, pathlib, os, sys
P = pathlib.Path
cli = P(os.environ.get('SCULTA_JS','../sculta-main/bin/sculta.mjs')).resolve()
def evaluate(lines, dest):
    base=0
    with dest.open('w') as output:
        for i in range(0,len(lines),400):
            chunk = lines[i:i+400]
            P('build/batch.sculta').write_text(''.join(chunk))
            subprocess.run(['node',str(cli),'eval','--scene','--out','build/batch.obj','build/batch.sculta'],check=True,stdout=subprocess.DEVNULL)
            count=parts=0
            for line in P('build/batch.obj').read_text().splitlines():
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
    print('Sculta vertices:',base)
if __name__=='__main__':
    evaluate(P('build/tower.sculta').read_text().splitlines(True),P('build/stage.obj'))
    P('build/stage.obj').replace('build/tower.obj')
