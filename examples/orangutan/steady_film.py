"""Averages every frame with its neighbours, moved along the optical flow: python3 steady_film.py IN OUT   (OpenCV)
The denoiser keeps other details in every frame; this calms them without smearing what moves."""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2, numpy as np
src, dst = map(Path, sys.argv[1:3]); dst.mkdir(parents=True, exist_ok=True); names = sorted(src.glob('*.png')); cv2.setNumThreads(1)
def work(i):
    a = cv2.imread(str(names[i])); g = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY); h, w = g.shape
    grid = np.stack(np.meshgrid(np.arange(w), np.arange(h)), -1).astype('f4'); total, weight = a.astype('f4'), np.ones((h, w, 1), 'f4')
    dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    for k in (-3, -2, -1, 1, 2, 3):
        if not 0 <= i+k < len(names): continue
        b = cv2.imread(str(names[i+k])); m = grid+dis.calc(g, cv2.cvtColor(b, cv2.COLOR_BGR2GRAY), None); b = cv2.remap(b, m, None, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).astype('f4')
        d = cv2.GaussianBlur(np.abs(a-b).mean(2), (0, 0), 1.5); q = np.exp(-(d/11)**2)[..., None]*(1-.12*abs(k)); total += q*b; weight += q
    cv2.imwrite(str(dst/names[i].name), (total/weight).round().clip(0, 255).astype('u1'))
with ThreadPoolExecutor(16) as pool: list(pool.map(work, range(len(names))))
