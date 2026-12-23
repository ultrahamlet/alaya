"""Reproducible packed field stress test. Run from the project root."""
import argparse, csv, hashlib, os, re, subprocess, sys
from pathlib import Path
from examples.massive import generate
from run import png

def run(backend,counts):
    dest=Path('build/7d')
    dest.mkdir(parents=True,exist_ok=True)
    with (dest/f'{backend}.csv').open('w',newline='') as log:
        writer=csv.writer(log)
        writer.writerow(['backend','balls','input_bytes','cells','references','tree_bytes',
                         'read_s','tree_s','shading_s','peak_host_rss_bytes','ppm_sha256'])
        for n in counts:
            print(f'{backend} {n:,} balls',flush=True)
            folder=generate(n)
            target=folder/f'{backend}.ppm'
            args=[sys.executable,'sdf_render.py',folder/'scene.alaya',target]
            proc=subprocess.run(args,env=dict(os.environ,BACKEND=backend,ALAYA_STRICT_GPU='1',
                                ALAYA_BENCH='1'),stderr=subprocess.PIPE,text=True)
            print(proc.stderr,flush=True)
            proc.check_returncode()
            if f'Alaya backend={backend}' not in proc.stderr:raise RuntimeError('backend mismatch')
            count,nodes,refs,tree,read,build=re.search(r'^BENCH (.+)$',proc.stderr,re.M)[1].split()
            if int(count)!=n:raise RuntimeError('count mismatch')
            device_tree=re.search(r'^GPU octree (\d+) cells, (\d+) refs, ([\d.e+-]+) s .*; (\d+) tree bytes\)',proc.stderr,re.M)
            if device_tree:
                nodes,refs,build,tree=device_tree.groups()
            shading=re.search(r'([0-9.e+-]+) seconds shading',proc.stderr)[1]
            rss=re.search(r'^RSS (\d+)',proc.stderr,re.M)
            raw=target.read_bytes()
            header,frame=raw.split(b'255\n',1)
            if header!=b'P6\n288 384\n' or len(frame)!=288*384*3 or max(frame)==min(frame):
                raise RuntimeError('invalid output')
            png(target,dest/f'{backend}-{n}.png')
            writer.writerow([backend,n,16*n,nodes,refs,tree,read,build,shading,
                             rss[1] if rss else '',hashlib.sha256(raw).hexdigest()])
            log.flush()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('backend',choices=['cpu','cuda','metal'])
    parser.add_argument('--only',type=int,choices=[50000,1000000,10000000])
    args=parser.parse_args()
    run(args.backend,[args.only] if args.only else [50000,1000000,10000000])
