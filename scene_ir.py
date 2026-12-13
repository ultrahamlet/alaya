"""Alaya 3.1 • Phase 2A. Data only, no executable scene expressions."""
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import json
import math
import os
import re


@dataclass(frozen=True)
class Shape:
    op: str
    params: tuple
    children: tuple

    def expression(self):
        return [self.op, *([k, *v] if k else v[0] for k, v in self.params),
                *(c.expression() for c in self.children)]


@dataclass(frozen=True)
class Camera:
    yaw: float = 8
    elevation: float = 8
    target: float = 5.3
    span: float = 18.6


@dataclass(frozen=True)
class Render:
    height: int = 480
    spp: int = 4
    depth: int = 2


@dataclass(frozen=True)
class Scene:
    name: str
    shape: Shape
    mesh: Optional[Path] = None
    offset: tuple = (0, 0, 5.2)
    scale: float = 1
    radius: float = 9
    color: tuple = (.10, .42, .22)
    camera: Camera = Camera()
    sun: float = 42
    render: Render = Render()

    def validate(self):
        c, r = self.camera, self.render
        if not isinstance(self.name, str) or not self.name or len(self.color)!=3 or len(self.offset)!=3:
            raise ValueError('invalid name or vector')
        numbers = (*self.offset, *self.color, self.scale, self.radius, self.sun,
                   c.yaw, c.elevation, c.target, c.span)
        if not all(map(math.isfinite, numbers)) or min(self.scale, self.radius, c.span)<=0:
            raise ValueError('invalid scene dimensions')
        if min(self.color)<0 or not (32<=r.height<=4096 and 1<=r.spp<=4096 and 0<=r.depth<=12):
            raise ValueError('invalid color or render settings')
        return self


def parse(src):
    root = []
    stack = [root]
    for t in re.findall(r'"(?:\\.|[^"\\])*"|;[^\n]*|[()]|[^\s();" ]+|"', src):
        if t.startswith(';'):
            continue
        if t == '(':
            stack[-1].append([])
            stack.append(stack[-1][-1])
        elif t == ')':
            if len(stack)==1:
                raise ValueError('unexpected )')
            stack.pop()
        else:
            stack[-1].append(json.loads(t) if t.startswith('"') else t)
    if len(stack)!=1 or len(root)!=1 or not isinstance(root[0],list) or not root[0]:
        raise ValueError('invalid expression')
    return root[0]


OPS = set('plane sphere capsule box ellipsoid torus translate rotate rotate-mat scale mirror union subtract intersection smooth-union smooth-subtract'.split())


def shape(expr):
    if not isinstance(expr,list) or not expr or expr[0] not in OPS:
        raise ValueError(f'unsupported SDF expression {str(expr)[:60]}')
    params, children = [], []
    for item in expr[1:]:
        if not isinstance(item,list):
            params.append(('', (float(item),)))
        elif item and item[0] in OPS:
            children.append(shape(item))
        elif item:
            params.append((item[0], tuple(map(float,item[1:]))))
        else:
            raise ValueError('empty SDF parameter')
    if not all(math.isfinite(n) for _, values in params for n in values):
        raise ValueError('nonfinite geometry')
    return Shape(expr[0],tuple(params),tuple(children))


def from_ssq(path, name, **settings):
    root = parse(path.read_text())
    if root[0]!='scene':
        raise ValueError('expected SSQ scene')
    objects = [o for o in root[1:] if o[:2]==['object',name]]
    if len(objects)!=1:
        raise ValueError(f'expected one SSQ object named {name!r}')
    fields = [v for v in objects[0][2:] if v[:1]==['sdf']]
    if len(fields)!=1 or len(fields[0])!=2:
        raise ValueError('expected one SDF tree')
    return Scene(name,shape(fields[0][1]),**settings).validate()


def fields(items, allowed):
    result = {}
    for item in items:
        if not isinstance(item,list) or not item or item[0] not in allowed or item[0] in result:
            raise ValueError('unknown or duplicate field '+str(item)[:50])
        key,*values = item
        if len(values)!=allowed[key]:
            raise ValueError('invalid arity for '+key)
        result[key] = values[0] if len(values)==1 else values
    missing = set(allowed)-set(result)-{'mesh'}
    if missing:
        raise ValueError('missing '+str(sorted(missing)))
    return result


def read_scene(path):
    root = parse(path.read_text())
    if root[0]!='scene':
        raise ValueError('expected scene')
    if root[1:2] in ([['version','0.2']], [['version','0.3']]):
        from graph import read_graph
        return read_graph(root,path)
    f = fields(root[1:],dict(version=1,mesh=1,object=6,camera=4,sun=1,render=3))
    if f['version']!='0.1':
        raise ValueError('unsupported Alaya version')
    name,*parts = f['object']
    obj = fields(parts,dict(sdf=1,offset=3,scale=1,radius=1,color=3))
    cam = fields(f['camera'],dict(yaw=1,elevation=1,target=1,span=1))
    cfg = fields(f['render'],dict(height=1,spp=1,depth=1))
    mesh = (path.parent/f['mesh']).resolve() if 'mesh' in f else None
    return Scene(name,shape(obj['sdf']),mesh,tuple(map(float,obj['offset'])),
                 float(obj['scale']),float(obj['radius']),tuple(map(float,obj['color'])),
                 Camera(**{k:float(v) for k,v in cam.items()}),float(f['sun']),
                 Render(**{k:int(v) for k,v in cfg.items()})).validate()


def write_scene(scene,path):
    from graph import Graph, write_graph
    if isinstance(scene,Graph):
        return write_graph(scene,path)
    s = scene.validate()
    def number(n):
        return str(int(n)) if n==int(n) else repr(n)
    def vector(v):
        return ' '.join(map(number,v))
    def tree(t,indent):
        text = '('+t.op
        for k,v in t.params:
            text += ' '+('('+k+' '+vector(v)+')' if k else vector(v))
        for child in t.children:
            text += '\n'+' '*(indent+2)+tree(child,indent+2)
        return text+')'
    def group(k,obj):
        return '('+k+' '+' '.join(f'({key} {number(v)})' for key,v in vars(obj).items())+')'
    lines = ['(scene (version 0.1)', '  '+group('camera',s.camera),
             '  (sun '+number(s.sun)+')','  '+group('render',s.render)]
    if s.mesh:
        lines.append('  (mesh '+json.dumps(os.path.relpath(s.mesh,path.parent))+')')
    lines += ['  (object '+json.dumps(s.name,ensure_ascii=False),
              f'    (offset {vector(s.offset)}) (scale {number(s.scale)})',
              f'    (radius {number(s.radius)}) (color {vector(s.color)})',
              '    (sdf\n      '+tree(s.shape,6)+'))', ')']
    path.write_text('\n'.join(lines)+'\n')
