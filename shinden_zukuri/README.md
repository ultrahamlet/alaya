# Alaya — Heian shinden-zukuri (path-traced)

A path-traced render of a Heian-period **shinden-zukuri** compound set in a pond
garden, produced with a private fork of the Alaya2 path tracer.

## Composition
Central main hall + east/west wings joined by covered corridors (rōka), with a
raised-floor veranda (engawa), vermilion lacquered columns, cypress-bark
(kiwada-style) gable roofs with a gentle *sori* curve, stone steps, and a
reflective pond on a green lawn.

## Contents
- `gen.py` — procedural OBJ generator. Emits per-object PARTS so the renderer can
  derive object-local texture origins. Builds the full compound + pond garden.
- `renderer/` — fork of Alaya2. Adds materials **m11 water** (smooth dielectric,
  sky-reflective) and **m12 grass**, **object-local texture coordinates**
  (`Primitive.org` → `pl = p - org`), **water ripple normals**, and subtle
  **shoji washi-fibre noise**. Builds CPU (`render_w`) and CUDA (`render_wc`).
  Upstream Alaya2 is left untouched.
- `anim.py` — orbiting + dolly camera animation (full 360° revolution).
- `anim_shoji.py` — shoji close-up clip (push-in + gentle pan).
- `topng.py` — converts renderer PPM output to PNG (no external deps).
- `shinden_stageD.obj` — final model mesh.

## Materials
`m0` wood · `m1` bark/dark · `m2` vermilion · `m3` plaster/shoji · `m6` stone ·
`m9` door(brown) · fork adds **`m11` water**, **`m12` grass**.
Water/grass colours require the forked renderer (stock Alaya2 rejects m11/m12).

## Build & render
```bash
# CPU renderer
c++ -O3 -std=c++17 -pthread renderer/render.cpp -o renderer/render_w
# CUDA renderer (needs nvcc + GPU)
nvcc -O3 -std=c++17 -DGPU -arch=native renderer/render.cpp renderer/cuda.cu -o renderer/render_wc

# regenerate the model  -> shinden_stageD.obj
python3 gen.py

# render one frame:  <obj> <out.ppm> H spp yaw el targetZ span depth sun texture exposure
renderer/render_w shinden_stageD.obj out.ppm 900 56 150 13 2.3 42 3 -51 1 0.92
python3 topng.py out.ppm out.png

# animations (GPU renderer; frames -> ffmpeg)
SJ_SPP=256 python3 anim_shoji.py        # writes frames_shoji/
ffmpeg -framerate 24 -i frames_shoji/s%03d.png -c:v libx264 -pix_fmt yuv420p out.mp4
```

## Notes
- Camera look-at is fixed to the x=0,y=0 axis; frame the compound accordingly.
- Render noise is Monte-Carlo: raise `spp` (e.g. 256) for clean shoji/water.