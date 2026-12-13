"""Phase 3 density field, serialization, and nearest-hit regression checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
from scene_ir import read_scene, write_scene
from graph import compile_graph
from sdf_render import generate, vec, num

src=Path('examples/Fusion.alaya')
with TemporaryDirectory(dir='build') as d:
    path=Path(d)
    scene=path/'copy.alaya'
    g=read_scene(src)
    write_scene(g,scene)
    assert read_scene(scene)==g
    for a,b in [('version 0.3','version 0.2'),('iso 1','iso 0'),
                ('super 4','super 1'),('scale 2.35','scale -1')]:
        scene.write_text(src.read_text().replace(a,b))
        try: read_scene(scene)
        except ValueError: continue
        raise AssertionError(b)
    scene.write_text('''(scene (version 0.3)
      (camera (from 0 6 3)(at 0 0 0)(up 0 0 1)(fov 35))
      (render (height 64)(spp 1)(depth 1))
      (material "m" (color 1 1 1)(roughness .5)(metallic 0))
      (light "key" (position 1 2 3)(color 1 1 1)(intensity 2))
      (object "back" (material "m")(offset 0 0 -2)(sdf (sphere (radius 1))))
      (object "b" (material "m")(blob (iso 1)
         (ball (pos 0 0 0)(scale 1 1 1)(weight 2))))
      (instance "other" (source "b")(offset 5 0 0)(scale 2)))''')
    inc,_=compile_graph(read_scene(scene),generate,vec,num)
    (path/'field.inc').write_text(inc)
    (path/'check.cpp').write_text('''
#include "geometry.hpp"
#include "path.h"
#include <cassert>
int main(){
  for(int i=0;i<=100;i++){
    double x=i/100.;
    double ref=1+x*(-2.444444+x*(1.888889-.444444*x));
    assert(fabs(Ball::kernel(x)-ref)<2e-6);
  }
  assert(Ball::kernel(2)==0);
  F o{0,0,3},d{0,0,-1};
  Hit h=intersectScene({},o,d,10,false);
  assert(h.index==sdfIndex && h.v==1 && h.u==0);
  float radius=3-h.dist;
  assert(fabs(2*Ball::kernel(radius*radius)-1)<.0001);
  assert(blobFields[0].normal(o+d*h.dist).z>.999);
  assert(intersectScene({},o,d,h.dist-.001,true).index<0);
  assert(intersectScene({},o,d,h.dist+.001,true).v==1);
  assert(fabs(intersectScene({},F{},d,10,false).dist-radius)<.0001);
  Hit scaled=intersectScene({},{5,0,3},d,10,false);
  assert(scaled.u==1 && fabs(scaled.dist-(3-2*radius))<.0001);
  Primitive p{{-2,-2,1},{4,0,0},{0,4,0},1};
  Bounds b{{-2,-2,-1},{2,2,2},0,1,-1,-1};
  Scene s{&p,&b};
  assert(intersectScene(s,o,d,10,false).index==0);
  p.a.z=0;
  assert(intersectScene(s,o,d,10,false).v==1);
  auto tr=blobFields[0].tr;
  Ball a{{-.55f,0,0},{1,1,1},{2,2,2},2},c=a;
  c.center.x=.55f;
  float t=10;
  assert(!BlobField(tr,1,{a}).trace(o,d,0,t));
  assert(BlobField(tr,1,{a,c}).trace(o,d,0,t));
  c=a; c.weight=-2; t=10;
  assert(!BlobField(tr,1,{a,c}).trace({-.55f,0,3},d,0,t));
  vector<Ball> balls;
  for(int i=-2;i<=2;i++) for(int j=-2;j<=2;j++){
    a.center={i*1.3f,j*1.3f,0};
    balls.push_back(a);
  }
  BlobField tree(tr,1,balls);
  assert(tree.cells.size()>1);
  vector<int> ids;
  for(int i=0;i<25;i++) ids.push_back(i);
  for(int i=-30;i<=30;i++){
    F start{i*.1f,.1f,3};
    float x=10,y=10;
    bool fast=tree.trace(start,d,0,x);
    bool slow=tree.bracket(start,d,ids,.00009f,10,y);
    assert(fast==slow && fabs(x-y)<.0001);
  }
  // All eight ray directions against an unsplit reference, including signed fields.
  unsigned state=73;
  auto rnd=[&](){state=1664525u*state+1013904223u;return float(state>>8)/16777216.f;};
  balls.clear();ids.clear();
  for(int i=0;i<112;++i){
    a.center={rnd()*6-3,rnd()*6-3,rnd()*6-3};
    a.radii={.35f+rnd(),.45f+rnd(),.5f+rnd()};
    a.weight=i%9==0?-1.5f:3.f;
    a.exponent=i%3==0?F{4,2,3}:F{2,2,2};
    ids.push_back(i);balls.push_back(a);
  }
  BlobField mixed(tr,1,balls);
  for(int i=0;i<1024;i++){
    F dir=norm(F{rnd()*2-1,rnd()*2-1,rnd()*2-1});
    F start=F{rnd()*5-2.5f,rnd()*5-2.5f,rnd()*5-2.5f}-dir*7;
    float x=14,y=14;
    bool fast=mixed.trace(start,dir,0,x);
    bool slow=mixed.bracket(start,dir,ids,.00009f,14,y);
    assert(fast==slow && fabs(x-y)<.0001f);
  }
  // More active balls than the small-list buffer. The last one supplies the hit.
  a.center={0,0,0};a.radii={1,1,1};a.exponent={2,2,2};a.weight=.001f;
  balls.assign(96,a);balls.back().weight=3;
  t=10;
  assert(BlobField(tr,1,balls).trace(o,d,0,t));
  // A single large field, with a dense cluster that needs more than six levels.
  balls.clear();
  for(int i=0;i<100000;i++){
    a.center={float(i%100),float(i/100%100),float(i/10000)};
    a.radii={.12f,.12f,.12f};a.weight=3;
    balls.push_back(a);
  }
  balls.back().center={450,450,450};
  BlobField large(tr,1,std::move(balls));
  assert(large.maxDepth>6);
  float smallest=large.cells[0].half;
  for(auto &cell:large.cells) smallest=min(smallest,cell.half);
  assert(smallest<large.cells[0].half/64);
  t=100;
  assert(large.trace({20,20,12},d,0,t) && t>2.87f && t<3);
  assert(large.normal({20,20,9.08f}).z>.99f);
  t=100;
  assert(!large.trace({20.5f,20.5f,12},d,0,t));

}
''')
    exe=path/'check'
    subprocess.run(['c++','-std=c++17','-O2','-DALAYA_SDF','-iquote','.','-I'+d,path/'check.cpp','-o',exe],check=True)
    subprocess.run([exe],check=True)
print('PASS Wyvill, fusion, signed weights, placement, mixed visibility, octree and graph I/O')
