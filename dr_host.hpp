// CPU host for dr_sbcl surface shaders: loads shader.core files at run time and
// answers the calls they make through SQM's stf table. Included inside namespace drl.
struct CoreParam { const char *name; int size; double value[3]; };
struct CoreMaterial {
  int slot;
  const char *shader;
  const CoreParam *params;
  int count;
  double scale;
  int axes[3];
};
struct CoreBump { int slot; const char *shader; const CoreParam *params; int count; };
struct CoreDisplacement { int slot; const char *shader; const CoreParam *params; int count; double amplitude, lipschitz; };
#include "drcore.inc"

using Entry = void (*)();
struct Loaded {
  Entry init = nullptr, run = nullptr;
  const CoreParam *params = nullptr;
  int count = 0;
  int index[DR_MAX_SURF_ARGS] = {};
  double scale = 1.;
  int axes[3] = {0, 1, 2};
};
using DisplacementFn = double (*)(const double *, double **);
struct LoadedDisplacement {
  Entry init = nullptr;
  DisplacementFn eval = nullptr;
  const CoreParam *params = nullptr;
  int count = 0;
  int index[DR_MAX_SURF_ARGS] = {};
  double amplitude = 0, lipschitz = 0;
};
struct DisplacementStorage {
  double values[DR_MAX_SURF_ARGS][4]{};
  double *args[DR_MAX_SURF_ARGS]{};
  bool initialized=false;
  DisplacementStorage(){for(int i=0;i<DR_MAX_SURF_ARGS;i++) args[i]=values[i];}
};
static std::vector<Loaded> loadedShaders;   // by material slot
static std::vector<Loaded> loadedBumps;
static std::vector<LoadedDisplacement> loadedDisplacements;

struct HostState {
  DRSGV globals{};
  double storage[DR_MAX_SURF_ARGS][4]{};
  double *args[DR_MAX_SURF_ARGS]{};
  std::vector<DisplacementStorage> displacementStorage;
  Context *context = nullptr;
  HostState() {
    for (int i = 0; i < DR_MAX_SURF_ARGS; i++) args[i] = storage[i];
    globals.surfaceArgs = args;
    globals.displacementArgs = args;
    globals.volumeArgs = args;
  }
};
static thread_local HostState host;
// A surface shader reaches volumes through its shadow rays while it still uses host.
static thread_local HostState volumeHost;

struct In {   // double[3] from the core -> float[3] for the shared runtime
  Float v[3];
  In(const double *p) : v{Float(p[0]), Float(p[1]), Float(p[2])} {}
  operator Float *() { return v; }
};
inline void give(double *o, const Float *a) { o[0] = a[0]; o[1] = a[1]; o[2] = a[2]; }
inline void unsupported(const char *name) {
  static std::atomic<bool> told{false};
  if (!told.exchange(true)) cerr << "DR function " << name << " is not supported in Alaya; it returns zero\n";
}

inline void setupTable() {
  stf.ambient = [](double *o) { Float t[3]; ambient_(host.context, t); give(o, t); };
  stf.diffuse = [](double *o, double *n) { Float t[3]; diffuse_(host.context, t, In(n)); give(o, t); };
  stf.specular = [](double *o, double *n, double *v, double r) {
    Float t[3]; specular_(host.context, t, In(n), In(v), float(r)); give(o, t);
  };
  stf.phong = [](double *o, double *n, double *v, double size) {
    Float t[3]; phong_(host.context, t, In(n), In(v), float(size)); give(o, t);
  };
  stf.trace = [](double *o, double *p, double *d, double *hit) {
    Float t[3]; trace_(host.context, t, In(p), In(d), nullptr); give(o, t);
    if (hit) *hit = 0;
  };
  stf.lightcount = []() { return double(lightcount_(host.context)); };
  stf.lightsel = [](double j) {
    const double visible = lightsel_(host.context, float(j));
    give(host.globals.L, host.context->L);
    give(host.globals.Cl, host.context->Cl);
    return visible;
  };
  stf.links = [](double *o, double *, double *, double *, double *) { unsupported("links"); o[0] = o[1] = o[2] = 0; };
  stf.pbr = [](double *o, double *, double *, double, double, double *, double, double) {
    unsupported("pbr"); o[0] = o[1] = o[2] = 0;
  };
  stf.pbrenv = [](double *o, double *, double *, double, double *) { unsupported("pbrenv"); o[0] = o[1] = o[2] = 0; };
  stf.texture = [](double *o, char *, double, double) { unsupported("texture"); o[0] = o[1] = o[2] = 0; return 0; };
  stf.bump = [](double *o, char *, double *, double *, double *) { unsupported("bump"); o[0] = o[1] = o[2] = 0; return 0; };
  stf.environment = [](double *o, char *, double *) { unsupported("environment"); o[0] = o[1] = o[2] = 0; return 0; };
  stf.illuminate = [](double *, double *, double) { return 0; };
  stf.solar = [](double *, double) { return 0; };
  stf.shadow = [](double *) { return 1.; };
  stf.occlusion = [](double *, double *, double, double, double) { return 0.; };
  stf.occlusion_set = [](double *, double *, double, double, double, char *) { return 0.; };
  stf.curvature = [](double) { return 0.; };

  stf.sin = [](double x) { return std::sin(x); };
  stf.cos = [](double x) { return std::cos(x); };
  stf.tan = [](double x) { return std::tan(x); };
  stf.asin = [](double x) { return std::asin(std::clamp(x, -1., 1.)); };
  stf.acos = [](double x) { return std::acos(std::clamp(x, -1., 1.)); };
  stf.atan = [](double x) { return std::atan(x); };
  stf.atan2 = [](double y, double x) { return std::atan2(y, x); };
  stf.radians = [](double x) { return x * 3.14159265358979323846 / 180; };
  stf.degrees = [](double x) { return x * 180 / 3.14159265358979323846; };
  stf.sqrt = [](double x) { return std::sqrt(x < 0 ? 0 : x); };
  stf.pow = [](double x, double y) { return std::pow(x, y); };
  stf.exp = [](double x) { return std::exp(x); };
  stf.log = [](double x) { return x > 0 ? std::log(x) : -1e10; };
  stf.mod = [](double x, double y) { return y != 0 ? std::fmod(x, y) : 0.; };
  stf.abs = [](double x) { return std::fabs(x); };
  stf.sign = [](double x) { return x > 0 ? 1. : x < 0 ? -1. : 0.; };
  stf.min = [](double x, double y) { return x < y ? x : y; };
  stf.max = [](double x, double y) { return x > y ? x : y; };
  stf.clamp = [](double x, double a, double b) { return x < a ? a : x > b ? b : x; };
  stf.ceiling = [](double x) { return std::ceil(x); };
  stf.floor = [](double x) { return std::floor(x); };
  stf.round = [](double x) { return std::floor(x + .5); };
  stf.step = [](double e, double x) { return x < e ? 0. : 1.; };
  stf.smoothstep = [](double a, double b, double x) {
    double t = (x - a) / (b - a);
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    return t * t * (3 - 2 * t);
  };

  stf.fnoisef = [](double x) { return double(fnoisef_(nullptr, float(x))); };
  stf.pnoisef = [](double *o, double x) { Float t[3]; pnoisef_(nullptr, t, float(x)); give(o, t); };
  stf.cnoisef = stf.pnoisef;
  stf.fnoisep = [](double *p) { return double(fnoisep_(nullptr, In(p))); };
  stf.pnoisep = [](double *o, double *p) { Float t[3]; pnoisep_(nullptr, t, In(p)); give(o, t); };
  stf.cnoisep = stf.pnoisep;
  stf.turbulence = [](double *p, double n) { return double(turbulence_(nullptr, In(p), float(n))); };
  stf.vnoise = [](double *p) { return noise_value3(p[0], p[1], p[2]); };
  stf.vfbm = [](double *p, double n) { return noise_fbm3(p[0], p[1], p[2], octaveCount(float(n))); };

  stf.makecolor = [](double *o, double x, double y, double z) { o[0] = x; o[1] = y; o[2] = z; };
  stf.xcomp = [](double *p) { return p[0]; };
  stf.ycomp = [](double *p) { return p[1]; };
  stf.zcomp = [](double *p) { return p[2]; };
  stf.setxcomp = [](double *p, double v) { p[0] = v; };
  stf.setycomp = [](double *p, double v) { p[1] = v; };
  stf.setzcomp = [](double *p, double v) { p[2] = v; };
  stf.comp = [](double *c, double i) { return c[i < 1 ? 0 : i < 2 ? 1 : 2]; };
  stf.setcomp = [](double *c, double i, double v) { if (i >= 0 && i < 3) c[int(i)] = v; };
  stf.dot = [](double *a, double *b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; };
  stf.cross = [](double *o, double *a, double *b) {
    const double x = a[1] * b[2] - a[2] * b[1], y = a[2] * b[0] - a[0] * b[2], z = a[0] * b[1] - a[1] * b[0];
    o[0] = x; o[1] = y; o[2] = z;
  };
  stf.length = [](double *a) { return std::sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]); };
  stf.distance = [](double *a, double *b) {
    const double x = a[0] - b[0], y = a[1] - b[1], z = a[2] - b[2];
    return std::sqrt(x * x + y * y + z * z);
  };
  stf.normalize = [](double *o, double *a) { Float t[3]; normalize_(nullptr, t, In(a)); give(o, t); };
  stf.faceforward = [](double *o, double *n, double *i) { Float t[3]; faceforward_(nullptr, t, In(n), In(i)); give(o, t); };
  stf.reflect = [](double *o, double *i, double *n) { Float t[3]; reflect_(nullptr, t, In(i), In(n)); give(o, t); };
  stf.refract = [](double *o, double *i, double *n, double eta) {
    Float t[3]; refract_(nullptr, t, In(i), In(n), float(eta)); give(o, t);
  };
  stf.mix = [](double *o, double *a, double *b, double w) {
    for (int k = 0; k < 3; k++) o[k] = a[k] + (b[k] - a[k]) * w;
  };
  // Every coordinate space is world space here.
  stf.transform = [](double *o, char *, double *p) { const double x = p[0], y = p[1], z = p[2]; o[0] = x; o[1] = y; o[2] = z; };
  stf.camera = [](double *o, double *p) { const double x = p[0], y = p[1], z = p[2]; o[0] = x; o[1] = y; o[2] = z; };
  stf.world = stf.camera;
  stf.object = stf.camera;
  stf.depth = [](double *p) { return double(depth_(host.context, In(p))); };
}

// DR_CORE lists the core files, separated by ':'. The first one that has a shader wins.
inline void load(const char *paths) {
  if (!paths || !*paths) throw runtime_error("Missing DR_CORE");
  setupTable();
  std::vector<void *> cores;
  std::istringstream list(paths);
  for (string path; std::getline(list, path, ':');) {
    if (path.empty()) continue;
    void *core = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
    if (!core) throw runtime_error(dlerror());
    cores.push_back(core);
  }
  auto loadEntry = [&](int slot, const char *shader, const CoreParam *params, int count,
                       double scale, const int *axes,
                       const char *expected, std::vector<Loaded> &destination) {
    const string name = shader;
    Loaded entry;
    using Text = char *(*)();
    Text key = nullptr, symbols = nullptr, classes = nullptr;
    for (void *core : cores) {
      entry.run = Entry(dlsym(core, ("_shader_" + name).c_str()));
      if (!entry.run) continue;
      entry.init = Entry(dlsym(core, ("_init_" + name).c_str()));
      key = Text(dlsym(core, ("_key_" + name).c_str()));
      symbols = Text(dlsym(core, ("_sym_" + name).c_str()));
      classes = Text(dlsym(core, ("_cls_" + name).c_str()));
      break;
    }
    if (!entry.run || !entry.init || !key || !symbols || !classes)
      throw runtime_error("DR shader " + name + " is not in " + paths);
    if (string(key()) != expected) throw runtime_error("DR shader " + name + " is not a " + expected + " shader");
    std::vector<string> names, types;
    std::istringstream symbolStream(symbols()), classStream(classes());
    for (string word; symbolStream >> word;) names.push_back(word);
    for (string word; classStream >> word;) types.push_back(word);
    if (names.size() != types.size() || names.size() > DR_MAX_SURF_ARGS)
      throw runtime_error("Invalid parameter metadata in DR shader " + name);
    for (int i = 0; i < count; i++) {
      const CoreParam &param = params[i];
      const auto found = std::find(names.begin(), names.end(), param.name);
      if (found == names.end()) {
        string known;
        for (const string &n : names) known += " " + n;
        throw runtime_error("DR shader " + name + " has no parameter " + param.name + "; it has" + known);
      }
      const string &type = types[found - names.begin()];
      if (type == "s" || param.size != (type == "f" ? 1 : 3))
        throw runtime_error("Wrong value for parameter " + string(param.name) + " of DR shader " + name);
      entry.index[i] = int(found - names.begin());
    }
    entry.params=params; entry.count=count; entry.scale=scale;
    if (axes) for (int k=0;k<3;k++) entry.axes[k]=axes[k];
    if (destination.size() <= size_t(slot)) destination.resize(slot + 1);
    destination[slot] = entry;
    cerr << "DR " << name << " loaded\n";
  };
  for (const CoreMaterial &m : coreMaterials)
    if (m.slot >= 0) loadEntry(m.slot, m.shader, m.params, m.count, m.scale, m.axes, "surface", loadedShaders);
  for (const CoreBump &m : coreBumps)
    if (m.slot >= 0) loadEntry(m.slot, m.shader, m.params, m.count, 1., nullptr, "bump", loadedBumps);
  for (const CoreBump &m : coreVolumes)   // slots after the materials
    if (m.slot >= 0) loadEntry(m.slot, m.shader, m.params, m.count, 1., nullptr, "volume", loadedShaders);
  for (const CoreDisplacement &m : coreDisplacements) {
    if (m.slot < 0) continue;
    const string name=m.shader;
    LoadedDisplacement entry;
    using Text=char *(*)();
    Text key=nullptr,symbols=nullptr,classes=nullptr;
    for(void *core:cores){
      entry.eval=DisplacementFn(dlsym(core,("_dispfield_"+name).c_str()));
      if(!entry.eval) continue;
      entry.init=Entry(dlsym(core,("_init_"+name).c_str()));
      key=Text(dlsym(core,("_key_"+name).c_str()));
      symbols=Text(dlsym(core,("_sym_"+name).c_str()));
      classes=Text(dlsym(core,("_cls_"+name).c_str()));
      break;
    }
    if(!entry.eval||!entry.init||!key||!symbols||!classes)
      throw runtime_error("DR displacement shader "+name+" is not in "+paths);
    if(string(key())!="displacement") throw runtime_error("DR shader "+name+" is not a displacement shader");
    std::vector<string> names,types;
    std::istringstream symbolStream(symbols()),classStream(classes());
    for(string word;symbolStream>>word;) names.push_back(word);
    for(string word;classStream>>word;) types.push_back(word);
    if(names.size()!=types.size()||names.size()>DR_MAX_SURF_ARGS)
      throw runtime_error("Invalid parameter metadata in DR displacement shader "+name);
    for(int i=0;i<m.count;i++){
      const CoreParam &param=m.params[i];
      const auto found=std::find(names.begin(),names.end(),param.name);
      if(found==names.end()) throw runtime_error("DR shader "+name+" has no parameter "+param.name);
      const string &type=types[found-names.begin()];
      if(type=="s"||param.size!=(type=="f"?1:3))
        throw runtime_error("Wrong value for parameter "+string(param.name)+" of DR shader "+name);
      entry.index[i]=int(found-names.begin());
    }
    entry.params=m.params; entry.count=m.count; entry.amplitude=m.amplitude; entry.lipschitz=m.lipschitz;
    if(loadedDisplacements.size()<=size_t(m.slot)) loadedDisplacements.resize(m.slot+1);
    loadedDisplacements[m.slot]=entry;
    cerr<<"DR displacement "<<name<<" loaded\n";
  }
}

inline int shaderFor(int slot) {
  return slot >= 0 && size_t(slot) < loadedShaders.size() && loadedShaders[slot].run ? 0 : -1;
}

inline void run(int slot, Context *c) {
  const Loaded &entry = loadedShaders[slot];
  HostState &h = host;
  DRSGV &g = h.globals;
  h.context = c;
  give(g.Cs, c->Cs); give(g.Os, c->Os); give(g.P, c->P); give(g.Pg, c->Pg); give(g.Po, c->Po);
  give(g.N, c->N); give(g.Ng, c->Ng); give(g.I, c->I); give(g.E, c->E); give(g.Ci, c->Ci); give(g.Oi, c->Oi);
  g.u = c->u; g.v = c->v; g.s = c->s; g.t = c->t;
  g.pi = 3.141592653589793; g.ncomps = 3; g.enter = 1; g.alpha = 1;
  DRSGV *previous = sqm_dr_sgv_get();
  sqm_dr_sgv_set(&g);
  entry.init();
  for (int i = 0; i < entry.count; i++)
    for (int k = 0; k < entry.params[i].size; k++) h.args[entry.index[i]][k] = entry.params[i].value[k];
  const double q[3] = {g.Pg[0], g.Pg[1], g.Pg[2]};
  for (int k=0;k<3;k++) g.Pg[k] = q[entry.axes[k]] * entry.scale;
  entry.run();
  sqm_dr_sgv_set(previous);
  for (int k = 0; k < 3; k++) c->Ci[k] = Float(g.Ci[k]);
}

inline void runVolume(int slot, Context *c) {
  const Loaded &entry = loadedShaders[slot];
  HostState &h = volumeHost;
  DRSGV &g = h.globals;
  Context *outer = host.context;   // the shader table finds its context there
  host.context = c;
  give(g.P, c->P); give(g.Pg, c->Pg); give(g.Po, c->Po); give(g.Cl, c->Cl); give(g.Ci, c->Ci); give(g.Oi, c->Oi);
  g.u = c->u; g.v = c->v; g.s = 0; g.t = 0;
  g.pi = 3.141592653589793; g.ncomps = 3; g.enter = 1; g.alpha = 1;
  DRSGV *previous = sqm_dr_sgv_get();
  sqm_dr_sgv_set(&g);
  static thread_local std::vector<char> initialised;
  if (initialised.size() <= size_t(slot)) initialised.resize(slot + 1, 0);
  if (!initialised[slot]) { entry.init(); initialised[slot] = 1; }
  for (int i = 0; i < entry.count; i++)
    for (int k = 0; k < entry.params[i].size; k++) h.args[entry.index[i]][k] = entry.params[i].value[k];
  entry.run();
  sqm_dr_sgv_set(previous);
  host.context = outer;
  for (int k = 0; k < 3; k++) { c->Ci[k] = Float(g.Ci[k]); c->Cl[k] = Float(g.Cl[k]); }
  c->t = Float(g.t);
}

inline bool bumpFor(int slot) { return slot>=0 && size_t(slot)<loadedBumps.size() && loadedBumps[slot].run; }

inline float displacementAmplitude(int slot) {
  return slot>=0 && size_t(slot)<loadedDisplacements.size() && loadedDisplacements[slot].eval
       ? float(loadedDisplacements[slot].amplitude) : 0.f;
}
inline float displacementStepScale(int slot) {
  return slot>=0 && size_t(slot)<loadedDisplacements.size() && loadedDisplacements[slot].eval
       ? 1.f+float(loadedDisplacements[slot].amplitude*loadedDisplacements[slot].lipschitz) : 1.f;
}
inline float displacement(int slot,F p) {
  if(slot<0||size_t(slot)>=loadedDisplacements.size()||!loadedDisplacements[slot].eval) return 0.f;
  const LoadedDisplacement &entry=loadedDisplacements[slot];
  HostState &h=host; DRSGV &g=h.globals;
  Context local{}; h.context=&local;
  if(h.displacementStorage.size()<=size_t(slot)){
    h.displacementStorage.resize(slot+1);
    for(auto &state:h.displacementStorage)
      for(int k=0;k<DR_MAX_SURF_ARGS;k++) state.args[k]=state.values[k];
  }
  DisplacementStorage &storage=h.displacementStorage[slot];
  g.displacementArgs=storage.args; g.surfaceArgs=storage.args;
  g.P[0]=p.x; g.P[1]=p.y; g.P[2]=p.z;
  g.dispOut=0; g.pi=3.141592653589793; g.ncomps=3; g.enter=1;
  DRSGV *previous=sqm_dr_sgv_get();
  if(!storage.initialized){
    sqm_dr_sgv_set(&g); entry.init(); sqm_dr_sgv_set(previous);
    storage.initialized=true;
  }
  for(int i=0;i<entry.count;i++)
    for(int k=0;k<entry.params[i].size;k++) storage.args[entry.index[i]][k]=entry.params[i].value[k];
  const double point[3]={p.x,p.y,p.z};
  const double value=entry.eval(point,storage.args);
  return float(std::clamp(value,-1.,1.)*entry.amplitude);
}

inline bool bump(int slot, Context *c, F tangentU, F tangentV) {
  if (slot < 0 || size_t(slot) >= loadedBumps.size() || !loadedBumps[slot].run) return false;
  const Loaded &entry=loadedBumps[slot];
  HostState &h=host; DRSGV &g=h.globals; h.context=c;
  for(int i=0;i<DR_MAX_SURF_ARGS;i++) {
    h.storage[i][0]=h.storage[i][1]=h.storage[i][2]=h.storage[i][3]=0;
  }
  give(g.P,c->P); give(g.Pg,c->Pg); give(g.Po,c->Po); give(g.N,c->N); give(g.Ng,c->Ng);
  give(g.I,c->I); give(g.E,c->E);
  give(g.Cs,c->Cs); give(g.Os,c->Os); give(g.Ci,c->Ci); give(g.Oi,c->Oi);
  g.displacementArgs=h.args; g.surfaceArgs=h.args; g.pi=3.141592653589793; g.ncomps=3; g.enter=1; g.alpha=1;
  const Float tu[3]={tangentU.x,tangentU.y,tangentU.z}, tv[3]={tangentV.x,tangentV.y,tangentV.z};
  give(g.dPdu,tu); give(g.dPdv,tv); g.u=c->u; g.v=c->v; g.s=c->s; g.t=c->t; g.ncomps=3; g.enter=1;
  // DR's mod keeps the sign of its argument, so a pattern written for UVs
  // disappears below zero. A whole-number shift keeps s and t positive.
  constexpr double shift=4096;
  g.u+=shift; g.v+=shift; g.s+=shift; g.t+=shift;
  // init() writes the shader's defaults, so the scene's values go in after it.
  DRSGV *previous=sqm_dr_sgv_get(); sqm_dr_sgv_set(&g); entry.init();
  for(int i=0;i<entry.count;i++)
    for(int k=0;k<entry.params[i].size;k++) h.args[entry.index[i]][k]=entry.params[i].value[k];
  entry.run();
  sqm_dr_sgv_set(previous);
  for (int k=0;k<3;k++) c->N[k]=Float(g.N[k]);
  return true;
}
