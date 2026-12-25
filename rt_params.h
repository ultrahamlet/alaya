// Launch parameters shared by rt.cu and rt_host.hpp.
constexpr float rtNear = .00008f;   // as the triangle test in path.h
constexpr unsigned rtHair = 1;      // instance id of the fibres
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
