#pragma once
#include <dlfcn.h>
#include "dr_shader.h"
#include "dr_noise.inc"

extern "C" {
DRSTF stf{};
}

namespace dr {
enum Kind { plain, wood, marble, brick, ceramic };
struct Binding { Kind kind; double scale; int axis; };
#include "bindings.inc"
using Function = void (*)();
struct Shader { Function init, run; };
static Shader shader[5]{};
struct State {
    DRSGV globals{};
    double storage[32][4]{};
    double *args[32]{};
    Scene scene{};
    F origin{}, normal{};
    State() {
        for (int i=0;i<32;++i) args[i]=storage[i];
        globals.surfaceArgs=args;
    }
};
static thread_local State state;

inline void put(double *out,F a) {
    out[0]=a.x; out[1]=a.y; out[2]=a.z;
}
inline F read(const double *v) { return {float(v[0]),float(v[1]),float(v[2])}; }
inline double light(double index) {
    const auto &lamp=emitters.at(size_t(index));
    F delta=lamp.point ? lamp.v-state.origin : lamp.v*(-1.f);
    float r2=fmax(dp(delta,delta),1e-8f);
    F l=norm(delta);
    put(state.globals.L,l);
    bool visible=dp(l,state.normal)>0 &&
        intersectScene(state.scene,state.origin,l,lamp.point?sqrt(r2):1e8f,true).index<0;
    put(state.globals.Cl,visible ? lamp.power*(lamp.point?1.f/r2:1.f) : F{});
    return visible?1.:0.;
}
inline void setup(const char *path) {
    noise_init();
    stf.ambient=[](double *out){put(out,{1,1,1});};
    stf.diffuse=[](double *out,double *){put(out,{});};
    stf.specular=[](double *out,double *,double *,double){put(out,{});};
    stf.lightcount=[](){return double(emitters.size());};
    stf.lightsel=light;
    stf.dot=[](double *a,double *b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];};
    stf.normalize=[](double *out,double *v){put(out,norm(read(v)));};
    stf.faceforward=[](double *out,double *n,double *i){
        put(out,read(n)*(stf.dot(n,i)>0?-1.f:1.f));
    };
    stf.clamp=[](double x,double a,double b){return std::clamp(x,a,b);};
    stf.smoothstep=[](double a,double b,double x){
        if (a==b) return x>=a?1.:0.;
        double t=std::clamp((x-a)/(b-a),0.,1.);
        return t*t*(3-2*t);
    };
    stf.mix=[](double *out,double *a,double *b,double t){
        for(int i=0;i<3;++i) out[i]=a[i]+(b[i]-a[i])*t;
    };
    stf.makecolor=[](double *out,double x,double y,double z){
        out[0]=x; out[1]=y; out[2]=z;
    };
    stf.xcomp=[](double *a){return a[0];};
    stf.ycomp=[](double *a){return a[1];};
    stf.zcomp=[](double *a){return a[2];};
    stf.comp=[](double *a,double i){return a[int(i)];};
    stf.floor=std::floor; stf.sqrt=std::sqrt; stf.pow=std::pow;
    stf.abs=std::fabs; stf.max=std::fmax; stf.min=std::fmin;
    stf.fnoisef=[](double x){return .5*(1+perlin3(x,.5,.5));};
    stf.fnoisep=[](double *v){return .5*(1+perlin3(v[0],v[1],v[2]));};
    stf.pnoisep=[](double *out,double *v){
        const double x=v[0],y=v[1],z=v[2];
        out[0]=.5*(1+perlin3(x,y,z));
        out[1]=.5*(1+perlin3(x+17.3,y,z));
        out[2]=.5*(1+perlin3(x,y+31.7,z));
    };
    stf.cnoisep=stf.pnoisep;
    stf.turbulence=[](double *p,double count){
        double value=0,frequency=1;
        for(int i=0;i<count;++i,frequency*=2)
            value+=fabs(perlin3(p[0]*frequency,p[1]*frequency,p[2]*frequency))/frequency;
        return value;
    };
    void *core=dlopen(path,RTLD_NOW|RTLD_LOCAL);
    if(!core) throw runtime_error(dlerror());
    const char *names[]={"plain","wood","marble","brick","ceramic"};
    for(auto binding:bindings) {
        int k=binding.kind;
        if(!k || shader[k].run) continue;
        string name=names[k];
        auto init=Function(dlsym(core,("_init_"+name).c_str()));
        auto run=Function(dlsym(core,("_shader_"+name).c_str()));
        if(!init || !run) throw runtime_error("Missing DR shader "+name);
        shader[k]={init,run};
        cerr<<"DR loaded "<<name<<"\n";
    }
}
inline F evaluate(Binding binding,Scene scene,F p,F n,F d,F color) {
    sqm_dr_sgv_set(&state.globals);
    state.origin=p+n*.00045f;
    state.normal=n;
    state.scene=scene;
    put(state.globals.P,p); put(state.globals.Pg,p*float(binding.scale));
    put(state.globals.I,d); put(state.globals.N,n); put(state.globals.Ng,n);
    put(state.globals.Cs,color); put(state.globals.Os,{1,1,1}); put(state.globals.Ci,{});
    auto program=shader[binding.kind];
    program.init();
    auto args=state.args;
    if(binding.kind==wood) {
        args[4][0]=11;
        put(args[5],color*1.21f);
        put(args[6],color*.72f);
        if(binding.axis==2) put(state.globals.Pg,F{p.z,p.x,p.y}*float(binding.scale));
    } else if(binding.kind==marble) {
        put(args[7],color*.13f);
    } else if(binding.kind==brick) {
        put(args[2],color);
        put(args[3],{.52f,.392f,.285f});
        args[8][0]=.58; args[9][0]=.195; args[10][0]=.024;
        // DR axis zero maps (z,y). For a Z-up side wall use (y,z).
        if(binding.axis==0) {
            put(state.globals.Pg,F{p.y,p.z,p.x}*float(binding.scale));
            args[12][0]=2;
        } else args[12][0]=binding.axis;
    } else {
        args[0][0]=0; args[1][0]=0; args[2][0]=.48;
        args[3][0]=.22; args[5][0]=0;
    }
    program.run();
    return read(state.globals.Ci);
}
}
