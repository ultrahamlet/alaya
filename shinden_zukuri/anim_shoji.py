"""Short close-up animation of the shoji facade (push-in + gentle pan)."""
import os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from topng import ppm_to_png

BIN = os.path.join(HERE, "renderer", "render_wc")
OBJ = os.path.join(HERE, "shinden_stageD.obj")
FR = os.path.join(HERE, "frames_shoji")
os.makedirs(FR, exist_ok=True)

N = int(os.environ.get("SJ_N", "84"))            # ~3.5 s @ 24 fps
H = int(os.environ.get("SJ_H", "720"))
SPP = int(os.environ.get("SJ_SPP", "40"))
TZ = float(os.environ.get("SJ_TZ", "1.6"))       # look-at height (shoji centre)
EL = float(os.environ.get("SJ_EL", "9"))         # near-horizontal
SPAN0, SPAN1 = 16.0, 9.0                         # push in (wide -> tight)
YAW0, YAW1 = 172.0, 188.0                        # gentle pan across facade

for i in range(N):
    t = i / max(1, N - 1)
    span = SPAN0 + (SPAN1 - SPAN0) * t
    yaw = YAW0 + (YAW1 - YAW0) * t
    ppm = os.path.join(FR, "s%03d.ppm" % i)
    png = os.path.join(FR, "s%03d.png" % i)
    subprocess.run([BIN, OBJ, ppm, str(H), str(SPP),
                    "%.2f" % yaw, "%.2f" % EL, str(TZ), "%.2f" % span,
                    "3", "-51", "1", "0.92"], check=True)
    ppm_to_png(ppm, png)
    os.remove(ppm)
    if i % 20 == 0:
        print("frame %d/%d  span=%.1f yaw=%.0f" % (i, N, span, yaw), flush=True)

print("DONE_SHOJI", N, flush=True)