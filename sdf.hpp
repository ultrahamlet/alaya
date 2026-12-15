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
  float distance(F p) const {
    F q=tr.local(p);
    float d=eval(q);
#ifdef ALAYA_LISP_CORE
    d-=drl::displacement(tr.material,q);
#endif
    return d*tr.scale;
  }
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
#ifdef ALAYA_LISP_CORE
inline float blobDisplacedDistance(const BlobField &field,F local){
  return field.signedDistance(local)-drl::displacement(field.tr.material,local);
}
inline F blobDisplacedNormal(const BlobField &field,F world){
  constexpr float e=.0002f;
  F x{e,0,0},y{0,e,0},z{0,0,e};
  auto sample=[&](F p){return blobDisplacedDistance(field,field.tr.local(p))*field.tr.scale;};
  F grad{sample(world+x)-sample(world-x),sample(world+y)-sample(world-y),sample(world+z)-sample(world-z)};
  return norm(grad);
}
inline F blobNormal(const BlobField &field,F world){
  return drl::displacementAmplitude(field.tr.material)>0
       ? blobDisplacedNormal(field,world) : field.normal(world);
}
inline bool scanDisplacedBlob(const BlobField &field,F localOrigin,F localDirection,
                              float speed,float a,float b,float &hit){
  if(b<=a) return false;
  int slot=field.tr.material;
  float stepScale=drl::displacementStepScale(slot);
  float stepMin=max(.0001f,min(.05f,.25f/stepScale));
  float previousT=a,previousBase=field.signedDistance(localOrigin+localDirection*a);
  float previous=previousBase-drl::displacement(slot,localOrigin+localDirection*a);
  if(fabsf(previous)<.000075f){hit=a;return true;}
  for(int i=0;i<8192 && previousT<b;i++){
    float clearance=max(0.f,fabsf(previousBase)-field.displacementMargin);
    float advance=max(stepMin,min(.25f,.8f*clearance/stepScale));
    float t=min(b,previousT+advance/speed);
    F p=localOrigin+localDirection*t;
    float base=field.signedDistance(p);
    float value=base-drl::displacement(slot,p);
    if((value<0)!=(previous<0)||fabsf(value)<.000075f){
      float lo=previousT,hi=t,fl=previous;
      for(int k=0;k<22;k++){
        float mid=(lo+hi)*.5f;
        float fm=blobDisplacedDistance(field,localOrigin+localDirection*mid);
        if((fm<0)==(fl<0)){lo=mid;fl=fm;}else hi=mid;
      }
      hit=(lo+hi)*.5f;
      return true;
    }
    previousT=t; previous=value; previousBase=base;
  }
  return false;
}
inline bool scanDisplacedBlobUniform(const BlobField &field,F localOrigin,F localDirection,
                                     float speed,float a,float b,float &hit){
  if(b<=a) return false;
  int slot=field.tr.material;
  float stepLocal=max(.0001f,min(.05f,.25f/drl::displacementStepScale(slot)));
  int count=min(32768,max(1,int(ceilf((b-a)*speed/stepLocal))));
  float previousT=a,previous=blobDisplacedDistance(field,localOrigin+localDirection*a);
  if(fabsf(previous)<.000075f){hit=a;return true;}
  for(int i=1;i<=count;i++){
    float t=a+(b-a)*(float(i)/count);
    float value=blobDisplacedDistance(field,localOrigin+localDirection*t);
    if((value<0)!=(previous<0)||fabsf(value)<.000075f){
      float lo=previousT,hi=t,fl=previous;
      for(int k=0;k<22;k++){
        float mid=(lo+hi)*.5f;
        float fm=blobDisplacedDistance(field,localOrigin+localDirection*mid);
        if((fm<0)==(fl<0)){lo=mid;fl=fm;}else hi=mid;
      }
      hit=(lo+hi)*.5f;
      return true;
    }
    previousT=t; previous=value;
  }
  return false;
}
inline bool traceDisplacedBlob(const BlobField &field,F origin,F direction,float limit,
                               bool baseHit,float baseT,float &hit){
  const auto &root=field.cells[0];
  F localOrigin=field.tr.local(origin);
  F localDirection=(field.tr.x*direction.x+field.tr.y*direction.y+field.tr.z*direction.z)*(1.f/field.tr.scale);
  F q=localOrigin-root.center;
  float a=.00009f,b=limit;
  auto slab=[&](float p,float d){
    if(fabsf(d)<1e-20f) return fabsf(p)<=root.half;
    float x=(-root.half-p)/d,y=(root.half-p)/d;
    a=max(a,min(x,y)); b=min(b,max(x,y));
    return a<b;
  };
  if(!slab(q.x,localDirection.x)||!slab(q.y,localDirection.y)||!slab(q.z,localDirection.z)) return false;
  float speed=sqrtf(dp(localDirection,localDirection));
  if(speed<1e-20f) return false;
  // The metaball's gradient-normalized distance is useful for shading, but is
  // not a conservative distance bound. Adaptive steps based on it can jump
  // over the displaced surface at grazing angles. Scan the whole bounded ray
  // interval at a displacement-limited uniform step instead.
  (void)baseHit;
  (void)baseT;
  return scanDisplacedBlobUniform(field,localOrigin,localDirection,speed,a,b,hit);
}
inline bool traceDisplacedBlobReference(const BlobField &field,F origin,F direction,float limit,float &hit){
  const auto &root=field.cells[0];
  F localOrigin=field.tr.local(origin);
  F localDirection=(field.tr.x*direction.x+field.tr.y*direction.y+field.tr.z*direction.z)*(1.f/field.tr.scale);
  F q=localOrigin-root.center;
  float a=.00009f,b=limit;
  auto slab=[&](float p,float d){
    if(fabsf(d)<1e-20f) return fabsf(p)<=root.half;
    float x=(-root.half-p)/d,y=(root.half-p)/d;
    a=max(a,min(x,y)); b=min(b,max(x,y));
    return a<b;
  };
  if(!slab(q.x,localDirection.x)||!slab(q.y,localDirection.y)||!slab(q.z,localDirection.z)) return false;
  float speed=sqrtf(dp(localDirection,localDirection));
  return speed>1e-20f && scanDisplacedBlobUniform(field,localOrigin,localDirection,speed,a,b,hit);
}
#else
inline F blobNormal(const BlobField &field,F world){return field.normal(world);}
#endif
inline Hit march(F o,F d,Hit other){
#ifdef ALAYA_GRAPH
  for(size_t id=0;id<implicits.size();++id){
    const auto &obj=implicits[id];
    F fieldCenter=obj.tr.offset;
    float fieldRadius=obj.radius;
#ifdef ALAYA_LISP_CORE
    fieldRadius+=drl::displacementAmplitude(obj.tr.material)*obj.tr.scale;
#endif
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
#ifdef ALAYA_LISP_CORE
    step/=drl::displacementStepScale(obj.tr.material);
#endif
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
#ifdef ALAYA_LISP_CORE
    if(drl::displacementAmplitude(f.tr.material)>0){
#ifdef ALAYA_DISPLACEMENT_REFERENCE
      float displacedHit;
      if(traceDisplacedBlobReference(f,o,d,other.dist,displacedHit)) other={sdfIndex,displacedHit,float(i),1};
#else
      float baseT=best;
      bool baseHit=f.trace(f.tr.local(o),dir,0,baseT);
      float displacedHit;
      if(traceDisplacedBlob(f,o,d,other.dist,baseHit,baseT,displacedHit)) other={sdfIndex,displacedHit,float(i),1};
#endif
      continue;
    }
#endif
    if(f.trace(f.tr.local(o),dir,0,best)) other={sdfIndex,best,float(i),1};
  }
#endif
  return other;
}
