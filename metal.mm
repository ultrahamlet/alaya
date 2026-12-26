#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <cmath>
#include <stdexcept>
#include <vector>
using namespace std;
#include "path.h"
#ifdef ALAYA_WAVE_BATCH
#include "wave_batch.hpp"
#endif
static NSString *metalSource() {
  NSError *err = nil;
  NSString *src = [NSString stringWithContentsOfFile:@"path.h"
                                            encoding:NSUTF8StringEncoding
                                               error:&err];
  if (!src)
    throw runtime_error("path.h missing");
#ifdef ALAYA_ACCEL
  NSString *fields = [NSString stringWithContentsOfFile:NSProcessInfo.processInfo.environment[@"ALAYA_METAL_SCENE"]
                   encoding:NSUTF8StringEncoding error:&err];
  if(!fields) throw runtime_error("missing Metal scene");
  src = [@"#define ALAYA_DEVICE 1\n" stringByAppendingString:
      [src stringByReplacingOccurrencesOfString:@"#include \"device.inc\"" withString:fields]];
  NSString *drPath = NSProcessInfo.processInfo.environment[@"ALAYA_METAL_DR"];
  if (drPath) {
    NSString *runtime = [NSString stringWithContentsOfFile:@"dr_surface.hpp"
                       encoding:NSUTF8StringEncoding error:&err];
    if (!runtime) throw runtime_error("dr_surface.hpp missing for Metal DR");
    NSString *shaders = [NSString stringWithContentsOfFile:drPath
                       encoding:NSUTF8StringEncoding error:&err];
    if (!shaders) throw runtime_error("Missing generated Metal DR shaders");
    runtime = [runtime stringByReplacingOccurrencesOfString:@"#include \"drshaders.inc\""
                                                 withString:shaders];
    src = [@"#define ALAYA_LISP 1\n" stringByAppendingString:
        [src stringByReplacingOccurrencesOfString:@"#include \"dr_surface.hpp\"" withString:runtime]];
  }
#endif
#ifdef ALAYA_METAL_CLOUD
  NSString *cloud = [NSString stringWithContentsOfFile:@"cloud_volume.hpp"
                                              encoding:NSUTF8StringEncoding error:&err];
  NSString *cloudScene = [NSString stringWithContentsOfFile:NSProcessInfo.processInfo.environment[@"ALAYA_METAL_CLOUD_SCENE"]
                                                   encoding:NSUTF8StringEncoding error:&err];
  if (!cloud || !cloudScene) throw runtime_error("Missing Metal cloud source");
  cloud = [cloud stringByReplacingOccurrencesOfString:@"#include \"cloud_device.inc\"" withString:cloudScene];
#ifdef ALAYA_MV_GPU
  src = [@"#define ALAYA_MV_GPU 1\n" stringByAppendingString:src];
#endif
#ifdef ALAYA_MV_GPU
  NSString *multi = [NSString stringWithContentsOfFile:@"multi_volume.hpp"
                                              encoding:NSUTF8StringEncoding error:&err];
  if (!multi) throw runtime_error("multi_volume.hpp missing");
  multi = [multi stringByReplacingOccurrencesOfString:@"#pragma once" withString:@""];
  cloud = [cloud stringByReplacingOccurrencesOfString:@"#include \"multi_volume.hpp\"" withString:multi];
  NSString *heat = [NSString stringWithContentsOfFile:@"heat_haze.hpp"
                                             encoding:NSUTF8StringEncoding error:&err];
  if (!heat) throw runtime_error("heat_haze.hpp missing");
  heat = [heat stringByReplacingOccurrencesOfString:@"#pragma once" withString:@""];
  cloud = [cloud stringByReplacingOccurrencesOfString:@"#include \"heat_haze.hpp\"" withString:heat];
#endif
  src = [@"#define ALAYA_CLOUDS 1\n#define ALAYA_CLOUD_GRID_DEVICE 1\n" stringByAppendingString:
      [src stringByReplacingOccurrencesOfString:@"#include \"cloud_volume.hpp\"" withString:cloud]];
#endif
#ifdef ALAYA_HAIR
  NSString *hairCode = [NSString stringWithContentsOfFile:@"hair.hpp"
                                                 encoding:NSUTF8StringEncoding error:&err];
  if (!hairCode) throw runtime_error("hair.hpp missing");
  src = [@"#define ALAYA_HAIR 1\n" stringByAppendingString:
      [src stringByReplacingOccurrencesOfString:@"#include \"hair.hpp\"" withString:hairCode]];
#endif
#ifdef ALAYA_WAVE_BATCH
  src = [@"#define ALAYA_WAVE_BATCH 1\n" stringByAppendingString:src];
#endif
  NSString *lights = [NSString stringWithContentsOfFile:@"lights.hpp"
                                               encoding:NSUTF8StringEncoding error:&err];
  if (!lights) throw runtime_error("lights.hpp missing");
  src = [src stringByReplacingOccurrencesOfString:@"#include \"lights.hpp\"" withString:lights];
  // Metal compiles from source text, so the volume code is pasted in place of its includes.
  NSString *volumeCode = [NSString stringWithContentsOfFile:@"scene_volume.hpp"
                                                   encoding:NSUTF8StringEncoding error:&err];
  if (volumeCode)
    src = [src stringByReplacingOccurrencesOfString:@"#include \"scene_volume.hpp\"" withString:volumeCode];
  return [src stringByAppendingString:
                 @"\nkernel void alaya(device const Primitive* t "
                 @"[[buffer(0)]],device const Bounds* b "
                 @"[[buffer(1)]],constant Camera& cam [[buffer(2)]],device "
                 @"F* rgb [[buffer(3)]],constant int& start "
                 @"[[buffer(4)]],device const DBall* balls [[buffer(5)]],"
                 @"device const DCell* cells [[buffer(6)]],device const int* ids [[buffer(7)]],"
#ifdef ALAYA_METAL_CLOUD
                 @"device const float* density [[buffer(8)]],device const float* sunlight [[buffer(9)]],"
                 @"constant F& tint [[buffer(10)]],"
#ifndef ALAYA_MV_GPU
                 @"device const F* emission [[buffer(11)]],constant int& emissionOn [[buffer(12)]],"
#endif
#ifdef ALAYA_MV_GPU
                 @"device const F* emission [[buffer(11)]],device const F* scatter [[buffer(12)]],"
                 @"device const VolumeLayer* layers [[buffer(13)]],device const VolumeLight* lights [[buffer(14)]],"
                 @"constant int& lightCount [[buffer(15)]],device const float* haze [[buffer(16)]],"
                 @"constant F& heatShift [[buffer(17)]],"
#endif
#endif
#ifdef ALAYA_WAVE_BATCH
                 @"constant WaveFrame& wave [[buffer(8)]],"
#endif
#ifdef ALAYA_HAIR
                 @"device const HairSegment* hair [[buffer(18)]],device const Bounds* hairNodes [[buffer(19)]],"
                 @"constant uint& first [[buffer(20)]],"
#endif
                 @"uint j [[thread_position_in_grid]]){Camera "
#ifdef ALAYA_HAIR
                 @"c=cam;j+=first;if(j>=uint(c.w*c.h))return;"
#else
                 @"c=cam;if(j>=uint(c.w*c.h))return;"
#endif
#ifdef ALAYA_WAVE_BATCH
                 @"WaveFrame w=wave;"
#endif
                 @"Scene g={t,b,balls,cells,ids"
#ifdef ALAYA_WAVE_BATCH
                 @",w"
#endif
#ifdef ALAYA_METAL_CLOUD
                 @",density,sunlight,tint"
#ifndef ALAYA_MV_GPU
                 @",emission,emissionOn"
#endif
#ifdef ALAYA_MV_GPU
                 @",emission,scatter,layers,lights,haze,heatShift,lightCount"
#endif
#endif
#ifdef ALAYA_HAIR
                 @",hair,hairNodes"
#endif
                 @"};F "
                 @"val=renderPixel(g,c,int(j),start,min(start+4,c.spp));if("
                 @"start>0)val=val+rgb[j];rgb[j]=val;}"];
}

void gpuRun(const vector<Primitive> &t, const vector<Bounds> &b, Camera c,
            vector<F>& rgb,const vector<DBall>& balls,const vector<DCell>& cells,const vector<int>& ids
#ifdef ALAYA_METAL_CLOUD
            ,const vector<float>& density,const vector<float>& sunlight,F tint
#ifndef ALAYA_MV_GPU
            ,const vector<F>& emission,int emissionOn
#endif
#ifdef ALAYA_MV_GPU
            ,const vector<F>& emission,const vector<F>& scatter,const vector<VolumeLayer>& layers,const vector<VolumeLight>& lights,const vector<float>& haze,F heatShift
#endif
#endif
#ifdef ALAYA_HAIR
            ,const vector<HairSegment>& hair,const vector<Bounds>& hairNodes
#endif
            ) {
  @autoreleasepool {
    id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
    if (!dev)
      throw runtime_error("Metal device unavailable");
    NSError *err = nil;
    NSString *src = metalSource();
    id<MTLLibrary> lib = [dev newLibraryWithSource:src options:nil error:&err];
    if (!lib)
      throw runtime_error(err.localizedDescription.UTF8String);
    id<MTLComputePipelineState> pipe = [dev
        newComputePipelineStateWithFunction:[lib newFunctionWithName:@"alaya"]
                                      error:&err];
    if (!pipe)
      throw runtime_error(err.localizedDescription.UTF8String);
    id<MTLCommandQueue> q = [dev newCommandQueue];
    id<MTLBuffer> tr = [dev newBufferWithBytes:t.data()
                                        length:t.size() * sizeof(Primitive)
                                       options:MTLResourceStorageModeShared];
    id<MTLBuffer> bo = [dev newBufferWithBytes:b.data()
                                        length:b.size() * sizeof(Bounds)
                                       options:MTLResourceStorageModeShared];
    id<MTLBuffer> pixels =
        [dev newBufferWithLength:rgb.size() * sizeof(F)
                         options:MTLResourceStorageModeShared];
    id<MTLBuffer> ballBuf=[dev newBufferWithBytes:balls.data() length:balls.size()*sizeof(DBall) options:MTLResourceStorageModeShared];
    id<MTLBuffer> cellBuf=[dev newBufferWithBytes:cells.data() length:cells.size()*sizeof(DCell) options:MTLResourceStorageModeShared];
    id<MTLBuffer> idBuf=[dev newBufferWithBytes:ids.data() length:ids.size()*sizeof(int) options:MTLResourceStorageModeShared];
    if (!q || !tr || !bo || !pixels || !ballBuf || !cellBuf || !idBuf)
      throw runtime_error("Metal allocation");
#ifdef ALAYA_METAL_CLOUD
    id<MTLBuffer> cloudDensity = [dev newBufferWithBytes:density.data()
        length:density.size()*sizeof(float) options:MTLResourceStorageModeShared];
    id<MTLBuffer> cloudSunlight = [dev newBufferWithBytes:sunlight.data()
        length:sunlight.size()*sizeof(float) options:MTLResourceStorageModeShared];
    if (!cloudDensity || !cloudSunlight) throw runtime_error("Metal cloud buffer allocation");
#ifndef ALAYA_MV_GPU
    id<MTLBuffer> emissionBuf = [dev newBufferWithBytes:emission.data()
        length:emission.size()*sizeof(F) options:MTLResourceStorageModeShared];
    if (!emissionBuf) throw runtime_error("Metal emission buffer allocation");
#endif
#ifdef ALAYA_MV_GPU
    vector<VolumeLight> lightData = lights;
    if (lightData.empty()) lightData.push_back({});
    int lightCount = int(lights.size());
    id<MTLBuffer> emissionBuf = [dev newBufferWithBytes:emission.data()
        length:emission.size()*sizeof(F) options:MTLResourceStorageModeShared];
    id<MTLBuffer> scatterBuf = [dev newBufferWithBytes:scatter.data()
        length:scatter.size()*sizeof(F) options:MTLResourceStorageModeShared];
    id<MTLBuffer> layerBuf = [dev newBufferWithBytes:layers.data()
        length:layers.size()*sizeof(VolumeLayer) options:MTLResourceStorageModeShared];
    id<MTLBuffer> lightBuf = [dev newBufferWithBytes:lightData.data()
        length:lightData.size()*sizeof(VolumeLight) options:MTLResourceStorageModeShared];
    id<MTLBuffer> hazeBuf = [dev newBufferWithBytes:haze.data()
        length:haze.size()*sizeof(float) options:MTLResourceStorageModeShared];
    if (!hazeBuf) throw runtime_error("Metal haze buffer allocation");
    if (!emissionBuf || !scatterBuf || !layerBuf || !lightBuf)
      throw runtime_error("Metal volume buffer allocation");
#endif
#endif
#ifdef ALAYA_HAIR
    id<MTLBuffer> hairBuf = [dev newBufferWithBytes:hair.data()
        length:hair.size()*sizeof(HairSegment) options:MTLResourceStorageModeShared];
    id<MTLBuffer> hairNodeBuf = [dev newBufferWithBytes:hairNodes.data()
        length:hairNodes.size()*sizeof(Bounds) options:MTLResourceStorageModeShared];
    if (!hairBuf || !hairNodeBuf) throw runtime_error("Metal hair buffer allocation");
#endif
#ifdef ALAYA_WAVE_BATCH
    WaveBatch batch;
    WaveFrame wave;
    while (batch.next(c, wave)) {
      batch.start();
#endif
    // Rays through fur are slow. Small bands of pixels keep each command short, so that the
    // display stays responsive and macOS does not stop a command that runs for too long.
#ifdef ALAYA_HAIR
    const size_t band = 2048 * pipe.threadExecutionWidth;   // whole threadgroups: bands must not overlap
#else
    const size_t band = rgb.size();
#endif
    for (int k = 0; k < c.spp; k += 4)
      for (size_t first = 0; first < rgb.size(); first += band) @autoreleasepool {
        id<MTLCommandBuffer> cb = [q commandBuffer];
        id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];
        [enc setComputePipelineState:pipe];
        [enc setBuffer:tr offset:0 atIndex:0];
        [enc setBuffer:bo offset:0 atIndex:1];
        [enc setBytes:&c length:sizeof(c) atIndex:2];
        [enc setBuffer:pixels offset:0 atIndex:3];
        [enc setBytes:&k length:sizeof(k) atIndex:4];
        [enc setBuffer:ballBuf offset:0 atIndex:5];
        [enc setBuffer:cellBuf offset:0 atIndex:6];
        [enc setBuffer:idBuf offset:0 atIndex:7];
#ifdef ALAYA_METAL_CLOUD
        [enc setBuffer:cloudDensity offset:0 atIndex:8];
        [enc setBuffer:cloudSunlight offset:0 atIndex:9];
        [enc setBytes:&tint length:sizeof(tint) atIndex:10];
#ifndef ALAYA_MV_GPU
        [enc setBuffer:emissionBuf offset:0 atIndex:11];
        [enc setBytes:&emissionOn length:sizeof(emissionOn) atIndex:12];
#endif
#ifdef ALAYA_MV_GPU
        [enc setBuffer:emissionBuf offset:0 atIndex:11];
        [enc setBuffer:scatterBuf offset:0 atIndex:12];
        [enc setBuffer:layerBuf offset:0 atIndex:13];
        [enc setBuffer:lightBuf offset:0 atIndex:14];
        [enc setBytes:&lightCount length:sizeof(lightCount) atIndex:15];
        [enc setBuffer:hazeBuf offset:0 atIndex:16];
        [enc setBytes:&heatShift length:sizeof(heatShift) atIndex:17];
#endif
#endif
#ifdef ALAYA_WAVE_BATCH
        [enc setBytes:&wave length:sizeof(wave) atIndex:8];
#endif
#ifdef ALAYA_HAIR
        [enc setBuffer:hairBuf offset:0 atIndex:18];
        [enc setBuffer:hairNodeBuf offset:0 atIndex:19];
        const unsigned offset = unsigned(first);
        [enc setBytes:&offset length:sizeof(offset) atIndex:20];
#endif
        auto w = pipe.threadExecutionWidth;
        [enc dispatchThreadgroups:MTLSizeMake((min(band, rgb.size() - first) + w - 1) / w, 1, 1)
            threadsPerThreadgroup:MTLSizeMake(w, 1, 1)];
        [enc endEncoding];
        [cb commit];
        [cb waitUntilCompleted];
        if (cb.status != MTLCommandBufferStatusCompleted)
          throw runtime_error(cb.error.localizedDescription.UTF8String);
      }
    memcpy(rgb.data(), pixels.contents, rgb.size() * sizeof(F));
#ifdef ALAYA_WAVE_BATCH
      batch.write(rgb, c);
    }
#endif
  }
}
