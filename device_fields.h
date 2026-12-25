// Shared Metal / CUDA / host-reference implementation. All scene-specific
// values come from numeric accessors, with no host pointers or recursion.
struct DObject { F offset,x,y,z; float scale, radius; int slot,first,count; float iso;
  float dispAmp,dispLip,dispFreq,dispPhase,dispCrest,dispAngle,dispDetail; };
struct DLight { F v,power; int point; };
struct DMaterial { F color; float rough,metal,ior; };
FN float length3(F p){ return sqrt(dp(p,p)); }
FN float sdBox(F p,F b){
  F q{fabs(p.x)-b.x,fabs(p.y)-b.y,fabs(p.z)-b.z};
  return length3({fmax(q.x,0.f),fmax(q.y,0.f),fmax(q.z,0.f)})
       + fmin(0.f,fmax(q.x,fmax(q.y,q.z)));
}
FN float sdCapsule(F p,F b){return length3(p-b*sat(dp(p,b)/fmax(1e-20f,dp(b,b))));}
FN float sdTorus(F p,float r){
  float s=sqrt(p.x*p.x+p.z*p.z)-r;
  return sqrt(s*s+p.y*p.y);
}
FN float sdMin(float a,float b,float k){
  float h=fmax(k-fabs(a-b),0.f);
  return fmin(a,b)-.25f*h*h/k;
}
// INSERT_SCENE
FN DObject dFrameObject(Scene g,int id){
  DObject w=dObject(id);
#ifdef ALAYA_WAVE_BATCH
  if(D_DISPLACED && w.dispAmp>0.f){
    w.dispAmp=g.wave.amp; w.dispLip=g.wave.lip; w.dispFreq=g.wave.freq;
    w.dispPhase=g.wave.phase; w.dispCrest=g.wave.crest;
    w.dispAngle=g.wave.angle; w.dispDetail=g.wave.detail;
  }
#endif
  return w;
}
FN F dLocal(DObject w,F p){return (w.x*p.x+w.y*p.y+w.z*p.z)*(1.f/w.scale);}
FN float dPow(float x,float e){
  if(e==2.f)return x*x;
  if(e==4.f)return x*x*x*x;
  return pow(fabs(x),e);
}
FN float dMetric(F u,F e){return dPow(u.x,e.x)+dPow(u.y,e.y)+dPow(u.z,e.z);}
FN float dKernel(float q){
  float h=fmax(0.f,1.f-q);
  return h*h*(1.f-4.f/9.f*q);
}
FN F dUnit(DBall b,F p){
  F q=p-b.center;
  if(b.rotated) q={dp(b.x,q),dp(b.y,q),dp(b.z,q)};
  return {q.x/b.radii.x,q.y/b.radii.y,q.z/b.radii.z};
}
FN float dDensity(Scene g,DObject w,F p){
  float sum=0;
  for(int i=0;i<w.count;i++){
    DBall b=g.balls[g.ids[w.first+i]];
    sum+=b.weight*dKernel(dMetric(dUnit(b,p),b.exponent));
  }
  return sum;
}
FN float dDeriv(float x,float e,float r){return e*copysign(dPow(x,e-1.f),x)/r;}
FN_ONCE float dBlobDistance(Scene g,DObject w,F p){
  DCell c=g.cells[g.ids[w.first]];
  while(c.first>=0){
    F mid=c.center;
    c=g.cells[c.first+int(p.x>=mid.x)+2*int(p.y>=mid.y)+4*int(p.z>=mid.z)];
  }
  w.first=c.offset;w.count=c.count;
  float density=0.f;F grad={0,0,0};
  for(int i=0;i<w.count;i++){
    DBall b=g.balls[g.ids[w.first+i]];F u=dUnit(b,p),e=b.exponent,r=b.radii;
    float v=dMetric(u,e);if(v>=1.f)continue;
    density+=b.weight*dKernel(v);
    F q={dDeriv(u.x,e.x,r.x),dDeriv(u.y,e.y,r.y),dDeriv(u.z,e.z,r.z)};
    if(b.rotated)q=b.x*q.x+b.y*q.y+b.z*q.z;
    grad=grad+q*(b.weight*(1.f-v)*(22.f-12.f*v)/9.f);
  }
  return (w.iso-density)/fmax(length3(grad),1e-8f);
}
FN_ONCE float dDisplacement(DObject w,F p){
  if(w.dispAmp<=0.f)return 0.f;
  float a=w.dispAngle*.0174533f,ca=cos(a),sa=sin(a);
  float qx=ca*p.x-sa*p.z,qz=sa*p.x+ca*p.z,k=6.2831853f*w.dispFreq;
  float a2=w.dispDetail,a3=a2*.58f,a4=a2*.31f,ws=1.f+a2+a3+a4;
  float sig=sin(k*qx+w.dispPhase);
  sig+=a2*sin(k*1.63f*(.35f*qx+.94f*qz)+w.dispPhase*1.21f);
  sig+=a3*sin(k*2.41f*(-.72f*qx+.69f*qz)+w.dispPhase*.77f);
  sig+=a4*sin(k*3.77f*(.86f*qx-.51f*qz)+w.dispPhase*1.53f);
  sig/=ws;
  sig=(sig+w.dispCrest*sig*fabs(sig))/(1.f+w.dispCrest);
  float h=sat(.5f+.5f*sig);
  return w.dispAmp*fmin(1.f,fmax(-1.f,h));
}
FN float dDisplacedField(Scene g,DObject w,int id,F p){
  float base=w.count?dBlobDistance(g,w,p):dField(id,p);
  return base-dDisplacement(w,p);
}
// waterwave is bounded by [0,amp]. Outside the zero band the scan
// only needs the sign. Keep exact samples for normal differences.
FN float dScan(Scene g,DObject w,F p){
  float base=dBlobDistance(g,w,p);
  if(base < -.00008f || base > w.dispAmp+.00008f)return base;
  return base-dDisplacement(w,p);
}
FN float dGap(float x,float y){return fmax(0.f,fmax(fmin(x,y),-fmax(x,y)));}
FN bool dPossible(Scene g,DObject w,F start,F stop){
  float lower=0,upper=0;
  for(int i=0;i<w.count;i++){
    DBall b=g.balls[g.ids[w.first+i]];
    F u=dUnit(b,start),v=dUnit(b,stop),e=b.exponent;
    float nearQ,farQ=fmax(dMetric(u,e),dMetric(v,e));
    if(e.x==2 && e.y==2 && e.z==2){
      F dv=v-u;
      F q=u+dv*sat(-dp(u,dv)/fmax(1e-30f,dp(dv,dv)));
      nearQ=dp(q,q);
    }else nearQ=dMetric({dGap(u.x,v.x),dGap(u.y,v.y),dGap(u.z,v.z)},e);
    float x=b.weight*dKernel(nearQ),y=b.weight*dKernel(farQ);
    lower+=fmin(x,y); upper+=fmax(x,y);
  }
  return lower<=w.iso && upper>=w.iso;
}
FN float dCrossing(Scene g,DObject w,F o,F d,float a,float b){
  // Left-first binary subdivision. Only pending right endpoints are stored.
  float right[32];
  int top=0;
  for(;;){
    if(dPossible(g,w,o+d*a,o+d*b)){
      float m=(a+b)*.5f;
      if(b-a>.000025f && top<32 && m>a && m<b){
        right[top++]=b; b=m; continue;
      }
      float x=dDensity(g,w,o+d*a)-w.iso,y=dDensity(g,w,o+d*b)-w.iso;
      if((x<0)!=(y<0)||x==0||y==0)return m;
    }
    if(!top)return -1.f;
    a=b; b=right[--top];
  }
}
FN bool dSlab(float p,float d,float h,LOCAL float &a,LOCAL float &b){
  if(fabs(d)<1e-20f)return fabs(p)<=h;
  float x=(-h-p)/d,y=(h-p)/d;
  a=fmax(a,fmin(x,y)); b=fmin(b,fmax(x,y));
  return a<b;
}
FN_ONCE float dTree(Scene g,DObject w,F o,F d,float limit){
  // One pending sibling cursor per level. The host builder caps depth at 12.
  int pending[13],top=0,node=g.ids[w.first];
  int root=node;
  int mask=int(d.x<0.f)+2*int(d.y<0.f)+4*int(d.z<0.f);
  for(;;){
    DCell c=g.cells[node];
    F q=o-c.center;
    float a=.00009f,b=limit;
    if((c.first>=0 || c.count>0) && dSlab(q.x,d.x,c.halfSize,a,b)
       && dSlab(q.y,d.y,c.halfSize,a,b) && dSlab(q.z,d.z,c.halfSize,a,b)){
      if(c.first>=0){
        pending[top++]=c.first;
        node=c.first+mask;
        continue;
      }
      w.first=c.offset;w.count=c.count;
      float t=dCrossing(g,w,o,d,a,b);
      if(t>=0.f)return t;
    }
    // Child blocks start at root + 1 + 8*k.
    while(top){
      int next=++pending[top-1];
      int k=(next-root-1)&7;
      if(k){node=next-k+(k^mask);break;}
      --top;
    }
    if(!top)return -1.f;
  }
}
FN_ONCE Hit dTrace(Scene g,F origin,F ray,Hit hit,bool shadow){
  for(int i=0;i<D_OBJECTS;i++){
    DObject w=dFrameObject(g,i);
    F q=origin-w.offset;
    F o=dLocal(w,q),d=dLocal(w,ray);
    float t;
    if(D_BLOBS && w.count){
      if(D_DISPLACED && w.dispAmp>0.f){
        DCell root=g.cells[g.ids[w.first]];
#ifdef ALAYA_WAVE_BATCH
        // The static single-leaf tree was built without the host margin.
        root.halfSize+=w.dispAmp;
#endif
        float h=root.halfSize+w.dispAmp;
        F q=o-root.center;float a=.00009f,b=hit.dist;
        bool ok=dSlab(q.x,d.x,h,a,b)&&dSlab(q.y,d.y,h,a,b)&&dSlab(q.z,d.z,h,a,b);
        float speed=length3(d),stepLocal=fmax(.0001f,fmin(.05f,.25f/(1.f+w.dispAmp*w.dispLip)));
        if(!ok||speed<1e-20f)continue;
        int count=int(ceil((b-a)*speed/stepLocal));if(count<1)count=1;if(count>32768)count=32768;
        int firstSample=1,lastSample=count;
#ifdef ALAYA_WAVE_BATCH
        // Outside the unpadded cube density and gradient vanish. Keep the
        // original lattice and one neighbour on either side of the support.
        if(w.iso>1.e-6f){
          float entry=a,exitT=b;
          float support=g.cells[g.ids[w.first]].halfSize;
          if(!dSlab(q.x,d.x,support,entry,exitT) ||
             !dSlab(q.y,d.y,support,entry,exitT) ||
             !dSlab(q.z,d.z,support,entry,exitT))continue;
          firstSample=int(fmax(1.f,floor((entry-a)/(b-a)*count)-1.f));
          lastSample=int(fmin(float(count),ceil((exitT-a)/(b-a)*count)+1.f));
        }
#endif
        t=a;
        float prevT=a,prev=dScan(g,w,o+d*a);bool found=false;
        for(int s=firstSample;s<=lastSample&&!found;s++){
          float curT=a+(b-a)*(float(s)/count);F p=o+d*curT;
          float val=dScan(g,w,p);
          if((val<0.f)!=(prev<0.f)||fabs(val)<.000075f){
            float lo=prevT,hi=curT,fl=prev;
            for(int j=0;j<22;j++){float m=(lo+hi)*.5f;F mp=o+d*m;
              if(m==lo || m==hi)break;
              float fm=dScan(g,w,mp);
              if((fm<0.f)==(fl<0.f)){lo=m;fl=fm;}else hi=m;}
            t=(lo+hi)*.5f;found=true;break;
          }
          prevT=curT;prev=val;
        }
        if(!found)continue;
      }else t=dTree(g,w,o,d,hit.dist);
      if(t<0)continue;
    }else{
      float bound=w.radius+w.dispAmp*w.scale;
      float b=dp(q,ray),disc=b*b-dp(q,q)+bound*bound;
      if(disc<0)continue;
      t=fmax(.00009f,-b-sqrt(disc));
      float end=fmin(hit.dist,-b+sqrt(disc));
      if(t>=end)continue;
      bool found=false;
      if(D_DISPLACED && w.dispAmp>0.f){
        float lo=t,hi=end, speed=length3(d);
        float stepLocal=fmax(.0001f,fmin(.05f,.25f/(1.f+w.dispAmp*w.dispLip)));
        int count=int(ceil((hi-lo)*speed/stepLocal));if(count<1)count=1;if(count>32768)count=32768;
        float prevT=lo;F p=o+d*lo;float prev=dDisplacedField(g,w,i,p);
        found=false;
        for(int s=1;s<=count&&!found;s++){
          float curT=lo+(hi-lo)*(float(s)/count);p=o+d*curT;
          float val=dDisplacedField(g,w,i,p);
          if((val<0.f)!=(prev<0.f)||fabs(val)*w.scale<.000075f){
            float l=prevT,h=curT,fl=prev;
            for(int j=0;j<22;j++){float m=(l+h)*.5f;float fm=dDisplacedField(g,w,i,o+d*m);
              if((fm<0.f)==(fl<0.f)){l=m;fl=fm;}else h=m;}
            t=(l+h)*.5f;found=true;break;
          }
          prevT=curT;prev=val;
        }
      }else for(int k=0;k<384 && t<end;k++){
        float stepD=fabs(dField(i,o+d*t))*w.scale;
        if(stepD<.000075f){found=true;break;}
        t+=stepD*.94f;
      }
      if(!found)continue;
    }
    hit={2147483647,t,float(i),0};
    if(shadow)return hit;
  }
  return hit;
}
FN_ONCE F dNormal(Scene g,int id,F p){
  DObject w=dFrameObject(g,id);
  F q=dLocal(w,p-w.offset),n={0,0,0};
  if(D_DISPLACED && w.dispAmp>0.f){
    float eps=.00015f/w.scale;F x={eps,0,0},y={0,eps,0},z={0,0,eps};
    n={dDisplacedField(g,w,id,q+x)-dDisplacedField(g,w,id,q-x),
       dDisplacedField(g,w,id,q+y)-dDisplacedField(g,w,id,q-y),
       dDisplacedField(g,w,id,q+z)-dDisplacedField(g,w,id,q-z)};
    return norm({dp(w.x,n),dp(w.y,n),dp(w.z,n)});
  }
  if(D_BLOBS && w.count){
    DCell c=g.cells[g.ids[w.first]];
    while(c.first>=0){
      F mid=c.center;
      c=g.cells[c.first+int(q.x>=mid.x)+2*int(q.y>=mid.y)+4*int(q.z>=mid.z)];
    }
    w.first=c.offset; w.count=c.count;
    for(int i=0;i<w.count;i++){
      DBall b=g.balls[g.ids[w.first+i]];
      F u=dUnit(b,q),e=b.exponent,r=b.radii;
      float v=dMetric(u,e);
      if(v>=1.f)continue;
      F grad={dDeriv(u.x,e.x,r.x),dDeriv(u.y,e.y,r.y),dDeriv(u.z,e.z,r.z)};
      if(b.rotated)grad=b.x*grad.x+b.y*grad.y+b.z*grad.z;
      n=n+grad*(b.weight*(1.f-v)*(22.f-12.f*v)/9.f);
    }
  }else{
    float eps=.00015f/w.scale;
    F x={eps,0,0},y={0,eps,0},z={0,0,eps};
    n={dField(id,q+x)-dField(id,q-x),dField(id,q+y)-dField(id,q-y),dField(id,q+z)-dField(id,q-z)};
  }
  return norm({dp(w.x,n),dp(w.y,n),dp(w.z,n)});
}
