#!/usr/bin/env python3
"""鎌倉高校前の踏切を、標準の Alaya と enoden の .lisp シェーダーだけで描くシーンを作る。

  python3 make_crossing.py MESH_DIR OUT_DIR [--height 1080] [--spp 256]

MESH_DIR  enoden_crossing_alaya/scene (make.py が作った OBJ)
OUT_DIR   ここに Crossing.alaya と、足りない形 (空のドーム、路面標示、標識の文字) を書く
"""
import argparse, math, os
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument('meshes', type=Path); ap.add_argument('out', type=Path)
ap.add_argument('--height', type=int, default=1080); ap.add_argument('--spp', type=int, default=256)
ap.add_argument('--depth', type=int, default=5)
ap.add_argument('--mist', type=float, default=.0035, help='光の筋が出る霞の濃さ (1 m あたり)。0 で無し')
ap.add_argument('--bodycam', action='store_true', help='lens distortion, slight defocus and film-like grading')
A = ap.parse_args()
A.out.mkdir(parents=True, exist_ok=True)
HERE = Path(__file__).resolve().parent
EXPO = .50           # 標準の Alaya は露出が固定なので、光の側を絞って合わせる
LIFT = 8.0            # 標準の Alaya は z=0 に地面があるので、海面 (-6) ごと持ち上げる
YAW = math.radians(18); TC, TS = math.cos(YAW), math.sin(YAW)
saz, sel = math.radians(22.3), math.radians(6.1)
SUN = np.array([math.sin(saz)*math.cos(sel), math.cos(saz)*math.cos(sel), math.sin(sel)])


def L(v):
    v = np.atleast_2d(np.asarray(v, float)); r = v.copy()
    r[:, 0] = v[:, 0]*TC+v[:, 1]*TS; r[:, 1] = -v[:, 0]*TS+v[:, 1]*TC
    return r


def ty(x, y): return x*TS+y*TC
def roadz(y):
    s = -(np.asarray(y, float)+5); return .14*(np.sqrt(s*s+2.2)+s)/2
def slope(x, y): return roadz(y)+.012*(1-((x+.1)/3.7)**2)


def save(name, v, f, smooth=True):
    with open(A.out/f'{name}.obj', 'w') as h:
        if smooth: h.write('sm\n')
        np.savetxt(h, v, 'v %.5f %.5f %.5f'); np.savetxt(h, np.asarray(f)+1, 'f %d %d %d')


def read(name):
    v, f = [], []
    for line in open(A.meshes/f'{name}.obj'):
        if line[0] == 'v': v.append([float(x) for x in line.split()[1:4]])
        elif line[0] == 'f': f.append([int(x)-1 for x in line.split()[1:4]])
    return np.array(v), np.array(f)


# --- 空のドーム (内側から見る球)
a = np.linspace(0, math.pi, 33)[:, None]; b = np.linspace(0, 2*math.pi, 65)[None]
P = np.stack([np.sin(a)*np.cos(b), np.sin(a)*np.sin(b), np.cos(a)*np.ones_like(b)], -1).reshape(-1, 3)*15500
i = np.arange(33*65).reshape(33, 65); q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
save('sky', P, np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), False)

# --- 舗装を、坂道 / 踏切の敷板 / 国道 に分ける (錆色と轍の出し分け)
v, f = read('road'); c = v[f].mean(1); k = ty(c[:, 0], c[:, 1])
for name, m in (('slope', k < -2.35), ('deck', (k >= -2.35) & (k < 2.35)), ('route', k >= 2.35)):
    g = f[m]; u, inv = np.unique(g, return_inverse=True); save(name, v[u], inv.reshape(-1, 3))

# --- 路面標示と標識の文字: 画素ごとの四角を並べた薄い面
verts, faces = {'white': [], 'orange': []}, {'white': [], 'orange': []}
def patch(kind, X, Y, Z):
    m, n = X.shape; i = np.arange(m*n).reshape(m, n)+sum(len(x) for x in verts[kind])
    verts[kind].append(np.stack([X, Y, Z], -1).reshape(-1, 3))
    q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
    faces[kind].append(np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]))
UP = .004
def strip(x0, x1, y0, y1, step=.25):
    x = np.linspace(x0, x1, max(2, int(abs(x1-x0)/step)+2)); y = np.linspace(y0, y1, max(2, int(abs(y1-y0)/step)+2))
    X, Y = np.meshgrid(x, y, indexing='ij'); patch('white', X, Y, slope(X, Y)+UP)
for n in range(6): strip(-2.7+.9*n, -2.7+.9*n+.45, -9.4, -6.4)
strip(-2.75, 2.8, -11.35, -10.9)
for s in (-1, 1): strip(s*2.72, s*2.86, -45.5, -11.8)
def band(kind, x0, x1, y0, y1, z):
    x = np.linspace(x0, x1, 80); y = np.array([y0, y1]); X, Y = np.meshgrid(x, y, indexing='ij')
    w = L(np.stack([X, Y, 0*X], -1).reshape(-1, 3)).reshape(80, 2, 3); patch(kind, w[..., 0], w[..., 1], 0*X+z+UP)
band('white', -155, 155, 5.55, 5.70, -.25); band('white', -155, 155, 12.35, 12.50, -.25); band('orange', -155, 155, 8.945, 9.095, -.25)


def glyphs(mask, place):
    """白い画素の横並びを 1 枚の四角にまとめ、place(u, v) (どちらも 0..1) で空間に置く"""
    H, W = mask.shape; V, F = [], []
    for r in range(H):
        d = np.diff(np.r_[0, mask[r].astype(int), 0]); s, e = np.where(d == 1)[0], np.where(d == -1)[0]
        for p, t in zip(s, e):
            n = max(1, math.ceil((t-p)/24)); w = np.linspace(p, t, n+1)/W
            for a0, a1 in zip(w, w[1:]):
                j = len(V); V += [(a0, r/H), (a1, r/H), (a1, (r+1)/H), (a0, (r+1)/H)]; F += [(j, j+1, j+2), (j, j+2, j+3)]
    V = np.array(V); return place(V[:, 0], V[:, 1]), np.array(F)


N = 384; jp = lambda n: ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc', n)
def tile(draw, n=N):
    im = Image.new('L', (2*n, 2*n)); draw(im, ImageDraw.Draw(im), 2*n); return np.asarray(im.resize((n, n), Image.LANCZOS)) > 127
def tomare(im, d, n):
    for i, ch in enumerate('止まれ'):
        g = Image.new('L', (300, 300)); ImageDraw.Draw(g).text((150, 150), ch, 255, font=jp(270), anchor='mm')
        im.paste(g.crop(g.getbbox()).resize((int(n*.94), int(n*.30)), Image.LANCZOS), (int(n*.03), int(n*(.01+i*.34))))
def stop(im, d, n):
    d.text((n/2, n*.27), '止まれ', 255, font=jp(int(n*.19)), anchor='mm')
    d.line([(n*.045, n*.035), (n*.955, n*.035), (n*.5, n*.955), (n*.045, n*.035)], 255, int(n*.018))
def warn(im, d, n):
    q = n/2; d.line([(q, n*.045), (n*.955, q), (q, n*.955), (n*.045, q), (q, n*.045)], 255, int(n*.02))
    d.rounded_rectangle((n*.30, n*.36, n*.70, n*.60), int(n*.04), 255)
    for i in range(3): d.rectangle((n*(.34+i*.115), n*.41, n*(.43+i*.115), n*.50), 0)
    for i in (.38, .62): d.ellipse((n*(i-.04), n*.585, n*(i+.04), n*.665), 255)
    d.line([(n*.28, n*.69), (n*.72, n*.69)], 255, int(n*.02)); d.line([(n*.42, n*.36), (n*.5, n*.29), (n*.58, n*.36)], 255, int(n*.012))
def arrow(im, d, n): d.polygon([(n*.10, n*.5), (n*.34, n*.14), (n*.34, n*.36), (n*.88, n*.36), (n*.88, n*.64), (n*.34, n*.64), (n*.34, n*.86)], 255)
def name(im, d, n):
    for y, s, k in ((.2, '江ノ島電鉄', .14), (.48, '鎌倉高校前', .18), (.76, '1号踏切', .18)): d.text((n/2, n*y), s, 255, font=jp(int(n*k)), anchor='mm')
def ground(u, w):
    x = -1.95+1.75*u; y = -11.9-8.6*w; return np.stack([x, y, slope(x, y)+UP], -1)
V, F = glyphs(tile(tomare), ground)
off = sum(len(x) for x in verts['white']); verts['white'].append(V); faces['white'].append(F+off)
for kind in verts: save('marking_'+kind, np.vstack(verts[kind]), np.vstack(faces[kind]))
px, py = -3.52, -12.9; pz = float(roadz(py)); R = np.array([TC, -TS, 0.])
def plate(c, right, w, h, lift):
    c = np.asarray(c, float); right = np.asarray(right, float); back = np.cross([0, 0, 1.], right)   # 手前向きに浮かせる
    return lambda u, t: c-back*lift+(u-.5)[:, None]*right*w+(.5-t)[:, None]*np.array([0, 0, 1.])*h
for nm, fn, pl in (('glyph_stop', stop, plate((px, py-.049, pz+2.0), (1, 0, 0), .80, .70, .002)),
                   ('glyph_warn', warn, plate((px, py-.049, pz+2.78), (1, 0, 0), .84, .84, .002)),
                   ('glyph_arrow', arrow, plate(L([(-4.35, -2.75-.111, 1.92)])[0], R, .68, .24, .002)),
                   ('glyph_name', name, plate(L([(-4.35, -2.75-.075, 1.41)])[0], R, .60, .42, .002))):
    save(nm, *glyphs(tile(fn), pl))

# --- 材質: どれも enoden の .lisp
def rgb(*c): return ' '.join(f'{x*EXPO:.4f}' for x in c)
H = f'(haze .00045) (haze-away {rgb(.36, .32, .36)}) (haze-sun {rgb(1.10, .66, .34)})'
def z(h): return f'{h+LIFT:.4f}'
axis = f'{TC:.6f} {-TS:.6f} 0'
SC = f'(sun-color {rgb(15.5, 9, 4.3)})'
S = {   # 名前: (色, シェーダー, 引数)
 'sky': ('1 1 1', 'enosky', f'(gain {EXPO})'),
 'sea': ('.5 .5 .5', 'enosea', '(shore-angle 18)'),
 'slope': ('.5 .5 .5', 'enoasphalt', '(lane .95) (edge 2.65)'),
 'deck': ('.5 .5 .5', 'enoasphalt', '(rust-wash .30)'),
 'route': ('.5 .5 .5', 'enoasphalt', ''),
 'marking_white': ('.5 .5 .5', 'enoasphalt', '(paint 1) (lane .95)'),
 'marking_orange': ('.5 .5 .5', 'enoasphalt', '(paint 1) (paint-color .62 .34 .045)'),
 'concrete': ('.5 .5 .5', 'enoconcrete', '(angle 18)'),
 'wallconc': ('.5 .5 .5', 'enoconcrete', '(angle 18)'),
 'pole': ('.5 .5 .5', 'enoconcrete', '(streak .30) (moss 0) (stain 0)'),
 'stone': ('.5 .5 .5', 'enostone', ''),
 'ballast': ('.5 .5 .5', 'enoballast', ''),
 'white': ('.66 .645 .60', 'enopaint', '(rough .46) (rust .335) (rust-scale 6.5) (salt .35) (streak .30)'),
 'yellow': ('.66 .37 .03', 'enopaint', '(rust .36) (rust-scale 5)'),
 'stripe': ('.66 .37 .03', 'enopaint', '(rust .36) (rust-scale 5) (band 2.9)'),
 'arm': ('.70 .40 .03', 'enopaint', f'(rust 0) (salt .35) (band 1.65) (band-axis {axis})'),
 'black': ('.02 .02 .021', 'enopaint', '(rough .45) (rust .30) (salt .28)'),
 'orange': ('.62 .17 .022', 'enopaint', '(rust .36) (rust-scale 4.5)'),
 'stopsign': ('.50 .02 .022', 'enopaint', '(rough .34) (rust .30) (salt .22)'),
 'glyph_stop': ('.74 .73 .70', 'enopaint', '(rough .34) (rust .30) (salt .22)'),
 'warnsign': ('.70 .43 .025', 'enopaint', '(rough .34) (rust .32) (salt .25)'),
 'glyph_warn': ('.02 .02 .02', 'enopaint', '(rough .34) (rust .32) (salt .25)'),
 'nameplate': ('.70 .68 .62', 'enopaint', '(rough .40) (rust 0) (salt .20)'),
 'glyph_name': ('.03 .03 .04', 'enopaint', '(rough .40) (rust 0) (salt .10)'),
 'dirbox': ('.016 .016 .016', 'enopaint', '(rough .35) (rust 0) (salt .05)'),
 'wire': ('.018 .017 .016', 'enopaint', '(rough .55) (rust 0) (salt 0)'),
 'skin': ('.42 .25 .17', 'enopaint', '(rough .60) (rust 0) (salt 0)'),
 'galva': ('.5 .5 .5', 'enogalva', ''),
 'rail': ('.5 .5 .5', 'enorail', '(angle 18)'),
 'sleeper': ('.12 .085 .06', 'enowood', '(grain 7 22 1) (rough .92)'),
 'wood': ('.26 .105 .038', 'enowood', '(grain 34 34 2.2) (rough .30)'),
 'green': ('.014 .125 .060', 'enolivery', f'(angle 18) (skirt {z(.62)})'),
 'cream': ('.74 .55 .27', 'enolivery', f'(angle 18) (skirt {z(.62)})'),
 'leaf': ('.5 .5 .5', 'enofoliage', '(glow .22) '+SC),
 'grass': ('.5 .5 .5', 'enofoliage', '(leaf-a .075 .095 .028) (leaf-b .26 .215 .085) (glow .55) '+SC),
 'soil': ('.15 .105 .062', 'enosoil', '(grow .8)'),
 'sand': ('.12 .10 .078', 'enosoil', '(contrast .3)'),
 'island': ('.030 .040 .022', 'enosoil', f'(scale .05) (contrast 1.2) (bump-size 5) (shore {z(7)})'),
 'roof': ('.12 .125 .12', 'enopaint', '(rough .62) (rust .30) (rust-scale 2.5) (salt .1) (streak .3)'),
 'under': ('.040 .032 .026', 'enosoil', '(scale 6) (rough .82) (bump-amount 0)'),
 'glass': ('.5 .5 .5', 'enowindow', f'(angle 18) (floor-z {z(.92)}) (ceiling-z {z(2.80)}) (interior {EXPO*.75})'),
 'glasslens': ('.5 .5 .5', 'enolamp', '(lens .30 .30 .28) (power 0)'),
 'redon': ('.5 .5 .5', 'enolamp', '(lens .30 .02 .02) (power 34)'),
 'redoff': ('.5 .5 .5', 'enolamp', '(power 0)'),
 'glyph_arrow': ('.5 .5 .5', 'enolamp', f'(glow 1 .068 .022) (power 7) (hot 0) (led .0185) (led-u {axis})'),
 'head': ('.5 .5 .5', 'enolamp', '(lens .3 .3 .3) (glow 1 .80 .50) (power 44) (hot 0)'),
 'mirror': ('.5 .5 .5', 'enomirror', ''),
}
MADE = {'sky', 'slope', 'deck', 'route', 'marking_white', 'marking_orange', 'glyph_stop', 'glyph_warn', 'glyph_arrow', 'glyph_name'}
rel = lambda p: os.path.relpath(p, A.out).replace(os.sep, '/')
out = []
for k, (col, sh, par) in S.items():
    haze = '' if k == 'sky' else ' '+H
    out.append(f'  (material "{k}" (color {col}) (roughness .6) (metallic 0)\n    (shader "{rel(HERE/(sh+".lisp"))}"{" "+par if par else ""}{haze}))')
for k in S:
    src = f'{k}.obj' if k in MADE else rel(A.meshes/f'{k}.obj')
    out.append(f'  (object "{k}_mesh" (material "{k}") (offset 0 0 {LIFT}) (mesh "{src}"))')

cam = np.array([.55, -27.2, float(roadz(-27.2))+1.62+LIFT]); caz, cel = math.radians(9.5), math.radians(-3.6)
aim = cam+10*np.array([math.sin(caz)*math.cos(cel), math.cos(caz)*math.cos(cel), math.sin(cel)]); roll = math.radians(-.6)
D = 14500.; sun = SUN*D+[0, 0, LIFT]
vec = lambda p: ' '.join(f'{x:.5f}' for x in p)
lamp = lambda p: vec(L([p])[0]+[0, 0, LIFT])
FOV, LENS, GRADE = 36, '', ''
if A.bodycam:
    FOV = math.degrees(2*math.atan(.965*math.tan(math.radians(18))))  # .965 makes up for the view that the distortion adds
    LENS = ' (aperture .0016) (focus 19) (distortion .085 .03)'
    GRADE = '''
  (grade (auto .2) (exposure .068) (balance .94 1 1.10) (bloom .07) (vignette .16)
    (saturation 1.12) (fringe .0006) (grain .013) (despeckle 4))'''
head = f'''; make_crossing.py が書いたシーン。標準の Alaya でそのまま描ける。
(scene (version 0.2)
  (camera (from {vec(cam)}) (at {vec(aim)}) (up {math.sin(roll):.6f} 0 {math.cos(roll):.6f}) (fov {FOV:.4f}){LENS})
  (render (height {A.height}) (spp {A.spp}) (depth {A.depth}) (aspect 1.7777778)){GRADE}
  (light "sun" (position {vec(sun)}) (color 1 .58 .277) (intensity {15.5*EXPO*D*D:.1f}))
  (light "headlights" (position {lamp((1.45, 0, 1.26))}) (color 1 .77 .46) (intensity {26*EXPO}))
  (light "signal near" (position {lamp((-4.65, -3.30, 2.40))}) (color 1 .054 .023) (intensity {1.3*EXPO}))
  (light "signal far" (position {lamp((5.05, 2.5, 2.40))}) (color 1 .05 .021) (intensity {2.4*EXPO}))
'''
MIST_SHADER = rel(HERE/"enohaze.lisp")
mist = f'''  (volume "mist" (shader "{MIST_SHADER}" (density {A.mist}) (base {LIFT-1}) (falloff 7) (patchy .45) (patch-size 11))
    (min -34 -34 {LIFT-3}) (max 40 36 {LIFT+16}) (anisotropy .62) (ambient {rgb(.30, .24, .25)}) (steps 8) (shadow-steps 2))
''' if A.mist > 0 else ''
(A.out/'Crossing.alaya').write_text(head+mist+'\n'.join(out)+'\n)\n', encoding='utf-8', newline='\n')
print('wrote', A.out/'Crossing.alaya', len(S), 'materials')
