# Alaya

Alaya is a procedural modeling and path tracing project. The original Mac development version lives at the repository root. The independently developed [Heian residence scene](shinden_zukuri/) retains its own renderer, water, grass and camera animations.

![Horyuji pagoda rendered with Alaya](Beauty.png)

## Build the pagoda

Run in the repository root on macOS or Linux with Python 3.9+, Node.js 22+ and a C++17 compiler.

```sh
python3 run.py build 480 12
python3 run.py cached 800 16
python3 run.py detail
python3 test_mcp.py
```

The first command builds the geometry from scratch with the bundled Sculta WASM distribution. The other modes reuse the generated OBJ. Each run updates build/result.png. Copy the output before running again to keep a particular view. CURVE=1.2 scales the eave lift during a build.

The original pagoda model is an exterior study. model.cpp lays out the structural parts and curved roof surfaces. kernel.py runs the Sculta CLI in batches. render.cpp and path.h implement the BVH and path integrator. CPU is the default. With a supported GPU toolchain, use python3 check_gpu.py cuda or python3 check_gpu.py metal after building. CUDA was tested on an RTX 3090. Metal needs device validation.

## MCP

Run python3 server.py for stdio after building. The three tools inspect, regenerate and render the pagoda. For a CPU-only Unix socket worker run python3 resident.py serve and use python3 resident.py relay from a client. Run only one worker per build directory.

For the optional loopback HTTP adapter, generate a private 64-character hex key in ~/.cache/alaya-mcp/http.key with permissions 0600 after starting the worker. Run python3 streamable_http.py serve, then python3 streamable_http.py test in another terminal. The endpoint is http://127.0.0.1:8765/mcp and requires X-Alaya-Key. Keep keys and machine-specific configuration outside Git. bridge183_cpu.py is an optional local llama-server client.

## Development

Develop the shared renderer and MCP code at the root on main. Keep scene-specific changes in their scene directories. For a deployment checkout, commit local changes on a separate branch and update a clean main with git pull --ff-only.

## Dependencies

The separate Sculta archive contains the upstream source and WASM for [wrong-nebula/sculta](https://github.com/wrong-nebula/sculta/tree/e6abfe4393e367d77213e9663e30d0542ac92b38). It retains its upstream GPL-3.0-or-later license, see SCULTA-LICENSE. The repository's existing LICENSE is unchanged.
