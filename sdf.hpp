// CPU-only Alaya 3.0. Distances must be conservative in world units.
inline float length3(F p){return sqrtf(dp(p,p));}
inline float sdBox(F p,F b){
  F q{fabsf(p.x)-b.x,fabsf(p.y)-b.y,fabsf(p.z)-b.z};
  return length3({max(q.x,0.f),max(q.y,0.f),max(q.z,0.f)})
       + min(0.f,max(q.x,max(q.y,q.z)));
}
inline float sdCapsule(F p,F b){
  return length3(p-b*sat(dp(p,b)/max(1e-20f,dp(b,b))));
}
inline float sdTorus(F p,float r){return hypotf(hypotf(p.x,p.z)-r,p.y);}
inline float sdMin(float a,float b,float k){
  float h=max(k-fabsf(a-b),0.f);
  return min(a,b)-.25f*h*h/k;
}
struct Placement {
  F offset,x,y,z;
  float scale;
  int material;
  F rotate(F p) const {return {dp(x,p),dp(y,p),dp(z,p)};}
  F local(F p) const {
    F d=p-offset;
    return (x*d.x+y*d.y+z*d.z)*(1.f/scale);
  }
};
struct GraphMat {F color; float rough,metal,ior;};
struct Emitter {F v,power; int point;};
struct Implicit {
  Placement tr;
  float radius;
  float (*eval)(F);
  float distance(F p) const {return eval(tr.local(p))*tr.scale;}
};
#include "blob.hpp"
#include "field.inc"
constexpr int sdfIndex=2147483647;
#ifdef ALAYA_GRAPH
inline F fieldNormal(F p,int id){
  auto field=[&](F x){return implicits[id].distance(x);};
#else
inline F fieldNormal(F p){
#endif
  constexpr float e=.00015f;
  F x{e,0,0},y{0,e,0},z{0,0,e};
  return norm({field(p+x)-field(p-x),field(p+y)-field(p-y),field(p+z)-field(p-z)});
}
inline Hit march(F o,F d,Hit other){
#ifdef ALAYA_GRAPH
  for(size_t id=0;id<implicits.size();++id){
    const auto &obj=implicits[id];
    F fieldCenter=obj.tr.offset;
    float fieldRadius=obj.radius;
    auto field=[&](F p){return obj.distance(p);};
#else
  {
    constexpr int id=0;
#endif
  F q=o-fieldCenter;
  float b=dp(q,d), h=b*b-dp(q,q)+fieldRadius*fieldRadius;
  if(h>=0){
  float end=min(other.dist,-b+sqrtf(h));
  float t=max(.00009f,-b-sqrtf(h));
  for(int i=0;i<384 && t<end;i++){
    float step=fabsf(field(o+d*t));
    if(step<.000075f) {other={sdfIndex,t,float(id),0}; break;}
    t+=step*.94f;
  }
  }
  }
#ifdef ALAYA_GRAPH
  // Implicit hits share the sentinel. v=1 denotes a density field, u its index.
  for(size_t i=0;i<blobFields.size();++i){
    const auto &f=blobFields[i];
    float best=other.dist;
    F dir=(f.tr.x*d.x+f.tr.y*d.y+f.tr.z*d.z)*(1.f/f.tr.scale);
    if(f.trace(f.tr.local(o),dir,0,best)) other={sdfIndex,best,float(i),1};
  }
#endif
  return other;
}
