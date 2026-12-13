"""Analytic distance and mixed visibility checks. Run from Alaya-Mac."""
from sdf_render import generate, parse, Path, tempfile, subprocess

cases=[
 ('(sphere (radius 1))', (0,0,0), -1),
 ('(box (half 1 2 3))',(0,0,3),1),
 ('(torus (major 2)(minor 0.5))',(2,0,0),-.5),
 ('(capsule (a 0 0 0)(b 0 1 0)(radius 1))',(0,0,3),1),
 ('(union (sphere (radius 1))(sphere (radius 2)))',(0,0,0),-2),
 ('(intersection (sphere (radius 1))(sphere (radius 2)))',(0,0,0),-1),
 ('(subtract (sphere (radius 2))(sphere (radius 1)))',(0,0,0),1),
 ('(smooth-union (k 1)(sphere (radius 1))(sphere (radius 1)))',(0,0,0),-1.25),
 ('(scale (s 2)(rotate (deg 0 0 90)(translate (t 1 0 0)(sphere (radius 1)))))',(0,0,2),-2),
 ('(mirror (normal -1 0 0)(ellipsoid (center 2 0 0)(radii 1 2 1)))',(2,0,0),-1),
 ('(smooth-subtract (k 0.1)(sphere (radius 2))(sphere (radius 1)))',(0,0,0),1)]
with tempfile.TemporaryDirectory(dir='build') as tmp:
    path=Path(tmp)
    impl=[]
    checks=[]
    for i,(expr,pt,expected) in enumerate(cases):
        code=generate(parse(expr),[0]*3,1,10,[1]*3)
        impl.append(code if not i else f'namespace test{i} {{\n'+code+'}')
        prefix=f'test{i}::' if i else ''
        checks.append(f'assert(fabs({prefix}field(F{{{pt[0]},{pt[1]},{pt[2]}}})-({expected}))<1e-5);')
    (path/'field.inc').write_text('\n'.join(impl))
    (path/'test.cpp').write_text('''
#include "geometry.hpp"
#include <cassert>
#include "path.h"
int main(){
'''+'\n'.join(checks)+'''
  F o{0,0,3},d{0,0,-1};
  Primitive p{{-2,-2,0},{4,0,0},{0,4,0},1};
  Bounds b{{-2,-2,-1},{2,2,2},0,1,-1,-1};
  Scene g{&p,&b};
  Hit h=intersectScene(g,o,d,10,false);
  assert(h.index==sdfIndex && fabs(h.dist-2)<.0001);
  assert(intersectScene({},o,d,1,true).index<0);
  assert(intersectScene({},o,d,3,true).index==sdfIndex);
  assert(fabs(intersectScene({},F{},d,3,false).dist-1)<.0001);
  p.a.z=2;
  assert(intersectScene(g,o,d,10,false).index==0);
}
''')
    subprocess.run(['c++','-std=c++17','-DALAYA_SDF','-I.','-I'+tmp,path/'test.cpp','-o',path/'test'],check=True)
    subprocess.run([path/'test'],check=True)
    print('PASS',len(cases),'distance checks + nearest hit, shadow bounds, inside exit')
