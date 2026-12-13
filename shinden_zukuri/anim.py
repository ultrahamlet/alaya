"""Render an orbiting + dolly camera animation of the shinden-zukuri scene."""
import math, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from topng import ppm_to_png

BIN = os.path.join(HERE, "renderer", "render_wc")   # GPU fork (m11 water / m12 grass)
OBJ = os.path.join(HERE, "shinden_stageD.obj")
FR = os.path.join(HERE, "frames")
os.makedirs(FR, exist_ok=True)

N = int(os.environ.get("ANIM_N", "180"))   # frames
FPS = 24
H = 640          # width = 3/4 H (renderer fixed aspect)
SPP = 32
TZ = 2.3         # look-at height (renderer aims at x=0,y=0 axis)

for i in range(N):
    t = i / N
    yaw = 360.0 * t                       # full revolution, seamless loop
    span = 30 + 14 * math.cos(2 * math.pi * t)   # dolly: wide->close->wide
    el = 14 + 4 * math.sin(2 * math.pi * t)      # gentle bob (keep <~20 to avoid water glare)
    ppm = os.path.join(FR, "f%03d.ppm" % i)
    png = os.path.join(FR, "f%03d.png" % i)
    subprocess.run([BIN, OBJ, ppm, str(H), str(SPP),
                    "%.3f" % yaw, "%.3f" % el, str(TZ), "%.2f" % span,
                    "3", "-51", "1", "0.92"], check=True)
    ppm_to_png(ppm, png)
    os.remove(ppm)
    if i % 30 == 0:
        print("frame %d/%d  yaw=%.0f span=%.1f el=%.1f" % (i, N, yaw, span, el), flush=True)

print("DONE_FRAMES", N, flush=True)