"""Phase 5: compile numeric scene data to the shared Metal/CUDA path tracer."""
from pathlib import Path
import hashlib
import math
import os
import re
import shutil
import subprocess
import sys

from graph import Blob, Bulk, Curves, Graph, has, has_curves, light_code, Spheres, Transform, lens_code, volume_code

ROOT=Path(__file__).resolve().parent


def device_code(scene, generate, vec, num, share=False):
    graph=isinstance(scene,Graph)
    lines=[]
    objects,materials,lights=[],[],[]
    functions=[]
    dispatch=[]
    if graph:
        lines+=['#define D_GRAPH 1',*lens_code(scene,num),*light_code(scene,vec,num)]
        if scene.volumes: lines.append(volume_code(scene,vec,num))
        for k,(c,r,m) in scene.materials.items():
            materials.append([vec(c),num(r),num(m),num(scene.ior.get(k,0))])
        for k,v,c,intensity in scene.lights.values():
            lights.append([vec(v),vec([x*intensity for x in c]),str(int(k=='position'))])
        entries=scene.split()[0] if share else list(scene.flatten())
    else:
        materials.append([vec(scene.color),'.36f','0.f'])
        entries=[(Transform(scene.offset,scale=scene.scale),None,(scene.shape,scene.radius))]
    # Host field.inc emits inline fields before file-backed fields.
    inline=0
    bulk=sum(isinstance(d,Blob) for _,_,d in entries)
    displacement_by_slot={}
    if graph:
        import dr_lisp
        for material,(spec,params,amplitude,lipschitz) in scene.displacements.items():
            if dr_lisp.shader_name(spec)!='waterwave':
                raise ValueError(f"GPU displacement currently supports waterwave only; got {dr_lisp.shader_name(spec)}")
            values={key.lower():list(value) for key,value in params}
            def param(key,default):
                value=values.get(key,[default])
                if len(value)!=1: raise ValueError(f"Waterwave displacement parameter {key} must be scalar")
                return float(value[0])
            displacement_by_slot[list(scene.materials).index(material)]=[
                float(amplitude),float(lipschitz),param('freq',.9),param('phase',0.),
                param('crest',0.),param('angle',0.),param('detail',.55)]
    for w,mat,data in entries:
        if isinstance(data,(Path,Curves,Spheres)):
            continue
        slot=list(scene.materials).index(mat) if graph else 0
        first=0
        iso=0
        if isinstance(data,(Blob,Bulk)):
            radius=0
            if isinstance(data,Bulk):
                first=bulk
                bulk+=1
                iso=1
            else:
                first=inline
                inline+=1
                iso=data.iso
        else:
            shape,radius=data
            source=generate(shape.expression(),(0,0,0),1,radius,(0,0,0))
            body=source.split('F w=world-fieldCenter;',1)[1]
            body=re.sub(r'\b(min|max)\(',r'f\1(',body)
            name='dShape'+str(len(objects))
            functions.append('FN float '+name+'(F w){'+body)
            dispatch.append(f'case {len(objects)}:return {name}(p);')
        rows=[vec(w.rot[j]) for j in range(3)]
        disp=displacement_by_slot.get(slot,[0.]*7)
        objects.append([vec(w.offset),*rows,num(w.scale),num(w.scale*radius),str(slot),
                        str(first),str(int(iso>0)),num(iso),*(num(v) for v in disp)])
    lines.extend([f'#define D_BLOBS {int(any(o[8]!="0" for o in objects))}',f'#define D_DISPLACED {int(bool(displacement_by_slot))}',
                  f'#define D_OBJECTS {len(objects)}',f'#define D_LIGHTS {len(lights)}'])
    for typ,table in [('Object',objects),('Light',lights),('Material',materials)]:
        lines.append(f'FN D{typ} d{typ}(int i){{switch(i){{')
        for i,row in enumerate(table):
            lines.append(f'case {i}:return D{typ}{{'+','.join(row)+'};')
        lines.append('default:return D'+typ+'{};}}')
    lines.extend(functions)
    lines.append('FN float dField(int i,F p){switch(i){'+''.join(dispatch)+'default:return 1e8f;}}')
    return (ROOT/'device_fields.h').read_text().replace('// INSERT_SCENE','\n'.join(lines))


def check_cuda():
    # Probe without starting a CUDA context. Reserve space for context, kernel
    # resources and other processes. cuda.cu checks the actual buffers again.
    device=os.environ.get('CUDA_VISIBLE_DEVICES','0').split(',')[0]
    if not device or device=='-1':
        raise RuntimeError('CUDA hidden')
    free=int(subprocess.check_output(['nvidia-smi','-i',device,'--query-gpu=memory.free',
                                      '--format=csv,noheader,nounits'],text=True,timeout=6).strip())
    print(f'CUDA {device} free {free} MiB',file=sys.stderr)
    if free<3072:
        raise RuntimeError('CUDA needs at least 3072 MiB free before launch')
    if not shutil.which('nvcc'):
        raise RuntimeError('nvcc not found')


def render(scene,folder,args,generate,vec,num,backend=None,strict=False):
    requested=backend or os.getenv('BACKEND','cpu')
    if requested not in ('cpu','metal','cuda','optix','auto','reference'):
        raise ValueError('unknown backend '+requested)
    chosen=('metal' if sys.platform=='darwin' else 'cuda') if requested=='auto' else requested
    base=['c++','-std=c++17','-O3','-pthread','-I'+str(folder)]
    if os.getenv('ALAYA_DISPLACEMENT_REFERENCE')=='1':
        base.append('-DALAYA_DISPLACEMENT_REFERENCE')
    if has_curves(scene):
        if chosen=='metal': raise ValueError('curves need the CPU, CUDA or OptiX backend')
        base.append('-DALAYA_HAIR')
    if has(scene,Spheres):
        if chosen=='metal': raise ValueError('spheres need the CPU, CUDA or OptiX backend')
        base.append('-DALAYA_SPHERES')
    if getattr(scene,'areas',None) and chosen=='metal': raise ValueError('area lights need the CPU, CUDA or OptiX backend')
    shared=(folder/'placements.bin').is_file()   # written by compile_graph()
    if shared: base.append('-DALAYA_INSTANCES')
    geometry=[f for f in base if f in ('-DALAYA_HAIR','-DALAYA_SPHERES','-DALAYA_INSTANCES')]
    nvidia=chosen in ('cuda','optix')   # optix: the same renderer with rays on the RT cores
    lisp=[]
    shaded=bool(getattr(scene,'shaders',None) or getattr(scene,'bumps',None) or getattr(scene,'displacements',None)
                or getattr(scene,'volumes',None))
    if getattr(scene,'bumps',None) and chosen!='cpu':
        raise ValueError("DR bump shaders currently require the CPU backend")
    if getattr(scene,'volumes',None) and chosen not in ('cpu','cuda','optix','metal'):
        raise ValueError('volumes need the CPU, CUDA, OptiX or Metal backend')
    if shaded:
        if chosen not in ('cpu','cuda','optix','metal','reference'):
            raise ValueError('DR shaders need the CPU, CUDA, OptiX, Metal or reference backend')
        import dr_lisp
    def core_build():
        # CPU: shader cores stay separate and are loaded at run time, as in SQM.
        sqm=dr_lisp.sqm_dist()
        (folder/'drcore.inc').write_text(dr_lisp.core_table(scene))
        tls=folder/'tls.o'
        run(['cc','-std=c11','-O2','-c',str(sqm/'dr_shader_tls.c'),'-o',str(tls)])
        flags=['-DALAYA_LISP','-DALAYA_LISP_CORE','-I'+str(sqm),str(sqm/'noise.cpp'),str(tls),
               '-Wl,-export_dynamic' if sys.platform=='darwin' else '-rdynamic','-ldl']
        return flags,{**os.environ,'DR_CORE':':'.join(map(str,dr_lisp.core_paths(scene)))}
    exe=folder/'render'
    def run(cmd):
        subprocess.run(cmd,check=True)
    try:
        if nvidia: check_cuda()
        if chosen=='optix':
            sdk=Path(os.getenv('OPTIX_INCLUDE',Path.home()/'optix-dev'/'include'))
            if not (sdk/'optix.h').is_file():
                raise RuntimeError('no OptiX headers: clone https://github.com/NVIDIA/optix-dev or set OPTIX_INCLUDE')
        if chosen=='metal' and sys.platform!='darwin':raise RuntimeError('Metal requires macOS')
        if chosen in ('cuda','optix','metal','reference') and shaded:
            # A GPU cannot load a CPU library, so the shaders are compiled in.
            (folder/'drshaders.inc').write_text(dr_lisp.header(scene, metal=chosen in ('metal','reference')))
            if chosen!='metal': lisp=['-DALAYA_LISP']
        if chosen!='cpu':
            (folder/'device.inc').write_text(device_code(scene,generate,vec,num,shared))
            obj=folder/'host.o'
            tree=['-DALAYA_CUDA_TREE'] if nvidia else []
            if chosen=='optix': tree.append('-DALAYA_RT')
            run(base+lisp+tree+['-DALAYA_SDF','-DGPU','-c','render.cpp','-o',obj])
            if chosen=='metal':
                run(base+['-DALAYA_ACCEL','-fobjc-arc','metal.mm',obj,'-framework','Metal',
                          '-framework','Foundation','-o',exe])
            elif nvidia:
                if chosen=='optix':
                    parts=[ROOT/'rt.cu',*sorted(ROOT.glob('*.h')),*sorted(ROOT.glob('*.hpp')),*sorted((ROOT/'dr_abi').glob('*.h')),
                           sdk/'optix.h',*sorted(folder.glob('*.inc'))]
                    key=hashlib.sha256(repr([base[3:],lisp,[p.read_bytes() for p in parts]]).replace(str(folder),'').encode()).hexdigest()[:16]
                    code=ROOT/'build'/f'rt-{key}.optixir'   # OptiX keeps the compiled form of the same file in its own cache
                    if not code.is_file():
                        run(['nvcc','-std=c++17','-O3','-optix-ir','-DALAYA_ACCEL','-DALAYA_RT_DEVICE',*lisp,
                             *geometry,'-I'+str(folder),'-I'+str(sdk),'rt.cu','-o',code])
                    tree+=[f'-DALAYA_RT_CODE="{code}"','-I'+str(sdk),'-ldl']
                run(['nvcc','-std=c++17','-O3','-DALAYA_ACCEL',*lisp,*tree,*geometry,'-arch=native',
                     '-I'+str(folder),'cuda.cu',obj,'-o',exe])
            else:
                run(base+lisp+['device_reference.cpp',obj,'-o',exe])
            env={**os.environ,'ALAYA_METAL_SCENE':str(folder/'device.inc')}
            env.pop('ALAYA_METAL_DR', None)
            if chosen=='metal' and shaded:
                env['ALAYA_METAL_DR']=str(folder/'drshaders.inc')
            subprocess.run([exe,*args],env=env,check=True)
    except (OSError,RuntimeError,subprocess.SubprocessError) as exc:
        if strict or chosen=='reference' or os.getenv('ALAYA_STRICT_GPU')=='1':
            raise
        print(f'{chosen} unavailable ({exc}), falling back to CPU',file=sys.stderr)
        chosen='cpu'
    if chosen=='cpu':
        flags,env=core_build() if shaded else ([],None)
        run(base+['-DALAYA_SDF','render.cpp',*flags,'-o',exe])
        subprocess.run([exe,*args],check=True,env=env)
    print('Alaya backend='+chosen,file=sys.stderr)
    return chosen
