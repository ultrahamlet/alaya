# Alaya 4.0 preview

[Spheres · dew, spray, snow](ASL.md#球--spherescpu--cuda--optix) · [Area lights](ASL.md#面光源) · [Instances · a forest from one tree](ASL.md#インスタンス) · [Hair and fur · curves drawn without polygons](ASL.md#毛--curvescpu--cuda--metal) · [Teddy](examples/teddy/Teddy.alaya)
[Phase 7D · Scaling to ten million balls](ASL.md#phase-7d--scaling-experiment)
[Phase 7B · CPU octree measurements](ASL.md#phase-7b--cpu-octree)
[Phase 7A · SQM blob-bulk CPU input](ASL.md#phase-7a--sqm-packed-fields) · [50k scene](examples/Bulk50k.alaya)

[Phase 6 · MCP scene editing and local agent](PHASE6.md) · Stable baseline v3.5

## Alaya 3.5

Release tag `v3.5` · Alaya scene format v0.3 · CPU, Metal and CUDA.

Build the portable modeler with `python3 make_modeler.py` or start the local editor with `./alaya modeler`. The GPU verification scripts compare native output with a CPU reference.

Alaya is a procedural modeling and path tracing project. The original Mac development version lives at the repository root. The independently developed [Heian residence scene](shinden_zukuri/) retains its own renderer, water, grass and camera animations.

![Horyuji pagoda rendered with Alaya](Beauty.png)

## Build the pagoda

Run in the repository root on macOS or Linux with Python 3.9+ and a C++17 compiler.
On Linux x86-64, Bob is the default geometry builder. Install the tested release:

```sh
mkdir -p build
curl -fsSL https://github.com/Bndrwe/bob/releases/download/v1.1.1/bob-linux-x86_64 -o build/bob.download &&
  printf '%s\n' 'ac8e9990103e0cabaada052241586de190082c1b7d0b679f98769a3d685bc47d  build/bob.download' | sha256sum -c - &&
  chmod +x build/bob.download && mv build/bob.download build/bob
```

```sh
python3 run.py build 480 12
python3 run.py cached 800 16
python3 run.py detail
python3 test_mcp.py
```

The first command builds the geometry from scratch. Use `ALAYA_MODELER=sculta python3 run.py build 480 12` to select the bundled Sculta WASM instead; it remains the default on macOS and other Linux architectures and requires Node.js 22+. If Bob is missing or fails, the build reports the error rather than silently switching engines.

The cached and detail modes reuse the generated OBJ. Each run updates `build/result.png`. Copy the output before running again to keep a particular view. `CURVE=1.2` scales the eave lift during a build.

The original pagoda model is an exterior study. `model.cpp` lays out the structural parts and curved roof surfaces. `kernel.py` runs the selected modeling CLI in 400-part batches. The renderer is independent of the modeler: CPU is the default and `BACKEND=cuda` or `BACKEND=metal` selects GPU rendering where supported.

## MCP

Run python3 server.py for stdio after building. Ten tools are served. Three inspect the host and regenerate or render the sample pagoda, and seven create, read, edit, render and export scenes, including clouds, smoke and fire ([PHASE6.md](PHASE6.md)). Blob-bulk and animation are CLI only. For a CPU-only Unix socket worker run python3 resident.py serve and use python3 resident.py relay from a client. Run only one worker per build directory.

For the optional loopback HTTP adapter, generate a private 64-character hex key in ~/.cache/alaya-mcp/http.key with permissions 0600 after starting the worker. Run python3 streamable_http.py serve, then python3 streamable_http.py test in another terminal. The endpoint is http://127.0.0.1:8765/mcp and requires X-Alaya-Key. Keep keys and machine-specific configuration outside Git. bridge183_cpu.py is an optional local llama-server client.

## Development

Develop the shared renderer and MCP code at the root on main. Keep scene-specific changes in their scene directories. For a deployment checkout, commit local changes on a separate branch and update a clean main with git pull --ff-only.

## Dependencies

The separate Sculta archive contains the upstream source and WASM for [wrong-nebula/sculta](https://github.com/wrong-nebula/sculta/tree/e6abfe4393e367d77213e9663e30d0542ac92b38). It retains its upstream GPL-3.0-or-later license, see SCULTA-LICENSE. The repository's existing LICENSE is unchanged.

## Alaya 3.0 Phase 1 (CPU preview)

Run from the project root. Paths are project-relative or absolute. Requires
Python 3 and a C++17 compiler. The second example uses the existing Sculta tower OBJ.

```sh
scene=/Users/user/sqm/sdfmodeler/examples/frog.ssq
./alaya sdf "$scene" build/NativeFrog.png --height 800 --spp 64
./alaya sdf "$scene" build/Hybrid.png --mesh build/tower.obj --offset 1 12 4.7 --scale .8 --target 14 --span 41 --yaw 20 --sun -35 --height 960 --spp 48
python3 test_sdf.py
```

Select one named object with --object (default frog). The driver compiles its
geometry to a temporary C++ field function for each run. No SDF tessellation.
The renderer tests this field up to the current closest mesh or ground hit.
The same visibility routine handles secondary and shadow rays.
SQM local (x,y,z) maps to Alaya (-x,-z,y) before uniform scale and world offset.
Set --radius to enclose the entire object about its local origin before scaling
(default 9). Geometry outside the bounding sphere can be clipped.
Use --color R G B for a single linear diffuse base color. Other objects, SQM
shaders, water, lights and cameras are ignored. No GPU or MCP support for SDF yet.

Supported geometry subset (Alaya parameter names, not full SSQ compatibility)
* sphere (radius r), box (half x y z), ellipsoid (radii x y z), Y-axis torus
  (major R) (minor r), all with optional (center x y z).
* capsule (a x y z) (b x y z) (radius r).
* Binary union, intersection, subtract, smooth-union and smooth-subtract (k r).
* translate (t x y z), scale (s positiveScalar), rotate (deg x y z),
  rotate-mat with nine row-major values, mirror (normal x y z) about origin.

## Alaya 3.1 Phase 2A

[Alaya Scene Language v0.1](ASL.md) stores a selected SDF tree, optional OBJ
reference, orbit camera, sun angle and CPU render settings in a text file.
With build/tower.obj present, run
`./alaya examples/Hybrid.alaya build/Hybrid31.png`.
Run `python3 test_scene.py` for the import and round-trip tests.

## Phase 2B — Alaya v0.2

Run `./alaya examples/Studio.alaya build/Studio.png` for a self-contained
CPU example with grouped SDF shapes, OBJ placements, named PBR materials,
a perspective camera and two lights. Keep examples/plinth.obj beside the scene.
See [ASL.md](ASL.md) for the syntax and `python3 test_graph.py` for verification.

## Phase 3 — Alaya 3.2 CPU / scene v0.3

Run `./alaya examples/Fusion.alaya build/Fusion.png` for mixed OBJ, SDF and
Wyvill metaballs. The OBJ dependency is examples/plinth.obj. See [ASL.md](ASL.md)
for field parameters. Run `python3 test_blob.py` for the density, visibility and
octree checks.

## Phase 4 — Alaya Modeler (local CPU preview)

Launch with `./alaya modeler` or double-click `AlayaModeler.command` on Mac.
The server binds to [127.0.0.1:8643](http://127.0.0.1:8643/) and opens the
default browser. Keep the terminal open. Stop with Ctrl+C. Use
`./alaya modeler --port 8644` if the default port is busy. Python 3.9+ and
a C++17 compiler are required. No external JavaScript packages.
When available, the local SQM sdfmodeler/js/sexpr.js serializer under
SQM_ROOT (default ~/sqm) formats the scene. A compact writer is built in.

- Choose Fusion or Studio, or use 開く to select a v0.2/v0.3 .alaya and its OBJ
  files together. Mesh paths must be plain filenames in the scene directory.
- Select a row on the left. Edit values on the right and press Enter or
  click outside the field. SDF parameters, Blob balls, shared OBJ vertex
  coordinates, transforms, lighting, PBR and camera values are editable.
  Use S 式 for advanced changes. Changes are held in the tab until downloaded.
- Drag the image to orbit on release. Scroll to change field of view.
  Select 移動 and drag ✥ to translate a root object on the camera plane.
  Numbered handles move individual balls on unrotated root Blob objects.
  Use numeric local transforms for children. Preview uses Alaya CPU at
  336 × 448, 4 spp, depth 1. Each new preview compiles the scene.
- レンダリング uses scene settings up to height 2048 and 256 spp.
  PNG downloads the displayed frame. 保存 ZIP downloads Scene.alaya
  and referenced OBJs. Unzip before reopening. Upload budget 32 MiB
  including JSON. Comments/formatting are not retained. Original files
  are not modified. Use trusted local assets.
- `python3 test_modeler.py` runs the Python backend and JavaScript event
  handlers with a lightweight Node DOM adapter, without opening a port.

## Phase 4B — WebGL2 preview

Run `./alaya modeler` for the editor with CPU output. Alternatively, run
`python3 make_modeler.py` and open `build/AlayaModeler.html` directly in a
WebGL2 browser. This portable HTML includes both examples, the plinth OBJ
and ZIP export. It runs offline without the CPU renderer or server validation.

- Select a row or click a visible object. Drag in 視点 to orbit, Shift-drag
  to pan and scroll to zoom. 移動, 回転 and 拡縮 change the selected transform.
  Child transforms are local. Enable ハンドル for root translations or individual
  balls of unrotated root fields. Edits update on drag and commit on release.
- Geometry is drawn by WebGL2. OBJ triangles and ray-cast fields share
  perspective depth. Uniform changes reuse compiled shaders. During drag
  the resolution is reduced. Lighting approximates the first eight lights,
  with no bounce lighting or cast shadows. Thin density features can be missed.
  Picking uses an 8-bit scene index. Use the tree for entries beyond index 255.
- CPU shows the low-resolution reference preview. レンダリング uses final CPU
  settings. Click WebGL to return to live editing. On the local server, WebGL
  initialization or shader failure falls back to CPU. PNG exports the current view.
- Tests from the project root after packaging:
  `python3 test_live.py`, `node modeler/test_offline.mjs`, `python3 test_modeler.py`.
  These exercise shader generation, draw commands, editor events and ZIP output;
  they do not measure hardware frame rates.

## Solid editing

The local server (`./alaya modeler`) and MCP (`alaya_solid`) use the same
`ALAYA_MODELER` selection as the pagoda builder. On Linux x86-64, Bob solid
editing requires Landlock ABI 6 or later. Bob runs with time and size limits
and only the job directory is available for model input/output. Start the server
with `ALAYA_MODELER=sculta` for a host without Landlock or a recipe using
unsupported Bob-Pipe operations. Saved OBJ recipe comments remain compatible.

The portable HTML (`python3 make_modeler.py`) keeps the bundled Sculta WASM
worker. It needs no local server or Node runtime for interactive modeling.

1. Select Radio and choose housing, handle or rim. Click ソリッドを編集.
   For a new part, choose ＋ Sculta ソリッド. The preset list includes Boolean
   operations, bevels, face and polygon extrusion, revolution and sweep.
2. Edit a parameter or change Sculta-Pipe directly. Drag the modal preview to
   rotate. A strict evaluation must succeed before applying. The worker stops
   after 15 seconds. Existing OBJs are supplied as input.obj in local coordinates.
3. Save ZIP retains the recipe and optional original input in the OBJ header.
   Reopen the extracted .alaya and its .obj files together. Mesh edits affect
   references to the same asset. Direct vertex edits discard the procedural
   recipe. Camera, materials and hierarchy stay in the .alaya scene.
4. グループ化 wraps the selection. 親グループ preserves local transforms.
   ＋ PBR 材質 adds a new editable material and assigns it to the selected
   object or instance.
5. SDF → OBJ samples 48 cells per axis using marching tetrahedra. Fine features
   may be lost. 凸 OBJ → SDF requires a closed convex polyhedron with shared
   edge indices, planar faces and at most 64 distinct planes. It builds an
   intersection of half-spaces. Save a backup before converting. Undo restores
   the original geometry in the current session.

Run `node modeler/test_solid.mjs` after packaging to evaluate the embedded WASM
and verify geometry round trips. `node modeler/test_offline.mjs` exports the
editable sample to build/Radio.zip.

## Phase 5 — native GPU rendering for Alaya scenes (Metal and CUDA verified)

The server edition of Modeler has an output selector. WebGL editing and the
CPU preview are independent of the final renderer. The offline HTML has no
native GPU output. For the command line, run from Alaya-Mac:

```sh
BACKEND=auto ./alaya examples/Fusion.alaya build/Fusion-auto.png
BACKEND=metal ALAYA_STRICT_GPU=1 ./alaya examples/Radio.alaya build/Radio-metal.png
BACKEND=cuda ALAYA_STRICT_GPU=1 ./alaya examples/Studio.alaya build/Studio-cuda.png
```

Scene renders default to CPU. Auto tries Metal on macOS and CUDA elsewhere.
For .alaya and sdf, GPU errors fall back to CPU unless ALAYA_STRICT_GPU=1.
Read the final backend log or the server's X-Alaya-Backend response header.
The original cached OBJ command retains its separate driver.

The CPU prepares mesh BVHs. CUDA builds eligible Blob octrees on the GPU by
default; `ALAYA_HOST_TREE=1` forces CPU tree construction without switching the
renderer. The device path traces OBJ, SDF and Blob together
and evaluates direct lights, PBR shading and secondary rays. SDF code and
numeric material and placement tables are generated per scene. Blob intersection
uses front-to-back octree traversal with conservative interval subdivision in leaves.
For large sets use blob-bulk to keep records out of generated source.
See [Phase 7C checks](ASL.md#phase-7c--device-octrees).
CUDA graph scenes containing Blobs use one sample per pixel per kernel launch
to avoid [a horizontal stripe artifact](ASL.md#cuda-blob-sample-batching).
Other CUDA scenes and Metal retain batches of four. The requested total samples
per pixel does not change.

CUDA requires nvcc with -arch=native and nvidia-smi. The startup policy requires
3072 MiB free before starting CUDA. After context creation, explicit allocations
must leave at least 2048 MiB free. This cannot guarantee memory for other
processes or future LLM requests. Leave CPU selected when sharing a busy GPU.

### RT cores (`BACKEND=optix`)

The same path tracer with triangle and fibre rays on the RT cores of an NVIDIA
card. SDFs and Blobs are still traced in software. It needs the CUDA setup above,
a driver with OptiX 8.1 and the OptiX headers, which are not part of this
repository (NVIDIA licence):

```sh
git clone -b v8.1.0 https://github.com/NVIDIA/optix-dev ~/optix-dev   # or set OPTIX_INCLUDE
BACKEND=optix ALAYA_STRICT_GPU=1 ./alaya examples/xmas/Xmas.alaya build/Xmas.pfm
```

The Christmas tree at 560 x 700 with 16 samples took 84.4 s on CUDA and 5.6 s
here (RTX 3080). The first render of a scene also compiles for some seconds, so
small scenes and sketches can be slower than CUDA. `auto` never selects it, and
the Modeler, the resident renderer and the OBJ command do not offer it.

`ALAYA_RT_FRAMES=frames.txt` renders a camera move in one process. Each line is
`eye.x eye.y eye.z at.x at.y at.z fov aperture focus picture.pfm`; the scene file
gives the size, the samples and everything else, and needs an `(aperture ..)` for
the lens to change. Frames go through the OptiX temporal denoiser
(`ALAYA_RT_RAW=1` leaves it out). Pictures that exist are skipped, so a stopped
film continues. `picture.pfm.distance` holds the distance to the first hit as
float32, top row first; it comes with the denoiser.

### Validation

- `python3 test_phase5.py` runs the generated device functions on the CPU.
- `python3 test_phase5.py metal`, `cuda` or `optix` runs strict
  comparisons at 108 × 144 with five samples, without CPU fallback. Hybrid
  needs build/tower.obj. The other tests run without it.
- `python3 test_ptx.py` is an optional unlinked sm_86 LLVM device-only probe.
  Set ALAYA_CLANG to an LLVM clang++ with NVPTX support. External math symbols
  are declared only. This does not replace nvcc, linking or an actual GPU test.
- On Mac, VerifyMetal.command runs strict tests and opens the final Fusion image.
  VerifyCUDA183.command checks available memory on bill-fox@192.168.0.183,
  copies a standalone test build to a new ~/opt/Alaya5-test-* folder only
  when memory permits, runs strict CUDA comparisons and downloads Fusion.
  It leaves the existing MCP, LLM and installed Alaya version untouched.

## Fast CPU path (fastcpu.hpp)
x86-64 CPU builds use an 8-wide BVH (parallel binned SAH) with AVX2 8-triangle intersection
in place of the scalar BVH. This covers .alaya scenes too: SDF/implicit surfaces are still marched
by the scalar code after the BVH, and shaders (shader.core), volumes and glass are unchanged.
Plain triangle builds (run.py) additionally use a wavefront integrator with ray packets.
Not used for GPU, DEVICE or CLOUDS builds. ALAYA_SCALAR=1 at run time, or ALAYA_NO_FAST at
build time, selects the scalar renderer.

### Volume density bake (CPU, opt-in)

`ALAYA_VOLUME_BAKE=<cell size>` (for example `0.1`, in scene units) samples every `(volume ...)` shader once on a grid and reads it back trilinearly, for view and shadow rays alike. It is an approximation, so it is off by default. The grid is capped at 60M cells. Without the variable, volumes are evaluated exactly as before (the DR `init()` now runs once per thread and slot, with identical output).
