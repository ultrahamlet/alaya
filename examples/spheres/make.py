"""Pictures with (spheres ...) and area lights: python3 make.py dew | splash | snow
Writes the files and Dew.alaya, Splash.alaya or Snow.alaya. snow needs ../xmas/forest.py to have run."""
import math, re, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from fur import write_hair
R = np.random.default_rng(7)

def balls(name, p, r):
    a = np.concatenate([np.asarray(p, float), np.asarray(r, float).reshape(-1, 1)], 1); a.astype('<f4').tofile(HERE/name); print(name, len(a), 'spheres')
def obj(name, v, f):
    with open(HERE/name, 'w') as o: o.write('sm\n'); np.savetxt(o, v, 'v %.5f %.5f %.5f'); np.savetxt(o, np.asarray(f)+1, 'f %d %d %d')
def grid(n, m, wrap=False):                    # triangles of an n x m sheet; wrap closes the second direction
    i = np.arange(n*m).reshape(n, m); j = np.concatenate([i, i[:, :1]], 1) if wrap else i
    a, b, c, d = j[:-1, :-1].ravel(), j[1:, :-1].ravel(), j[1:, 1:].ravel(), j[:-1, 1:].ravel()
    return np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
def dome(name, r, low=-.35):
    t, p = np.meshgrid(np.linspace(low, math.pi/2, 40), np.linspace(0, 2*math.pi, 97), indexing='ij')
    obj(name, np.stack([np.cos(t)*np.cos(p)*r, np.cos(t)*np.sin(p)*r, np.sin(t)*r], -1).reshape(-1, 3), grid(40, 97)[:, ::-1])
def head(camera, lights, render, grade): return f'; Written by make.py.\n(scene (version 0.3)\n  (camera {camera})\n  (render {render})\n  (grade {grade})\n' + ''.join(f'  (light "{n}" {l})\n' for n, l in lights)

# ---- dew on a spider web. 1 unit = 1 cm
def dew():
    C = np.array([.6, 0, 11.2]); rim = 9.5; n = 27; turns = 25
    ang = np.linspace(0, 2*math.pi, n, endpoint=False)+R.normal(size=n)*.045; out = rim*(1+.10*np.sin(ang*3+1)+.16*np.maximum(0, np.sin(ang)))
    bend = lambda a, r: np.stack([C[0]+r*np.cos(a), C[1]+.012*r*r*np.sin(a*2+.6), C[2]+r*np.sin(a)-.0035*r*r], -1)   # the web is slightly curved and sags
    lines = []                                 # (points, tension): polylines
    for a, o in zip(ang, out): lines.append((bend(np.full(40, a), np.linspace(0, o*1.42, 40)), 'radial'))
    for k in range(turns*n):
        i, t = k % n, k/n; a0, a1 = ang[i], ang[(i+1) % n]+(2*math.pi if i == n-1 else 0)
        if t < 2.2: continue
        r = lambda j, t: (t/turns)**.93*out[j % n]*(1+.012*math.sin(j*5.1+t*3))
        p, q = bend(np.array(a0), np.array(r(i, t))), bend(np.array(a1), np.array(r(i+1, t+1/n))); s = np.linspace(0, 1, 14)[:, None]; w = np.linalg.norm(q-p)
        c = p+(q-p)*s; c[:, 2] -= .10*w*w**.3*(4*s*(1-s))[:, 0]*R.uniform(.5, 1.5); c[:, 1] += .012*w*(4*s*(1-s))[:, 0]*R.normal(); lines.append((c, 'spiral'))
    strands, P, Q = [], [], []; D = np.random.default_rng(8)
    for c, kind in lines:
        strands.append([(*p, .0042 if kind == 'radial' else .0026) for p in c])
        d = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]); at = D.uniform(0, .1); last = 0
        while True:                            # drops side by side on the thread, large ones where it hangs lowest
            u = at/d[-1]; low = 4*u*(1-u) if kind == 'spiral' else .35
            r = min(.062, .021*math.exp(D.normal()*.38)+(.030*low**2*D.uniform(.3, 1) if D.random() < .5 else 0))*(1 if kind == 'spiral' else .72)
            at += r+last+(D.exponential(.03) if D.random() < .7 else D.exponential(.12)) + (D.exponential(.16) if kind == 'radial' else 0)
            if at+r > d[-1]: break
            p = np.array([np.interp(at, d, c[:, k]) for k in range(3)]); P.append(p-(0, 0, .35*r)); Q.append(r); last = r
    P, Q = np.array(P), np.array(Q)
    R.bit_generator.advance(38972)        # the grass does not depend on the drops
    # where threads cross, drops of two threads would overlap: keep the larger one
    keep = np.ones(len(P), bool); cell = {}
    for i in np.argsort(-Q):
        k = tuple((P[i]//.22).astype(int)); near = [j for a in range(-1, 2) for b in range(-1, 2) for c in range(-1, 2) for j in cell.get((k[0]+a, k[1]+b, k[2]+c), ())]
        if near and (np.linalg.norm(P[near]-P[i], axis=1) < 1.03*(Q[near]+Q[i])).any(): keep[i] = False
        else: cell.setdefault(k, []).append(i)
    # grass in front and behind, with drops along the edges
    V, F, dp, dq = [], [], [], []
    def blade(x, y, h, lean, turn, wide, wet):
        t = np.linspace(0, 1, 40)[:, None]; side = np.array([math.cos(turn), math.sin(turn), 0]); fwd = np.array([-math.sin(turn), math.cos(turn), 0])
        mid = np.array([x, y, -1.])+t*(0, 0, h)+fwd*(lean*t**2.2)-np.array([0, 0, 1])*(.30*abs(lean)*t**3); w = wide*(1-t**2.4)*(.55+.45*np.minimum(1, t*4))+.004
        up = np.gradient(mid, axis=0); up /= np.linalg.norm(up, axis=1, keepdims=True); nrm = np.cross(side, up)
        s = np.linspace(-1, 1, 7); v = (mid[:, None]+side*w[:, None]*s[None, :, None]+nrm[:, None]*(.28*w[:, None]*(s**2)[None, :, None])).reshape(-1, 3); b = sum(map(len, V)); V.append(v); F.append(grid(40, 7)+b)
        if wet:
            for e in (-1, 1):
                u = .12
                while u < .985:
                    r = min(.085, .022*math.exp(R.normal()*.55)); k = u*39; i = int(k); c = mid[i]+(mid[i+1]-mid[i])*(k-i); ww = w[i, 0]; g = nrm[i]
                    dp.append(c+side*e*ww+g*(.28*ww+.5*r)+side*e*.45*r); dq.append(r); u += (2.2*r+R.exponential(.10))/h
            for _ in range(int(70*wet)):
                i = R.integers(3, 38); s0 = R.uniform(-.8, .8); r = .014*math.exp(R.normal()*.5); dp.append(mid[i]+side*w[i]*s0+nrm[i]*(.28*w[i]*s0**2+.75*r)*1); dq.append(r)
    for x, y, h, l, t, w in ((-8.2, -1.6, 13.5, 3.6, 1.9, .30), (-9.6, -.9, 10, -2.6, .9, .27), (-6.6, -2.2, 8.2, 3.4, 2.4, .24), (9.4, -1.8, 14.5, 3.2, -1.7, .32), (7.8, -1.2, 9.4, -3.0, -2.6, .25), (10.6, -.7, 11.5, 2.5, -.6, .28), (4.6, -2.0, 6.0, 2.8, -2.1, .2), (-4.2, -1.8, 5.2, -2.4, 2.2, .19)): blade(x, y, h, l, t, w, 1)
    for _ in range(900): y = R.uniform(9, 60); blade(R.uniform(-1, 1)*(12+.55*y), y, R.uniform(6, 15)*(1+y/80), R.normal()*4, R.uniform(0, 6.3), R.uniform(.15, .4), 0)
    obj('dew_grass.obj', np.concatenate(V), np.concatenate(F)); balls('dew_grass.f32', dp, dq)
    write_hair(HERE/'web.hair', strands); balls('dew.f32', P[keep], Q[keep])
    n = 260; y = R.uniform(45, 105, n); balls('dew_glints.f32', np.stack([R.uniform(-1, 1, n)*.62*(y+20), y, 2+(y+20)*.30*R.random(n)**1.6*1.6], 1), .04+.10*R.random(n)**2)
    dome('dew_sky.obj', 130)
    lights = [('sun', '(position 58 96 42) (color 1 .74 .42) (intensity 17000) (sphere 4) (visible 0)'), ('morning', '(position -26 -18 34) (color .62 .80 1) (intensity 260) (rect 30 20) (at 0 0 10) (visible 0)'),
              ('back', '(position -46 92 40) (color .85 1 .62) (intensity 3600) (disk 20) (at 0 0 10) (visible 0)')]
    (HERE/'Dew.alaya').write_text(head('(from -1.6 -27 7.4) (at 1.5 0 9.3) (up 0 0 1) (fov 21) (aperture .42) (focus 27.2)', lights, '(height 1350) (spp 1500) (depth 6) (aspect .8) (clamp 12)', '(auto .105) (bloom .18) (vignette .22) (saturation 1.08)')+'''  (material "thread" (color .55 .55 .52) (roughness .25) (metallic 0))
  (material "water" (color .985 .995 1) (roughness .02) (metallic 0) (ior 1.333))
  (material "grass" (color .10 .24 .035) (roughness .42) (metallic 0))
  (material "ground" (color .03 .05 .015) (roughness 1) (metallic 0))
  (material "sky" (color .060 .115 .080) (roughness 1) (metallic 0) (shader "../xmas/glow.lisp" (power 1) (low .010 .026 .010) (z0 0) (z1 60)))
  (material "glint" (color 1 .86 .46) (roughness 1) (metallic 0) (shader "../xmas/glow.lisp" (power 9)))
  (object "web" (material "thread") (curves (file "web.hair") (variation .1)))
  (object "drops" (material "water") (spheres (file "dew.f32")))
  (object "blades" (material "grass") (mesh "dew_grass.obj"))
  (object "drops on the grass" (material "water") (spheres (file "dew_grass.f32")))
  (object "glints" (material "glint") (spheres (file "dew_glints.f32")))
  (object "earth" (material "ground") (offset 0 0 0) (radius 210) (sdf (box (half 140 .1 140))))
  (object "dome" (material "sky") (mesh "dew_sky.obj")))
''')

# ---- a crown splash. 1 unit = 1 cm
def splash():
    A, S = 1600, 420; th = np.linspace(0, 2*math.pi, A, endpoint=False); fingers = 19; phase = th*fingers/(2*math.pi)+.10*np.sin(th*2+1)+.07*np.sin(th*5)
    k = np.floor(phase+.5); near = phase-k; key = (k % fingers).astype(int); amp, slant = R.uniform(.45, 1.25, fingers), R.normal(size=fingers)*.12
    peak = amp[key]*np.exp(-(near/.135)**2)+.35*np.exp(-(near/.33)**2)             # height of the rim above the wall
    bump = lambda z, s: .5*np.sin(3*th+s+z*.8)+.3*np.sin(7*th-2*s+1.7*z)+.2*np.sin(13*th+s*3-2.4*z)
    rows = []
    for i in range(S):                         # one surface: still water, outside of the wall, rim, inside, crater
        s = i/(S-1)
        if s < .30:
            r = 62-(62-5.35)*(s/.30)**.40; f = math.exp(-(r-5.35)/2.4); z = .16*math.cos((r-5.35)*2.1)*f*(1-math.exp(-(r-5.35)*1.5))+.09*np.sin(r*3.1+.5*np.sin(5*th))*math.exp(-(r-5.35)/6); rad = np.full(A, r); z = z+.03*bump(r, .4)*math.exp(-(r-5)/5)
        elif s < .72:
            up = s < .51; t = (s-.30)/.21 if up else (.72-s)/.21; t = min(1, max(0, t)); e = 1-(1-t)**1.6
            top = 4.1+.22*bump(0, 2)+1.9*peak; z = e*top; wall = .075+.42*(1-e)**3+.05*bump(3*e, 1)*(1-e)+.05*e; bead = .13*np.exp(-((1-t)/.10)**2)*(.55+.75*np.minimum(1, peak))
            thick = np.maximum(.035, wall+bead)*math.sqrt(max(0, 1-t**14)); flare = 4.6+1.75*(e*top/4.1)**1.7*.62+.10*bump(2.2*e, 0)*e; rad = flare+(thick if up else -thick)
        else:
            r = 4.05*(1-(s-.72)/.28)**.8+.002; z = np.full(A, -1.5*(1-(r/4.05)**2.2)+0.)+.05*bump(r, 2)*(r/4.05); rad = np.full(A, r)
        rows.append(np.stack([rad*np.cos(th+slant[key]*np.exp(-(near/.2)**2)*np.clip((z-3.5)/3, 0, 1)*.3), rad*np.sin(th+slant[key]*np.exp(-(near/.2)**2)*np.clip((z-3.5)/3, 0, 1)*.3), z+0*th], -1))
    v = np.array(rows)
    for _ in range(3):                         # rounds the joints of the profile
        m = v.copy(); m[1:-1] = .25*v[:-2]+.5*v[1:-1]+.25*v[2:]; v = m
    f = grid(S, A, True); obj('splash.obj', v.reshape(-1, 3), f[:, ::-1])
    P, Q = [], []
    for i in range(fingers):                   # drops leaving the fingers: fewer, larger near the tip
        c = np.argmin(np.where(key == i, abs(near), 9)); tip = v[int(S*.51), c]; out = np.array([math.cos(th[c]), math.sin(th[c]), 0]); vel = out*R.uniform(.55, .85)+(0, 0, R.uniform(.9, 1.3)); vel /= np.linalg.norm(vel); d = .16; r = .15*amp[i]+.05
        for _ in range(R.integers(2, 7)):
            d += r*1.25+R.exponential(.32); P.append(tip+vel*d+(0, 0, -.035*d*d)+R.normal(size=3)*.03*d); Q.append(r*R.uniform(.75, 1.1)); r *= R.uniform(.62, .95); d += r
    n = 60000; a = R.uniform(0, 2*math.pi, n); c = (a/(2*math.pi)*A).astype(int) % A; a = a+R.normal(size=n)*.07; burst = np.minimum(1.4, peak[c]); sp = R.gamma(2.2, .85, n)*(.35+burst); an = R.normal(.95, .25, n)
    base = v[int(S*.51), c]; o = np.stack([np.cos(a), np.sin(a), 0*a], 1); m = base+o*(sp*np.cos(an))[:, None]+np.array([0, 0, 1])*(sp*np.sin(an)-.05*sp**2)[:, None]+R.normal(size=(n, 3))*(.05+.13*sp)[:, None]
    q = np.minimum(.075, .0075*np.exp(R.normal(size=n)*.75)); ok = (m[:, 2] > .35) & (sp > .18) & (R.random(n) < .35+.5*burst); P += list(m[ok]); Q += list(q[ok])
    P, Q = np.array(P), np.array(Q); keep = np.ones(len(P), bool); cell = {}
    for i in np.argsort(-Q):
        g = tuple((P[i]//.5).astype(int)); near_ = [j for x in range(-1, 2) for y in range(-1, 2) for z in range(-1, 2) for j in cell.get((g[0]+x, g[1]+y, g[2]+z), ())]
        if near_ and (np.linalg.norm(P[near_]-P[i], axis=1) < 1.05*(Q[near_]+Q[i])).any(): keep[i] = False
        else: cell.setdefault(g, []).append(i)
    balls('splash.f32', P[keep], Q[keep])
    lights = [('left panel', '(position -17 -5 13) (color .78 .90 1) (intensity 1500) (rect 9 15) (at 0 0 3)'), ('right panel', '(position 17 4 11) (color 1 .80 .58) (intensity 1000) (rect 7 14) (at 0 0 3)'),
              ('back panel', '(position 0 23 9) (color .70 .86 1) (intensity 1900) (rect 24 9) (at 0 0 3) (visible 0)'), ('top', '(position 0 0 22) (color 1 1 1) (intensity 420) (disk 5) (at 0 0 0)')]
    (HERE/'Splash.alaya').write_text(head('(from 0 -25 8.6) (at 0 0 3.15) (up 0 0 1) (fov 32) (aperture .09) (focus 20.4)', lights, '(height 1080) (spp 1400) (depth 5) (aspect 1.7777778) (clamp 14)', '(auto .13) (bloom .08) (vignette .25) (saturation 1.05)')+'''  (material "water" (color .90 .97 1) (roughness .02) (metallic 0) (ior 1.333))
  (material "floor" (color .010 .085 .15) (roughness .6) (metallic 0))
  (material "room" (color .012 .014 .018) (roughness 1) (metallic 0))
  (group "basin" (offset 0 0 4.5) (children "surface" "drops" "bottom"))
  (object "surface" (material "water") (mesh "splash.obj"))
  (object "drops" (material "water") (spheres (file "splash.f32")))
  (object "bottom" (material "floor") (offset 0 0 -4.2) (radius 140) (sdf (box (half 88 .1 88))))
  (object "studio" (material "room") (mesh "studio.obj")))
'''.replace('(position', '(position'))
    t = (HERE/'Splash.alaya').read_text()      # the water lies 4.5 above the ground plane of the renderer
    t = re.sub(r'\((position|at|from) (\S+) (\S+) ([-\d.]+)\)', lambda m: f'({m[1]} {m[2]} {m[3]} {float(m[4])+4.5:g})', t); (HERE/'Splash.alaya').write_text(t)
    dome('studio.obj', 90, -.1)

# ---- snow falling on the forest of ../xmas/forest.py
def snow():
    t = (HERE.parent/'xmas'/'Forest.alaya').read_text(); t = re.sub(r'\((mesh|file) "(\.\./)?', lambda m: f'({m[1]} "../'+('' if m[2] else 'xmas/'), t); t = re.sub(r'\(shader "(\w+\.lisp)"', r'(shader "../xmas/\1"', t)
    eye, at = np.array([2., -21.5, 3.5]), np.array([0, 0, 3.75]); f = at-eye; f /= np.linalg.norm(f); s = np.cross(f, (0, 0, 1)); s /= np.linalg.norm(s); u = np.cross(s, f)
    n = 260000; d = (2.2**3+(75**3-2.2**3)*R.random(n))**(1/3); d[:9000] = R.uniform(2.2, 24, 9000); w = .33*d+.5   # flakes in the field of view only
    p = eye+f*d[:, None]+s*(R.uniform(-1, 1, n)*w*1.78)[:, None]+u*(R.uniform(-1, 1, n)*w)[:, None]; ok = p[:, 2] > .3
    balls('snowfall.f32', p[ok], (.009*np.exp(R.normal(size=n)*.35))[ok])
    t = t.replace('(position -62 -38 84) (color .50 .68 1) (intensity 5200)', '(position -62 -38 84) (color .50 .68 1) (intensity 5200) (sphere 7) (visible 0)')
    t = t.replace('(position 5 -15 4.5) (color 1 .66 .36) (intensity 34)', '(position 7 -13 6) (color 1 .62 .32) (intensity 60) (disk 1.6) (at 0 -5 0) (visible 0)').replace('Written by forest.py', 'Written by make.py from ../xmas/Forest.alaya')
    t = t.replace('(spp 200)', '(spp 500)').rstrip(); assert t[-1] == ')'
    (HERE/'Snow.alaya').write_text(t[:-1]+'\n  (material "flake" (color .93 .95 1) (roughness .8) (metallic 0))\n  (object "snowfall" (material "flake") (spheres (file "snowfall.f32"))))\n')

for name in sys.argv[1:] or ['dew', 'splash', 'snow']: dict(dew=dew, splash=splash, snow=snow)[name]()
