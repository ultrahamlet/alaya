# Kitchen 1976

An American family kitchen circa 1976, with avocado-green appliances, oak cabinets, floral curtains, and afternoon sunlight. The generator uses the Python standard library and produces an editable Alaya scene and 31 OBJ mesh groups.

From the repository root, generate the scene and render it with the CPU backend.

```sh
python3 examples/kitchen1970s/make.py
BACKEND=cpu ./alaya examples/kitchen1970s/scene/Kitchen1976.alaya build/Kitchen1976.png
```

The default frame is 1280 × 720 at 64 samples per pixel and path depth 6. The generator accepts `--out`, `--height`, `--spp`, and `--depth`. On a CUDA host, set `BACKEND=cuda ALAYA_STRICT_GPU=1` to require CUDA. On a Metal host, use `BACKEND=metal ALAYA_STRICT_GPU=1`.

## Recorded render times

These are single runs at the default settings. The CUDA job used the Alaya MCP scene renderer with the generated scene and OBJ assets.

| Backend | Hardware or host | Measured stage | Time |
| --- | --- | --- | ---: |
| CPU | MacBook Air | Alaya shading | 448.159 s |
| Metal | MacBook Air | Alaya shading | 268.494 s |
| Metal | MacBook Air | Local CLI wall time | 270.740 s |
| CUDA | GeForce RTX 3080 | MCP render processing, including compilation and PNG encoding | 30.627 s |
| CUDA | GeForce RTX 3080 | End-to-end wall time, including SSH transfer | 31.613 s |

Denoising time is excluded from the measurements.
