# Multi-volume on Metal

`cloud_render.py --backend metal` now accepts a JSON with `"volumes"` (up to 8 layers).

## How it works
- The host still bakes every layer (DR shaders, sunlight, scattered emission, emission lights).
- `multi_volume.hpp: packVolumes()` concatenates the grids; `VolumeLayer` (path.h) carries bounds, inverse size, tint and emission/scatter slots.
- Metal buffers 11–15: emission, scattered emission, layers, emission lights, light count. Buffers 8/9 hold packed density/sunlight.
- `composite()` in `multi_volume.hpp` is shared by CPU and Metal (insertion sort, C arrays).
- `-DALAYA_MV_GPU` enables this on `render.cpp`, `metal.mm` and `device_reference.cpp`.

## Supported on Metal
Emission, `direct_light`, `scatter_emission`, `volume_bounce_samples` (triangle and device-SDF hits), `god_rays` (cloud-shadow grid in buffer 16), `heat_haze` (shift in buffer 17, noise3 from path.h), `motion`, `--volume-grid-scale`.

## Not supported 
Bounce hits on SDF/blob surfaces use the OBJ material slot instead of the graph palette. CUDA remains single-cloud only.

## Check
Campfire frame, Metal vs CPU: visually identical; 270p 4spp 2.8 s vs 8.8 s.

God rays and heat haze were checked on Metal vs CPU (270p, PSNR 84 dB average); both show the same haze and smoke distortion.

Single built-in clouds with `god_rays` also render on Metal (matches CPU; the haze branch avoids `expm1`, which MSL lacks). Single clouds with a custom `dr_volume` shader (including emitting ones such as `volumetricfire`) now render on Metal too; emission is passed in buffers 11 (grid) and 12 (on flag). Bounce secondary hits on device SDF objects (sentinel index 2147483647) now use `dNormal`/`dMaterial` instead of indexing the triangle array.
