#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <cmath>
#include <stdexcept>
#include <vector>
using namespace std;
#include "path.h"
void gpuRun(const vector<Primitive> &t, const vector<Bounds> &b, Camera c,
            vector<F>& rgb,const vector<DBall>& balls,const vector<DCell>& cells,const vector<int>& ids) {
  @autoreleasepool {
    id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
    if (!dev)
      throw runtime_error("Metal device unavailable");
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
#endif
    src = [src stringByAppendingString:
                   @"\nkernel void alaya(device const Primitive* t "
                   @"[[buffer(0)]],device const Bounds* b "
                   @"[[buffer(1)]],constant Camera& cam [[buffer(2)]],device "
                   @"F* rgb [[buffer(3)]],constant int& start "
                   @"[[buffer(4)]],device const DBall* balls [[buffer(5)]],"
                   @"device const DCell* cells [[buffer(6)]],device const int* ids [[buffer(7)]],uint j [[thread_position_in_grid]]){Camera "
                   @"c=cam;if(j>=uint(c.w*c.h))return;Scene g={t,b,balls,cells,ids};F "
                   @"val=renderPixel(g,c,int(j),start,min(start+4,c.spp));if("
                   @"start>0)val=val+rgb[j];rgb[j]=val;}"];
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
    for (int k = 0; k < c.spp; k += 4)
      @autoreleasepool {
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
        auto w = pipe.threadExecutionWidth;
        [enc dispatchThreadgroups:MTLSizeMake((rgb.size() + w - 1) / w, 1, 1)
            threadsPerThreadgroup:MTLSizeMake(w, 1, 1)];
        [enc endEncoding];
        [cb commit];
        [cb waitUntilCompleted];
        if (cb.status != MTLCommandBufferStatusCompleted)
          throw runtime_error(cb.error.localizedDescription.UTF8String);
      }
    memcpy(rgb.data(), pixels.contents, rgb.size() * sizeof(F));
  }
}
