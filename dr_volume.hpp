#pragma once
#include <dlfcn.h>
#include <limits>
#include <sstream>
#include "dr_shader.h"
#include "noise.h"

extern "C" {
DRSTF stf{};
}

// Density baking runs on one thread. The DR core reads the SQM TLS pointer.
namespace drvolume {
using Entry = void (*)();
struct Field {
    DRSGV globals{};
    double values[DR_MAX_SURF_ARGS][4]{};
    double *arguments[DR_MAX_SURF_ARGS]{};
    Entry run = nullptr;
    void *handle = nullptr;

    Field() = default;
    Field(const Field &) = delete;
    Field &operator=(const Field &) = delete;
    ~Field() { if (handle) dlclose(handle); }

    void load(const std::string &name, const DRVolumeParam *params,
              size_t paramCount, bool legacyCloud = false, double time = 0.) {
        if (paramCount > DR_MAX_SURF_ARGS)
            throw runtime_error("Too many DR volume parameters: " + name);
        const char *path = getenv("DR_CORE");
        if (!path) throw runtime_error("Missing DR_CORE");
        handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
        if (!handle) throw runtime_error(dlerror());
        auto init = Entry(dlsym(handle, ("_init_" + name).c_str()));
        run = Entry(dlsym(handle, ("_shader_" + name).c_str()));
        using Metadata = char *(*)();
        auto key = Metadata(dlsym(handle, ("_key_" + name).c_str()));
        auto symbols = Metadata(dlsym(handle, ("_sym_" + name).c_str()));
        auto classes = Metadata(dlsym(handle, ("_cls_" + name).c_str()));
        if (!init || !run || !key || !symbols || !classes)
            throw runtime_error("DR volume shader or metadata missing: " + name);
        if (std::string(key()) != "volume")
            throw runtime_error("DR shader is not a volume shader: " + name);

        std::istringstream symbolStream(symbols()), classStream(classes());
        std::vector<std::string> paramNames;
        std::vector<char> paramTypes;
        std::string symbol, type;
        while (symbolStream >> symbol) {
            if (!(classStream >> type) || (type != "f" && type != "p" && type != "c"))
                throw runtime_error("Unsupported DR volume parameter class: " + symbol);
            paramNames.push_back(symbol);
            paramTypes.push_back(type[0]);
        }
        if (paramNames.size() > DR_MAX_SURF_ARGS || (classStream >> type))
            throw runtime_error("Invalid DR volume parameter metadata: " + name);
        std::array<size_t, DR_MAX_SURF_ARGS> indices{};
        for (size_t i = 0; i < paramCount; ++i) {
            const auto &param = params[i];
            const auto it = std::find(paramNames.begin(), paramNames.end(), param.name);
            if (it == paramNames.end())
                throw runtime_error("Unknown DR volume parameter: " + std::string(param.name));
            const size_t index = it - paramNames.begin();
            const int expected = paramTypes[index] == 'f' ? 1 : 3;
            if (param.size != expected)
                throw runtime_error("Wrong component count for DR volume parameter: " + std::string(param.name));
            if (std::any_of(param.velocity,param.velocity+3,[](double v) { return v!=0; })
                && paramTypes[index] != 'p')
                throw runtime_error("Motion requires a DR point parameter: "+std::string(param.name));
            indices[i] = index;
        }
        stf.vfbm = [](double *p, double n) {
            return noise_fbm3(p[0],p[1],p[2],std::clamp(int(n),1,12));
        };
        stf.smoothstep = [](double a, double b, double x) {
            double t = std::clamp((x-a)/(b-a),0.,1.);
            return t*t*(3-2*t);
        };
        stf.makecolor = [](double *out,double x,double y,double z) {
            out[0]=x; out[1]=y; out[2]=z;
        };
        for (int i=0;i<DR_MAX_SURF_ARGS;++i) arguments[i]=values[i];
        globals.volumeArgs=arguments;
        globals.enter=1;
        globals.pi=3.141592653589793;
        globals.ncomps=3;
        DRSGV *previous=sqm_dr_sgv_get();
        sqm_dr_sgv_set(&globals);
        init();
        sqm_dr_sgv_set(previous);
        for (size_t i = 0; i < paramCount; ++i) {
            const auto &param = params[i];
            double *value = values[indices[i]];
            for (int component = 0; component < param.size; ++component) {
                const double velocity = param.velocity[component];
                value[component] = param.values[component];
                if (velocity != 0)
                    value[component] += velocity*time;
                if (!std::isfinite(value[component]) || std::abs(value[component]) > 100000.)
                    throw runtime_error("Animated DR volume parameter out of range: "+std::string(param.name));
            }
            if (legacyCloud && std::string(param.name) == "PHASE") {
                for (int axis = 0; axis < 3; ++axis) {
                    const auto key = "DR_SHIFT_" + std::to_string(axis);
                    if (const char *shift = getenv(key.c_str()))
                        value[axis] += std::stod(shift);
                }
            }
        }
        cerr << "DR " << name << " loaded from " << path << "\n";
    }

    float sample(F p,float inside,float height,F &emission) {
        double position[]={p.x,p.y,p.z};
        for(int i=0;i<3;++i) globals.Pg[i]=globals.P[i]=position[i];
        globals.v=inside;
        globals.u=height;
        globals.t=0;
        std::fill_n(globals.Ci, 3, 0.);
        DRSGV *previous=sqm_dr_sgv_get();
        sqm_dr_sgv_set(&globals);
        run();
        sqm_dr_sgv_set(previous);
        if(!std::isfinite(globals.t)) throw runtime_error("Nonfinite DR density");
        for (int channel = 0; channel < 3; ++channel) {
            if (!std::isfinite(globals.Ci[channel]) ||
                globals.Ci[channel] > std::numeric_limits<float>::max())
                throw runtime_error("Invalid DR volume emission");
        }
        emission = F{float(std::max(0., globals.Ci[0])),
                     float(std::max(0., globals.Ci[1])),
                     float(std::max(0., globals.Ci[2]))};
        return float(std::max(0.,globals.t));
    }
};
#ifndef ALAYA_MULTI_VOLUME
inline Field field;
#endif
}
