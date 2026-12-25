// OptiX host side of BACKEND=optix: acceleration structures and pipeline. Included by cuda.cu.
#include <chrono>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <optix.h>
#include <optix_function_table_definition.h>
#include <optix_stubs.h>
#include <optix_stack_size.h>
#include "rt_params.h"

namespace rt {
inline void ok(OptixResult r, const char *what) {
  if (r != OPTIX_SUCCESS) throw runtime_error(string("OptiX ") + what + ": " + optixGetErrorName(r));
}
inline void cu(cudaError_t e) { if (e != cudaSuccess) throw runtime_error(cudaGetErrorString(e)); }
inline void log(unsigned level, const char *, const char *text, void *) { if (level <= 2) cerr << "OptiX: " << text << "\n"; }
struct Buffer {
  void *p = nullptr;
  explicit Buffer(size_t n) { cu(cudaMalloc(&p, n ? n : 1)); }
  Buffer(const void *from, size_t n) : Buffer(n) { cu(cudaMemcpy(p, from, n, cudaMemcpyHostToDevice)); }
  Buffer(Buffer &&b) : p(b.p) { b.p = nullptr; }
  Buffer(const Buffer &) = delete;
  ~Buffer() { cudaFree(p); }
  CUdeviceptr at() const { return reinterpret_cast<CUdeviceptr>(p); }
};
struct Tracer {
  OptixDeviceContext context = nullptr;
  OptixPipeline pipeline = nullptr;
  OptixShaderBindingTable sbt{};
  OptixTraversableHandle top = 0;
  vector<Buffer> keep;

  OptixTraversableHandle build(const OptixBuildInput &in, bool compact) {
    OptixAccelBuildOptions opt{};
    opt.buildFlags = OPTIX_BUILD_FLAG_PREFER_FAST_TRACE | (compact ? OPTIX_BUILD_FLAG_ALLOW_COMPACTION : 0);
    opt.operation = OPTIX_BUILD_OPERATION_BUILD;
    OptixAccelBufferSizes size;
    ok(optixAccelComputeMemoryUsage(context, &opt, &in, 1, &size), "memory usage");
    Buffer temp(size.tempSizeInBytes), out(size.outputSizeInBytes), tight(8);
    OptixAccelEmitDesc emit{tight.at(), OPTIX_PROPERTY_TYPE_COMPACTED_SIZE};
    OptixTraversableHandle h;
    ok(optixAccelBuild(context, 0, &opt, &in, 1, temp.at(), size.tempSizeInBytes, out.at(), size.outputSizeInBytes, &h,
                       compact ? &emit : nullptr, compact ? 1 : 0), "build");
    cu(cudaDeviceSynchronize());
    if (compact) {
      size_t n;
      cu(cudaMemcpy(&n, tight.p, 8, cudaMemcpyDeviceToHost));
      Buffer small(n);
      ok(optixAccelCompact(context, 0, h, small.at(), n, &h), "compact");
      cu(cudaDeviceSynchronize());
      keep.push_back(move(small));
    } else keep.push_back(move(out));
    return h;
  }
  OptixTraversableHandle triangles(const Primitive *t, size_t n) {
    const unsigned flags = OPTIX_GEOMETRY_FLAG_DISABLE_ANYHIT;
    vector<F> v;
    v.reserve(3 * n);
    for (size_t i = 0; i < n; i++) { v.push_back(t[i].a); v.push_back(t[i].a + t[i].e); v.push_back(t[i].a + t[i].f); }
    Buffer data(v.data(), v.size() * sizeof(F));
    const CUdeviceptr at = data.at();
    OptixBuildInput in{};
    in.type = OPTIX_BUILD_INPUT_TYPE_TRIANGLES;
    in.triangleArray.vertexFormat = OPTIX_VERTEX_FORMAT_FLOAT3;
    in.triangleArray.vertexBuffers = &at;
    in.triangleArray.numVertices = unsigned(v.size());
    in.triangleArray.flags = &flags;
    in.triangleArray.numSbtRecords = 1;
    return build(in, true);
  }
  OptixTraversableHandle boxes(const vector<OptixAabb> &box) {
    const unsigned flags = OPTIX_GEOMETRY_FLAG_DISABLE_ANYHIT;
    Buffer data(box.data(), box.size() * sizeof(OptixAabb));
    const CUdeviceptr at = data.at();
    OptixBuildInput in{};
    in.type = OPTIX_BUILD_INPUT_TYPE_CUSTOM_PRIMITIVES;
    in.customPrimitiveArray.aabbBuffers = &at;
    in.customPrimitiveArray.numPrimitives = unsigned(box.size());
    in.customPrimitiveArray.flags = &flags;
    in.customPrimitiveArray.numSbtRecords = 1;
    return build(in, true);
  }
#ifdef ALAYA_HAIR
  OptixTraversableHandle fibres(const HairSegment *hair, size_t n) {
    vector<OptixAabb> box;
    box.reserve(n);
    for (size_t i = 0; i < n; i++) {
      const HairSegment &q = hair[i];
      box.push_back({min(q.a.x - q.ra, q.b.x - q.rb), min(q.a.y - q.ra, q.b.y - q.rb), min(q.a.z - q.ra, q.b.z - q.rb),
                     max(q.a.x + q.ra, q.b.x + q.rb), max(q.a.y + q.ra, q.b.y + q.rb), max(q.a.z + q.ra, q.b.z + q.rb)});
    }
    return boxes(box);
  }
#endif
#ifdef ALAYA_SPHERES
  OptixTraversableHandle balls(const Sphere *s, size_t n) {
    vector<OptixAabb> box;
    box.reserve(n);
    for (size_t i = 0; i < n; i++) {
      const F c = s[i].c;
      const float r = s[i].r + 2e-7f * (fabsf(c.x) + fabsf(c.y) + fabsf(c.z));
      box.push_back({c.x - r, c.y - r, c.z - r, c.x + r, c.y + r, c.z + r});
    }
    return boxes(box);
  }
#endif
  Tracer(const vector<Primitive> &t
#ifdef ALAYA_HAIR
         , const vector<HairSegment> &hair
#endif
#ifdef ALAYA_SPHERES
         , const vector<Sphere> &spheres
#endif
#ifdef ALAYA_INSTANCES
         , const vector<Part> &parts, const vector<Instance> &copies
#endif
         ) {
    const auto begin = chrono::steady_clock::now();
    ok(optixInit(), "init");
    OptixDeviceContextOptions co{};
    co.logCallbackFunction = log;
    co.logCallbackLevel = 2;
    ok(optixDeviceContextCreate(0, &co, &context), "context");
    vector<OptixInstance> inst;
    auto add = [&](OptixTraversableHandle h, unsigned id) {
      OptixInstance i{};
      i.transform[0] = i.transform[5] = i.transform[10] = 1;
      i.instanceId = id;
      i.sbtOffset = id % 4;
      i.visibilityMask = 255;
      i.traversableHandle = h;
      inst.push_back(i);
    };
#ifdef ALAYA_INSTANCES
    // World geometry first, then the parts. Each part has one tree that all its copies use.
    if (parts.at(0).tri) add(triangles(&t[0], parts[0].tri), 0);
#ifdef ALAYA_HAIR
    if (parts[0].hair) add(fibres(&hair[0], parts[0].hair), rtHair);
#endif
#ifdef ALAYA_SPHERES
    if (parts[0].ball) add(balls(&spheres[0], parts[0].ball), rtSpheres);
#endif
    vector<OptixTraversableHandle> solid, fur, round;
    for (const Part &p : parts) {
      solid.push_back(p.tris ? triangles(&t[p.tri], p.tris) : 0);
#ifdef ALAYA_HAIR
      fur.push_back(p.hairs ? fibres(&hair[p.hair], p.hairs) : 0);
#else
      fur.push_back(0);
#endif
#ifdef ALAYA_SPHERES
      round.push_back(p.balls ? balls(&spheres[p.ball], p.balls) : 0);
#else
      round.push_back(0);
#endif
    }
    for (size_t k = 0; k < copies.size(); k++) {
      const Instance &q = copies[k];
      const OptixTraversableHandle part[rtKinds] = {solid[q.part], fur[q.part], round[q.part]};
      for (unsigned kind = 0; kind < rtKinds; kind++) {
        if (!part[kind]) continue;
        add(part[kind], unsigned(4 * k + 4) + kind);
        const float m[12] = {q.x.x * q.scale, q.x.y * q.scale, q.x.z * q.scale, q.offset.x, q.y.x * q.scale, q.y.y * q.scale,
                             q.y.z * q.scale, q.offset.y, q.z.x * q.scale, q.z.y * q.scale, q.z.z * q.scale, q.offset.z};
        memcpy(inst.back().transform, m, sizeof m);
      }
    }
#else
    if (!t.empty()) add(triangles(t.data(), t.size()), 0);
#ifdef ALAYA_HAIR
    add(fibres(hair.data(), hair.size()), rtHair);
#endif
#ifdef ALAYA_SPHERES
    add(balls(spheres.data(), spheres.size()), rtSpheres);
#endif
#endif
    if (!inst.empty()) {
      Buffer data(inst.data(), inst.size() * sizeof(OptixInstance));
      OptixBuildInput in{};
      in.type = OPTIX_BUILD_INPUT_TYPE_INSTANCES;
      in.instanceArray.instances = data.at();
      in.instanceArray.numInstances = unsigned(inst.size());
      top = build(in, false);
    }
    const auto built = chrono::steady_clock::now();
    makePipeline();
    cerr << chrono::duration<double>(built - begin).count() << " seconds OptiX trees, "
         << chrono::duration<double>(chrono::steady_clock::now() - built).count() << " seconds OptiX compile\n";
  }
  void makePipeline() {
    ifstream f(ALAYA_RT_CODE, ios::binary);
    const string code((istreambuf_iterator<char>(f)), {});
    if (code.empty()) throw runtime_error("no OptiX device code");
    char text[4096];
    size_t n = sizeof text;
    OptixModuleCompileOptions mo{};
    mo.optLevel = OPTIX_COMPILE_OPTIMIZATION_LEVEL_3;
    mo.debugLevel = OPTIX_COMPILE_DEBUG_LEVEL_NONE;
    OptixPipelineCompileOptions po{};
    po.traversableGraphFlags = OPTIX_TRAVERSABLE_GRAPH_FLAG_ALLOW_SINGLE_LEVEL_INSTANCING;
    po.numAttributeValues = 2;
    po.pipelineLaunchParamsVariableName = "params";
    po.usesPrimitiveTypeFlags = OPTIX_PRIMITIVE_TYPE_FLAGS_TRIANGLE | OPTIX_PRIMITIVE_TYPE_FLAGS_CUSTOM;
    OptixModule module;
    auto logged = [&](OptixResult r, const char *what) {
      if (r != OPTIX_SUCCESS) cerr << text << "\n";
      ok(r, what);
      n = sizeof text;
    };
    logged(optixModuleCreate(context, &mo, &po, code.data(), code.size(), text, &n, &module), "module");
    OptixProgramGroupDesc d[6]{};   // the hit groups are in the order of the kinds in rt_params.h
    d[0].kind = OPTIX_PROGRAM_GROUP_KIND_RAYGEN;
    d[0].raygen = {module, "__raygen__path"};
    d[1].kind = OPTIX_PROGRAM_GROUP_KIND_MISS;
    d[1].miss = {module, "__miss__none"};
    d[2].kind = d[3].kind = d[4].kind = OPTIX_PROGRAM_GROUP_KIND_HITGROUP;
#ifdef ALAYA_HAIR
    d[3].hitgroup.moduleIS = module;
    d[3].hitgroup.entryFunctionNameIS = "__intersection__hair";
#endif
#ifdef ALAYA_SPHERES
    d[4].hitgroup.moduleIS = module;
    d[4].hitgroup.entryFunctionNameIS = "__intersection__sphere";
#endif
    d[5].kind = OPTIX_PROGRAM_GROUP_KIND_RAYGEN;
    d[5].raygen = {module, "__raygen__guide"};
    OptixProgramGroupOptions go{};
    OptixProgramGroup group[6];
    logged(optixProgramGroupCreate(context, d, 6, &go, text, &n, group), "programs");
    OptixPipelineLinkOptions lo{1};
    logged(optixPipelineCreate(context, &po, &lo, group, 6, text, &n, &pipeline), "pipeline");
    OptixStackSizes stack{};
    for (auto g : group) ok(optixUtilAccumulateStackSizes(g, &stack, pipeline), "stack");
    unsigned a, b, c;
    ok(optixUtilComputeStackSizes(&stack, 1, 0, 0, &a, &b, &c), "stack");
    ok(optixPipelineSetStackSize(pipeline, a, b, c, 2), "stack");
    struct alignas(OPTIX_SBT_RECORD_ALIGNMENT) Record { char head[OPTIX_SBT_RECORD_HEADER_SIZE]; } rec[6];
    for (int i = 0; i < 6; i++) ok(optixSbtRecordPackHeader(group[i], &rec[i]), "record");
    keep.emplace_back(rec, sizeof rec);
    const CUdeviceptr at = keep.back().at();
    sbt.raygenRecord = at;
    sbt.missRecordBase = at + sizeof(Record);
    sbt.missRecordStrideInBytes = sbt.hitgroupRecordStrideInBytes = sizeof(Record);
    sbt.missRecordCount = 1;
    sbt.hitgroupRecordBase = at + 2 * sizeof(Record);
    sbt.hitgroupRecordCount = rtKinds;
  }
  void run(const RtParams &p, bool guide = false) {
    Buffer data(&p, sizeof p);
    OptixShaderBindingTable t = sbt;
    if (guide) t.raygenRecord += 5 * OPTIX_SBT_RECORD_ALIGNMENT * ((OPTIX_SBT_RECORD_HEADER_SIZE + OPTIX_SBT_RECORD_ALIGNMENT - 1) / OPTIX_SBT_RECORD_ALIGNMENT);
    ok(optixLaunch(pipeline, 0, data.at(), sizeof p, &t, unsigned(p.camera.w * p.camera.h), 1, 1), "launch");
    cu(cudaDeviceSynchronize());
  }
};
}

#if defined(ALAYA_APERTURE)
constexpr float rtAperture_ = ALAYA_APERTURE, rtFocus_ = ALAYA_FOCUS;
#else
constexpr float rtAperture_ = 0, rtFocus_ = 1;
#endif
namespace rt {
// Films: ALAYA_RT_FRAMES names a file with one line per frame,
//   eye.xyz at.xyz fov aperture focus picture.pfm
// It also writes picture.pfm.distance: float32 distances to the first hit, top row first.
// Every frame keeps the scene in memory, takes (spp) samples and goes through the temporal OptiX
// denoiser (not with ALAYA_RT_RAW=1). Existing pictures are kept, so a stopped film continues.
struct Film {
  Tracer &tracer;
  OptixDenoiser denoiser = nullptr;
  int w, h;
  size_t bytes;
  Buffer sum, clean, last, albedo, normal, flow, distance, intensity;
  vector<Buffer> work;
  OptixDenoiserSizes size{};
  Film(Tracer &t, int w, int h) : tracer(t), w(w), h(h), bytes(size_t(w) * h * sizeof(F)), sum(bytes), clean(bytes), last(bytes),
                                  albedo(bytes), normal(bytes), flow(bytes), distance(size_t(w) * h * 4), intensity(4) {
    OptixDenoiserOptions o{};
    o.guideAlbedo = o.guideNormal = 1;
    ok(optixDenoiserCreate(t.context, OPTIX_DENOISER_MODEL_KIND_TEMPORAL, &o, &denoiser), "denoiser");
    ok(optixDenoiserComputeMemoryResources(denoiser, w, h, &size), "denoiser memory");
    work.emplace_back(size.stateSizeInBytes);
    work.emplace_back(max(size.withoutOverlapScratchSizeInBytes, size.computeIntensitySizeInBytes));
    ok(optixDenoiserSetup(denoiser, 0, w, h, work[0].at(), size.stateSizeInBytes, work[1].at(), size.withoutOverlapScratchSizeInBytes), "denoiser setup");
  }
  OptixImage2D image(const Buffer &b) const {
    return {b.at(), unsigned(w), unsigned(h), unsigned(w * sizeof(F)), sizeof(F), OPTIX_PIXEL_FORMAT_FLOAT3};
  }
  void denoise(bool first) {
    const OptixImage2D in = image(sum);
    if (first) cu(cudaMemcpy(last.p, sum.p, bytes, cudaMemcpyDeviceToDevice));
    if (first) cu(cudaMemset(flow.p, 0, bytes));
    ok(optixDenoiserComputeIntensity(denoiser, 0, &in, intensity.at(), work[1].at(), size.computeIntensitySizeInBytes), "intensity");
    OptixDenoiserParams p{};
    p.hdrIntensity = intensity.at();
    OptixDenoiserGuideLayer guide{};
    guide.albedo = image(albedo);
    guide.normal = image(normal);
    guide.flow = image(flow);
    guide.flow.format = OPTIX_PIXEL_FORMAT_FLOAT3;
    OptixDenoiserLayer layer{};
    layer.input = in;
    layer.previousOutput = image(last);
    layer.output = image(clean);
    ok(optixDenoiserInvoke(denoiser, 0, &p, work[0].at(), size.stateSizeInBytes, &guide, &layer, 1, 0, 0, work[1].at(),
                           size.withoutOverlapScratchSizeInBytes), "denoise");
    cu(cudaDeviceSynchronize());
    cu(cudaMemcpy(last.p, clean.p, bytes, cudaMemcpyDeviceToDevice));
  }
  void write(const string &path, const void *from, int spp) {
    vector<F> rgb(size_t(w) * h);
    cu(cudaMemcpy(rgb.data(), from, bytes, cudaMemcpyDeviceToHost));
    {
      ofstream f(path + ".part", ios::binary);
      f << "PF\n" << w << " " << h << "\n-1.0\n";
      for (F &p : rgb) {
        if (!isfinite(p.x + p.y + p.z)) throw runtime_error("nonfinite pixel");
        p = {fmaxf(0, p.x) / spp, fmaxf(0, p.y) / spp, fmaxf(0, p.z) / spp};
      }
      for (int y = h; y--;) f.write(reinterpret_cast<const char *>(&rgb[size_t(y) * w]), w * sizeof(F));
      if (!f.flush()) throw runtime_error("cannot write " + path);
    }
    if (rename((path + ".part").c_str(), path.c_str())) throw runtime_error("cannot write " + path);
  }
  void shoot(const char *list, const Scene &scene, Camera cam) {
    ifstream f(list);
    if (!f) throw runtime_error(string("cannot read ") + list);
    Camera before = cam;
    bool fresh = true;
    const bool raw = getenv("ALAYA_RT_RAW");
    F eye, at;
    float fov, aperture, focus;
    string path;
    for (int n = 0; f >> eye.x >> eye.y >> eye.z >> at.x >> at.y >> at.z >> fov >> aperture >> focus >> path; n++) {
      if (ifstream(path)) { fresh = true; continue; }
      const auto begin = chrono::steady_clock::now();
      const float lens = 4.4f * tanf(fov * .00872664626f);
      const F side = norm(cp(F{0, 0, 1}, norm(eye - at)));
      cam.eye = eye;
      cam.front = norm(eye - at);
      cam.right = side * lens;
      cam.up = cp(cam.front, side) * lens;
      RtParams p{scene, cam, static_cast<F *>(sum.p), 0, 0, n * cam.spp, aperture, focus, static_cast<F *>(albedo.p),
                 static_cast<F *>(normal.p), static_cast<F *>(flow.p),
                 static_cast<float *>(distance.p), before, tracer.top};
      for (; p.start < cam.spp; p.start = p.stop) {
        p.stop = min(cam.spp, p.start + 4);
        tracer.run(p);
      }
      if (!raw) {
        tracer.run(p, true);
        denoise(fresh);
        vector<float> z(size_t(w) * h);
        cu(cudaMemcpy(z.data(), distance.p, z.size() * 4, cudaMemcpyDeviceToHost));
        ofstream(path + ".distance", ios::binary).write(reinterpret_cast<const char *>(z.data()), z.size() * 4);
      }
      write(path, raw ? sum.p : clean.p, cam.spp);
      before = cam;
      fresh = false;
      cerr << "frame " << n << " " << chrono::duration<double>(chrono::steady_clock::now() - begin).count() << " s\n";
    }
  }
};
}
