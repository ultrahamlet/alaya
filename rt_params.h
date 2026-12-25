// Launch parameters shared by rt.cu and rt_host.hpp.
constexpr float rtNear = .00008f;   // as the triangle test in path.h
// An instance id is 4 * (0 for world geometry, k + 1 for copy k) + the kind of geometry.
enum : unsigned { rtTriangles, rtHair, rtSpheres, rtKinds };
struct RtParams {
  Scene scene;
  Camera camera;
  F *rgb;
  int start, stop, seed;    // samples of this launch; seed is added to the sample number
  float aperture, focus;
  F *albedo, *normal, *flow;   // denoiser guides, only for films
  float *distance;             // along the middle ray of a pixel, for joining frames
  Camera before;
  OptixTraversableHandle handle;
};
