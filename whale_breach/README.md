# Alaya whale breach | procedural humpback + smooth-shading renderer fork

A 14 m humpback whale in a breach pose, modeled procedurally and rendered
with the path tracer at the repository root. 19,244 triangles, 9,682
vertices, no degenerate faces. Materials reuse the existing slots: m4 dark
slate for the dorsal side, the default cream material for belly and fin
undersides (counter-shading), m1 dark brown for the eyes.

## Geometry

`whale_main.py` assembles every part in a canonical local frame (x nose to
tail, y lateral, z up), runs numeric attachment asserts, applies the breach
pose (27 deg pitch, 7 deg roll) and writes an OBJ with one `sm 1` directive.

- Body: lofted rings along a gentle swimming arch. Humpback profile
  (broad rounded head, greatest girth mid-body, narrow caudal peduncle),
  mouth-line crease on both flanks, jaw/rostrum tubercles, seven shallow
  throat pleats, subtle organic noise so the surface is not CG-perfect.
- Tail flukes, flipper and dorsal fin: one generic watertight slab builder
  (planform columns + thickness function + camber). Roots are buried inside
  the body; asserts require every root vertex to be strictly inside, so no
  open rim can ever show.
- The cream/dark boundary is not a per-quad decision: triangles crossing the
  iso-line of `boundary_field(t, phi)` are split exactly along it, with
  crossings cached per shared edge (watertight, no T-junction cracks).

Checks printed by `whale_main.py`: per-part bounding boxes, root-inside
counts (flipper 30/30 and 30/30, dorsal 34/34), tail vertices strictly
inside the peduncle (37), world clearance above the ground plane (z_min
1.6 m > 0.8 m assert), degenerate-triangle audit (0).

## Renderer fork (root render.cpp and path.h)

Smooth shading is gated by an OBJ directive, so existing scenes keep their
exact previous behavior:

- `sm 1` in the OBJ enables crease-aware smooth shading.
- Pass 1: per connected shell, a BFS unifies face winding across shared
  edges (mixed winding poisoned normal averaging; the raw whale mesh had
  1.0 percent opposite-winding interior edges, 8 percent on the eyes).
- Pass 2: corner normals average adjacent faces whose normals are within
  70 degrees, so sharp creases stay flat and organic surfaces interpolate.
- `path.h`: Primitive carries three corner normals; Hit carries barycentric
  u,v; the integrator interpolates the normal at the hit point. Scenes
  without `sm` take the original face-normal path untouched.

CUDA and Metal include the same headers, so both backends gain the mode
automatically (cuda.cu / metal.mm unchanged).

## Verification record

- Controlled synthetic scene (`synth_test.py`, cube + UV sphere): cube
  crease deviation 0.0 deg (sharp edges kept), sphere smoothed (mean corner
  deviation 12.1 deg), mismatched shared-vertex normals 0 of 432 edges
  after the winding pass (32 before it).
- Tower regression: rendering `shinden_zukuri` / pagoda OBJs (no `sm` line)
  with old and new binaries produced byte-identical PPM output, twice.
- CPU vs CUDA on the whale scene (`check_gpu.py cuda`): mean absolute
  error 0.0017 of 255 (threshold 6).
- Visual A/B at identical cameras: flat shading showed rectangular facet
  patches on the flank; smooth shading shows continuous gradients. The
  remaining diagonal bands are the modeled throat pleats, and the mottling
  is the m4 material noise, both intentional.
- Discarded metric, recorded for honesty: a Laplacian high-pass energy over
  rendered pixels did not react (sampling grain floor dominates); it was
  dropped as evidence in favor of the synthetic test and byte regression.

## Files

- `whale_gen.py` shared helpers; `whale_body.py` profile/loft/boundary
  field; `whale_slab.py` appendage builder and spheres; `whale_parts.py`
  placement (flukes, flipper, dorsal fin, eyes); `whale_mesh.py` OBJ writer.
- `whale_main.py` assembly + asserts + pose; run it inside the Alaya2 tree
  or edit OUT to point at a build directory; it writes `tower.obj`.
- `focus_render.py` emits a variant OBJ with one part moved over the camera
  target axis (the Alaya camera always looks at (0, 0, targetZ)).
- `ppm2png.py` PPM to PNG converter; `synth_test.py` smoother control test.
- `whale_humpback.obj` final mesh; `whale_breach.png` hero render (720 px,
  16 spp, depth 3); `whale_boundary_closeup.png` smooth-boundary evidence.

## Known limits

No water surface exists in the renderer world, so the breach reads against
the ground plane with its shadow. Blowhole is not modeled. Throat pleats and
the mouth crease are geometrically verified but subtle under sun-and-sky
lighting from below. The Metal backend was compile-checked only on Linux.
