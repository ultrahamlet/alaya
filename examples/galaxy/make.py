"""A spiral galaxy made of spheres only: python3 make.py [SHARE]
Writes the .f32 files and Galaxy.alaya. SHARE < 1 makes fewer, larger spheres for a quick look.
Stars are small glowing spheres, dust is dark spheres that hide the stars behind them."""
import math, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
SHARE = float(sys.argv[1]) if len(sys.argv) > 1 else 1.
R = np.random.default_rng(11)
C = np.array([0, 0, 100.])                     # the renderer has a ground at z = 0: stay far above it
NR, NA = 2048, 4096                            # maps over log radius and angle
L0, L1 = math.log(.12), math.log(16.)
lr = np.linspace(L0, L1, NR, endpoint=False)[:, None]; rad = np.exp(lr); ang = np.linspace(0, 2*math.pi, NA, endpoint=False)[None]
PITCH = math.tan(math.radians(23)); objects, total = [], 0

def noise(slope, along=1., low=2.):
    """Fractal noise, periodic in angle. along > 1 stretches it along the arms."""
    k = np.fft.fftfreq(NR, 1/NR)[:, None]*2*math.pi/(L1-L0); m = np.fft.rfftfreq(NA, 1/NA)[None]
    a, b = (k*1.+m/PITCH*1.)*math.sin(math.atan(PITCH)), (m-k*PITCH)*math.cos(math.atan(PITCH))   # across and along the spiral
    q = np.sqrt((a)**2+(b*along)**2+low**2); f = np.fft.rfft2(R.normal(size=(NR, NA)))*q**-slope; f[0, 0] = 0
    n = np.fft.irfft2(f, s=(NR, NA)); return (n/n.std()).astype('f4')
def step(a, b, x): t = np.clip((x-a)/(b-a), 0, 1); return t*t*(3-2*t)

warp = noise(2.2, 1.5, 3)*.16
phase = ang-.35-(lr-math.log(2.2))/PITCH+warp      # constant along an arm
def arm(shift, sharp, second=.55):             # two main arms and two weaker ones
    a = np.exp(sharp*(np.cos(2*(phase-shift))-1)); b = np.exp(sharp*1.3*(np.cos(2*(phase-shift-1.35))-1)); return a+second*b*step(3., 5.5, rad)
inner = step(1.2, 2.6, rad); edge = 1-step(9.5, 14.5, rad*(1+.06*warp/.16))
clump = np.exp(1.0*noise(1.25, 1.3, 12)-.5); fine = np.exp(1.25*noise(.95, 1, 40)-.7); thread = noise(1.5, 2.6, 9)

def place(density, n, thick, flare=.0):
    """n points with the surface density of a map; thick is the scale height."""
    w = (density*rad**2).astype('f8').ravel(); c = np.cumsum(w); n = int(n*SHARE); i = np.searchsorted(c, R.random(n)*c[-1]).clip(0, NR*NA-1)
    r = np.exp(L0+(i//NA+R.random(n))*(L1-L0)/NR); a = (i % NA+R.random(n))*2*math.pi/NA
    z = R.laplace(size=n)*thick*(1+flare*r)
    return np.stack([r*np.cos(a), r*np.sin(a), z], -1)
def sizes(n, r, spread=.35): return r*np.exp(R.normal(size=n)*spread)*SHARE**-.5
def add(name, p, r, color, power):
    global total
    a = np.concatenate([np.asarray(p)+C, np.asarray(r).reshape(-1, 1)], 1).astype('<f4'); a.tofile(HERE/f'{name}.f32'); total += len(a); print(f'{name:12} {len(a):11,}')
    objects.append(f'''  (material "{name} glow" (color {' '.join('%.3g' % c for c in color)}) (roughness 1) (metallic 0) (shader "../xmas/glow.lisp" (power {power:g})))
  (object "{name}" (material "{name} glow") (spheres (file "{name}.f32")))''')

# the bulge: old, yellow stars in a flattened ball
n = int(6e6*SHARE); u = R.random(n); r = .55*u**.75/(1.02-u)**.55; r = r[r < 4.2]; v = R.normal(size=(len(r), 3)); v /= np.linalg.norm(v, axis=1, keepdims=True)
p = v*r[:, None]*(1, 1, .62); near = r*np.exp(R.normal(size=len(r))*.45) < .55
add('core', p[near], sizes(near.sum(), .0016), (1, .70, .36), 3.4); add('bulge', p[~near], sizes((~near).sum(), .0017), (1, .58, .26), 1.3)
# the disk: old stars everywhere, a little denser in the arms
disk = np.exp(-rad/3.1)*edge*(.25+.9*arm(.10, 2.2))*(.8+.2*clump)
p = place(disk, 20e6, .055, .03); q = np.hypot(p[:, 0], p[:, 1])+R.normal(size=len(p))*.7
for name, a, b, color, power in (('disk_inner', -9, 2.9, (1, .60, .30), .50), ('disk_middle', 2.9, 5.6, (1, .74, .50), .27), ('disk_outer', 5.6, 99, (.62, .76, 1), .20)):
    k = (q >= a) & (q < b); add(name, p[k], sizes(k.sum(), .0017), color, power)
# young blue stars: thin, clumpy, in the arms
young = np.exp(-rad/5.2)*edge*inner*(arm(0, 5.5)+.03)*clump*fine
p = place(young, 11e6, .025); add('young', p, sizes(len(p), .0017), (.24, .46, 1), 1.25)
p = place(young**1.7, 5e4, .03); add('giants', p, sizes(len(p), .0046, .45), (.45, .66, 1), 12)
# star-forming clouds: pink knots on the inner side of the arms
knots = place((np.exp(-rad/5.5)*edge*inner*arm(.07, 13)*clump**1.6*fine), 420/SHARE, .012); m = 9e5*SHARE; w = R.pareto(1.5, len(knots))+.25; w = np.minimum(w, 7); num = (w/w.sum()*m).astype(int)
p = np.concatenate([k+R.normal(size=(c, 3))*(.030*s**.42)*R.uniform(.6, 1.5, 3)*(1, 1, .6)*np.abs(R.normal(size=(c, 1)))**.5 for k, c, s in zip(knots, num, w)])
add('nebulae', p, sizes(len(p), .0019), (1, .13, .20), 2.0)
# dust: lanes on the inner edge of the arms, feathers across them, and filaments towards the core
lane = arm(.26, 9, .7)*step(.7, 1.7, rad); web = np.exp(1.5*(1.1-np.abs(thread)*2.2)); feather = np.exp(-(np.abs(noise(1.35, .55, 14))/.16)**1.2)
dust = np.exp(-rad/4.6)*edge*step(.45, 1.0, rad)*(1.25*lane*(.25+web)*clump**.6+.35*feather*(.25+arm(.1, 1.5))*step(1., 2.5, rad)+.10*web*(rad < 3.5))
p = place(dust, 20e6, .020, .02)+(0, 0, .035); add('dust', p, sizes(len(p), .0024), (.016, .0085, .0058), 1)
# globular clusters around the galaxy
k = 150; v = R.normal(size=(k, 3)); v /= np.linalg.norm(v, axis=1, keepdims=True); c = v*(1.5+8*R.random((k, 1))**1.6)
p = np.concatenate([x+R.standard_t(2.6, size=(int(700*SHARE)+20, 3)).clip(-9, 9)*.010 for x in c]); add('clusters', p, sizes(len(p), .0016), (1, .82, .58), 2.2)
# far behind: stars and small galaxies on the inside of the sky, and the sky itself, one black sphere
def sky(n): v = R.normal(size=(n, 3)); return v/np.linalg.norm(v, axis=1, keepdims=True)
for name, color, n, power in (('far_white', (.9, .95, 1), 26000, 6), ('far_blue', (.55, .72, 1), 12000, 7), ('far_orange', (1, .66, .38), 14000, 5)):
    add(name, sky(n)*88, (.011*(R.pareto(2.3, n)+1)).clip(0, .085), color, power)
g = sky(1500)*86; p = []
for x in g:
    s = .10*(R.pareto(2.2)+1); s = min(s, .9); q = R.normal(size=(600, 3))*(1, 1, .12)*np.abs(R.normal(size=(600, 1))); m, _ = np.linalg.qr(R.normal(size=(3, 3))); p.append(x+q@m*s*.55)
p = np.concatenate(p); add('far_galaxies', p, sizes(len(p), .008)*SHARE**.5, (1, .70, .45), .5)
add('space', np.zeros((1, 3)), [92.], (.0011, .0013, .0022), 1)
(HERE/'Galaxy.alaya').write_text('''; Written by make.py. %s spheres and nothing else.
(scene (version 0.3)
  (camera (from -3.5 -28.5 122.5) (at .1 -.75 100) (up -.42 0 1) (fov 35))
  (render (height 2160) (spp 800) (depth 0) (aspect 1.7777778))
  (grade (exposure .9) (bloom .14) (vignette .12) (saturation 1.12))
  (light "unused" (direction 0 0 -1) (color 1 1 1) (intensity 0))
%s)
''' % (f'{total:,}', '\n'.join(objects)))
print(f'total        {total:11,}')
