"""Christmas tree: needles, fur and thread are curves, ornaments are meshes. 1 unit = 10 cm, Z up.
Run: python3 examples/teddy/make.py && python3 examples/xmas/make.py   (the tree reuses the teddy bear;
needs numpy; writes .obj, .hair and Xmas.alaya beside this file)"""
import math, struct, sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from fur import grow
R = np.random.default_rng(24)
A = lambda *v: np.array(v, float)
def unit(v): v = np.asarray(v, float); return v/np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)

# ---------------------------------------------------------------- output, one file per material
meshes, hairs = {}, {}
def put(mat, mesh, M=None, o=(0, 0, 0), smooth=True):
    v, f = mesh
    v = np.asarray(v, float)
    if M is not None: v = v@np.asarray(M).T
    meshes.setdefault((mat, smooth), []).append((v+np.asarray(o, float), np.asarray(f, int)))
def strands(mat, P, r):                       # P (n, k, 3), r (n, k) or (k,)
    P = np.asarray(P, float); hairs.setdefault(mat, []).append((P, np.broadcast_to(r, P.shape[:2])))
def save():
    names = []
    for (mat, smooth), parts in meshes.items():
        name = mat.replace(' ', '_')+('' if smooth else '_flat')
        n = 0
        with (HERE/(name+'.obj')).open('w') as fo:
            fo.write('o '+'x\n'+('sm 1\n' if smooth else ''))
            for v, f in parts:
                fo.write(''.join('v %.5f %.5f %.5f\n' % tuple(p) for p in v))
                fo.write(''.join('f %d %d %d\n' % tuple(t) for t in f+1+n)); n += len(v)
        names.append((name, mat, 'mesh'))
    for mat, parts in hairs.items():
        name = mat.replace(' ', '_')
        c = np.concatenate([np.full(len(P), P.shape[1]-1, '<u2') for P, _ in parts])
        p = np.concatenate([P.reshape(-1, 3) for P, _ in parts]).astype('<f4')
        w = np.concatenate([2*r.reshape(-1) for _, r in parts]).astype('<f4')
        head = struct.pack('<4s4I5f88s', b'HAIR', len(c), len(p), 7, 0, 0, 0, 1, 1, 1, b'xmas')
        (HERE/(name+'.hair')).write_bytes(head+c.tobytes()+p.tobytes()+w.tobytes())
        names.append((name, mat, 'curves')); print(mat, len(c), 'strands')
    return names

# ---------------------------------------------------------------- shapes
def grid(P, wrap_u=False, wrap_v=False):      # P (nu, nv, 3)
    nu, nv = P.shape[:2]; i = np.arange(nu if wrap_u else nu-1); j = np.arange(nv if wrap_v else nv-1)
    i, j = [q.ravel() for q in np.meshgrid(i, j, indexing='ij')]
    k = lambda a, b: (a % nu)*nv+b % nv
    a, b, c, d = k(i, j), k(i+1, j), k(i+1, j+1), k(i, j+1)
    return P.reshape(-1, 3), np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
def revolve(prof, n=64, rib=None):            # prof [(radius, z)] from top to bottom, outward winding
    prof = np.asarray(prof, float); t = np.arange(n)*2*np.pi/n
    k = np.ones((len(prof), n)) if rib is None else rib(np.linspace(0, 1, len(prof))[:, None], t[None])
    P = np.stack([prof[:, :1]*k*np.cos(t), prof[:, :1]*k*np.sin(t), np.repeat(prof[:, 1:], n, 1)], -1)
    return grid(P, wrap_v=True)
def ball(r, n=48, c=(0, 0, 0), s=(1, 1, 1)):
    a = np.linspace(.004, np.pi-.004, n//2+1); v, f = revolve(np.stack([r*np.sin(a), r*np.cos(a)], 1), n)
    return v*np.asarray(s)+np.asarray(c), f
def frames(p):
    t = unit(np.gradient(p, axis=0)); u = np.empty_like(p); a = A(0, 0, 1) if abs(t[0, 2]) < .9 else A(1, 0, 0)
    for i in range(len(p)):
        a = unit(a-t[i]*(a@t[i])); u[i] = a
    return t, u, np.cross(t, u)
def tube(p, r, n=10, caps=True):
    p = np.asarray(p, float); r = np.broadcast_to(r, len(p)).astype(float)
    if caps:
        t = unit(np.gradient(p, axis=0)); e = r[0]; g = r[-1]
        p = np.vstack([p[0]-t[0]*e*.95, p[0]-t[0]*e*.6, p, p[-1]+t[-1]*g*.6, p[-1]+t[-1]*g*.95]); r = np.concatenate([[e*.1, e*.75], r, [g*.75, g*.1]])
    t, u, w = frames(p); a = np.arange(n)*2*np.pi/n
    return grid(p[:, None]+r[:, None, None]*(u[:, None]*np.cos(a)[None, :, None]+w[:, None]*np.sin(a)[None, :, None]), wrap_v=True)
def strip(p, side, w): p = np.asarray(p, float); s = np.asarray(side, float)*np.reshape(w, (-1, 1))/2; return grid(np.stack([p-s, p, p+s], 1))
def rbox(h, r, m=5):
    h = np.asarray(h, float); out, fs, n = [], [], 0
    for ax in range(3):
        for sg in (-1, 1):
            q = []
            for b in (1, 2):
                H = h[(ax+b) % 3]; e = r*(1-np.cos(np.linspace(0, np.pi/2, m))); q.append(np.concatenate([-H+e, (H-e)[::-1]]))
            a, b = np.meshgrid(*q, indexing='ij'); P = np.empty(a.shape+(3,)); P[..., ax] = sg*h[ax]; P[..., (ax+1) % 3] = a; P[..., (ax+2) % 3] = b
            c = np.clip(P, -(h-r), h-r); v, f = grid(c+r*unit(P-c)); out.append(v); fs.append((f if sg > 0 else f[:, ::-1])+n); n += len(v)
    return np.vstack(out), np.vstack(fs)
def slab(sdf, ext, n, thick, edge):           # flat cookie-like shape from a 2D distance, standing in xz, front -y
    x = np.linspace(-ext, ext, n); X, Z = np.meshgrid(x, x, indexing='ij'); d = sdf(X, Z); h = x[1]-x[0]
    gx, gz = np.gradient(d, h); g = np.maximum(np.hypot(gx, gz), .3); o = d > 0
    k = np.where(o, d/g**2, 0); k = np.clip(k, 0, 2*h)
    X2, Z2 = X-k*gx, Z-k*gz; e = np.clip(-d/edge, 0, 1); y = np.where(o, 0, thick*np.sqrt(1-(1-e)**2))
    c = ~(o[:-1, :-1]&o[1:, :-1]&o[1:, 1:]&o[:-1, 1:]); i, j = np.nonzero(c); a = i*n+j; q = [a, a+n, a+n+1, a+1]
    f = np.concatenate([np.stack([q[0], q[1], q[2]], 1), np.stack([q[0], q[2], q[3]], 1)])
    front = np.stack([X2, -y, Z2], -1).reshape(-1, 3); back = np.stack([X2, y, Z2], -1).reshape(-1, 3); f2 = f[:, ::-1]+n*n
    v = np.vstack([front, back]); f = np.vstack([f, f2]); used, inv = np.unique(f, return_inverse=True)
    return v[used], inv.reshape(-1, 3)
def seg(X, Z, a, b):
    a, b = np.asarray(a, float), np.asarray(b, float); e = b-a; t = np.clip(((X-a[0])*e[0]+(Z-a[1])*e[1])/(e@e), 0, 1)
    return np.hypot(X-a[0]-t*e[0], Z-a[1]-t*e[1])
def smin(a, b, k): h = np.clip(.5+.5*(b-a)/k, 0, 1); return b+(a-b)*h-k*h*(1-h)
def rot(yaw=0, tilt=0, roll=0):
    c, s = math.cos, math.sin
    return np.array([[c(yaw), -s(yaw), 0], [s(yaw), c(yaw), 0], [0, 0, 1]])@np.array([[1, 0, 0], [0, c(tilt), -s(tilt)], [0, s(tilt), c(tilt)]])@np.array([[c(roll), 0, s(roll)], [0, 1, 0], [-s(roll), 0, c(roll)]])

# ---------------------------------------------------------------- tree skeleton
TOP, LOW = 20.6, 3.3
def env(z): return 6.9*np.clip((TOP-z)/(TOP-LOW), 0, 1)**.86+.28
zt = np.linspace(.2, TOP-.1, 60)
trunk = np.stack([.10*np.sin(zt*.5), .08*np.cos(zt*.7), zt], 1)
put('bark', tube(trunk, .40*(1-zt/TOP)**.8+.045, 18))
twigs, branchpts, cand = [], [], []           # twigs: (points, needle start 0..1, new growth?)
def path(p, d, l, up, k, wob=.06):
    s = np.linspace(0, 1, k)[:, None]; side = unit(np.cross(d, A(0, 0, 1)))
    return p+d*l*s+A(0, 0, 1)*up*l*s*s+side*wob*l*R.normal()*s*s
z0, az = LOW-.2, 0.
while z0 < TOP-.25:
    h = (z0-LOW)/(TOP-LOW); L = float(env(z0))*R.uniform(.88, 1.08); az += 2.39996+R.normal()*.12
    el = -.08+.95*max(h, 0)**1.5+R.normal()*.05
    d = A(math.cos(az)*math.cos(el), math.sin(az)*math.cos(el), math.sin(el)); L /= max(math.cos(el), .55)
    b = path(A(0, 0, z0), d, L, .02-.10*(1-h)*R.uniform(.5, 1.2), 14); s = np.linspace(0, 1, 14); b[:, 2] += .10*L*s**4
    put('bark', tube(b, .012+.017*L*(1-s)**.8, 8)); twigs.append((b[4:], 0, 0)); branchpts.append(b)
    for t in np.linspace(.62, .97, 7): cand.append(b[int(t*13)])
    at = .16*L+.15
    while at < L*.985:
        u = at/L; p = np.array([np.interp(u, s, b[:, c]) for c in range(3)]); f = unit(b[min(int(u*13)+1, 13)]-b[int(u*13)])
        w = unit(np.cross(f, A(0, 0, 1)))
        for sg in (-1, 1):
            l = min(2.5, .46*(L-at)+.38)*R.uniform(.75, 1.15); a = R.uniform(.75, 1.0)
            e = unit(f*math.cos(a)+w*sg*math.sin(a)+A(0, 0, R.normal()*.13+.05)); q = path(p, e, l, .07, 8); twigs.append((q, 0, 1))
            if l > .8: cand.append(q[-2])
            v = .22
            while v < l-.12:
                k = v/l; pp = np.array([np.interp(k, np.linspace(0, 1, 8), q[:, c]) for c in range(3)])
                for s2 in (-1, 1):
                    m = min(.95, .42*(l-v)+.18)*R.uniform(.7, 1.15); g = unit(np.cross(e, A(0, 0, 1)))
                    twigs.append((path(pp, unit(e*.72+g*s2*.68+A(0, 0, R.normal()*.16+.05)), m, .08, 5), 0, 1))
                v += .27*R.uniform(.8, 1.2)
        at += .30*R.uniform(.8, 1.2)
    z0 += .135+.05*(1-h) if h < .9 else .10
print(len(branchpts), 'branches', len(twigs), 'twigs')
branchall = np.vstack(branchpts)

# ---------------------------------------------------------------- ornaments. Origin = the hook, hanging down.
cull = []                                      # spheres without needles
def cap(top, r=.10):
    put_ = [('gold', revolve([(.002, .0), (r*.8, .0), (r, -.02), (r, -.10), (r*1.12, -.115), (r*1.05, -.13)], 28))]
    a = np.linspace(0, 2*np.pi, 25); put_.append(('gold', tube(np.stack([.05*np.cos(a), 0*a, .045+.05*np.sin(a)], 1), .009, 6, False)))
    return [(m, (v+A(0, 0, top), f)) for m, (v, f) in put_]
HOOK = .30
def hook(): t = np.linspace(0, 1, 6)[:, None]; return ('thread', np.array([[[0, 0, .02], [0, 0, -HOOK*.5], [0, 0, -HOOK]]]))
def bauble(mat, r):
    return cap(-HOOK-.06)+[(mat, ball(r, 72, (0, 0, -HOOK-.15-r)))], [(-HOOK-.15-r, r)]
def glitter(mat, r):
    v, f = ball(r, 150); v = v+unit(v)*R.uniform(-.0062, .0062, (len(v), 1)); return cap(-HOOK-.06)+[(mat+'|', (v+A(0, 0, -HOOK-.15-r), f))], [(-HOOK-.15-r, r)]
def drop(mat, s):                              # ribbed teardrop with a long finial
    t = np.linspace(0, 1, 90); r = s*(.52*np.sin(np.pi*np.minimum(t/.62, 1))**.8*(t < .62)+np.where(t >= .0, .0, 0))
    r = s*(.50*np.exp(-((t-.30)/.17)**2)+.13*np.exp(-((t-.66)/.045)**2)+.035*(1-t)+.006); z = -HOOK-.12-t*s*2.0
    return cap(-HOOK-.06, .07)+[(mat, revolve(np.stack([r, z], 1), 120, lambda u, a: 1+.045*np.cos(12*a+u*5)*np.exp(-((u-.30)/.2)**2)))], [(-HOOK-.12-.6*s, .52*s), (-HOOK-.12-1.4*s, .2*s)]
def globe(r):                                  # clear glass with a snowy scene inside
    c = -HOOK-.15-r; v, f = ball(r*.965, 72, (0, 0, c)); k = [('glass', ball(r, 72, (0, 0, c))), ('glass', (v, f[:, ::-1]))]
    a = np.linspace(.03, 1, 26); rr = r*.945*np.sin(a*1.12); zz = c-r*.945*np.cos(a*1.12)
    top = np.stack([rr[::-1]*np.linspace(1, 1, 26), np.full(26, zz[-1])+.10*r*(1-(rr[::-1]/rr[-1])**2)], 1)[::-1]
    k.append(('snow', revolve(np.vstack([top, np.stack([rr[::-1], zz[::-1]], 1)]), 48, lambda u, t: 1+0*t+0*u)))
    for x, y, h in ((-.28, .05, .85), (.22, .18, 1.05), (.12, -.25, .62)):
        for j in range(4):
            zb = zz[-1]+.05*r+h*r*(.10+.20*j); w = h*r*.30*(1-.21*j)
            v, f = revolve([(.004, zb+h*r*.32), (w*.5, zb+h*r*.14), (w, zb), (w*.9, zb-.01), (.004, zb+.02)], 24, lambda u, t: 1+.10*np.cos(9*t)); k.append(('minitree', (v+A(x*r, y*r, 0), f)))
            v, f = revolve([(.004, zb+h*r*.335), (w*.42, zb+h*r*.18), (w*.5, zb+h*r*.14)], 24, lambda u, t: 1+.16*np.cos(7*t+j)); k.append(('snow', (v+A(x*r, y*r, 0), f)))
    q = unit(R.normal(size=(70, 3)))*r*.86*R.random((70, 1))**.4; q = q[q[:, 2] > -.25*r]
    for p in q: k.append(('snow', ball(.011*R.uniform(.7, 1.4), 8, p+A(0, 0, c))))
    return cap(-HOOK-.06)+k, [(c, r)]
def icicle(l):
    t = np.linspace(0, 1, 120); r = .085*(1-t)**.7+.008
    return [('glass', revolve(np.stack([r, -HOOK-l*t], 1), 40, lambda u, a: 1+.28*np.cos(4*a+u*26)))], [(-HOOK-l*k, .12) for k in (.1, .3, .5, .7, .9)]
def cane(s):
    a = np.linspace(np.pi*.98, 0, 30); p = np.vstack([np.stack([.22*np.cos(a)-.22, 0*a, .22*np.sin(a)-.20], 1), np.stack([0*a, 0*a, -.20-np.linspace(.03, 1.15, 30)], 1)])*s
    ln = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]); q = np.linspace(0, ln[-1], 150); p = np.stack([np.interp(q, ln, p[:, c]) for c in range(3)], 1)
    n = 36; v, f = tube(p, .062*s, n, True); ring = f[:, 0]//n; col = f.min(1) % n; ph = (ring*q[1]/(.30*s)+col/n) % 1
    red = (ph < .42)|((ph > .60)&(ph < .66)); return [('candy red', (v, f[red])), ('candy white', (v, f[~red]))], [(-.20*s-k*s, .11*s) for k in (.2, .45, .7, .95, 1.15)]
def cone(s):                                   # pine cone, phyllotaxis scales, frosted tips
    k = []; n = 96
    for i in range(n):
        t = i/n; a = i*2.39996; z = -HOOK-.05-s*1.15*(1-t)*.98; w = s*.40*math.sin(math.pi*(.10+.82*(1-t)**.8))**.8
        size = s*(.10+.13*math.sin(math.pi*(.15+.75*(1-t))))
        x = np.linspace(0, 1, 9); y = np.linspace(-1, 1, 9); X, Y = np.meshgrid(x, y, indexing='ij')
        W = size*.62*(.35+.9*X-.45*X**4)*np.sqrt(np.clip(1-.75*Y**2*X**6, 0, 1)); out = w*.35+X*(w*.65+size*.45)
        up = -size*(.55*X-.75*X**3)-.10*size*(1-Y*Y)*X; P = np.stack([out, W*Y, up*-1*-1+z], -1); th = .045*size*(1+2.4*X**4)
        T = P.copy(); T[..., 2] += th*np.sqrt(np.clip(1-Y**2, 0, 1))+.003; B = P.copy(); B[..., 2] -= th*np.sqrt(np.clip(1-Y**2, 0, 1))+.003
        c_, s_ = math.cos(a), math.sin(a); M = np.array([[c_, -s_, 0], [s_, c_, 0], [0, 0, 1]])
        v1, f1 = grid(T); v2, f2 = grid(B); g = (f1.max(1)//9) >= 8; k += [('frost' if R.random() < .85 else 'pine cone', (v1@M.T, f1[g])), ('pine cone', (v1@M.T, f1[~g])), ('pine cone', (v2@M.T, f2[:, ::-1]))]
        E = np.stack([T[-1], B[-1]], 0); v3, f3 = grid(E); k.append(('pine cone', (v3@M.T, f3)))
    k.append(('pine cone', ball(s*.2, 16, (0, 0, -HOOK-.62*s), (1, 1, 2.7)))); return k, [(-HOOK-.3*s, .36*s), (-HOOK-.62*s, .46*s), (-HOOK-.95*s, .40*s)]
def gingerbread(s):
    def d(X, Z):
        q = np.hypot(X, Z-.40)-.235
        q = smin(q, seg(X, Z, (0, .08), (0, -.16))-.185, .10); X = np.abs(X)
        q = smin(q, seg(X, Z, (.10, .10), (.42, .16))-.095, .07); return smin(q, seg(X, Z, (.09, -.25), (.21, -.62))-.115, .06)
    v, f = slab(d, .85, 210, .062, .055); v[:, 1] += .004*np.sin(v[:, 0]*37+v[:, 2]*23)*np.sin(v[:, 2]*41); k = [('ginger', (v, f))]
    y = -.066
    def line(p, r=.0135): p = np.array(p, float); k.append(('icing', tube(np.stack([p[:, 0], np.full(len(p), y), p[:, 1]], 1), r, 8)))
    t = np.linspace(0, 1, 40)
    for sx in (-1, 1):
        line(np.stack([sx*(.40+.018*np.sin(t*25)), .09+.15*t], 1)); line(np.stack([sx*(.19-.02)+(t-.5)*.19, -.585+.016*np.sin(t*25)+sx*(t-.5)*.06], 1)); k.append(('icing', ball(.026, 14, (sx*.085, y+.004, .455), (1, .6, 1))))
    a = np.linspace(-2.6, -.54, 24); line(np.stack([.115*np.cos(a), .395+.105*np.sin(a)], 1), .012)
    for z, m in ((.13, 'candy red'), (-.02, 'candy green'), (-.17, 'candy red')): k.append((m, ball(.034, 18, (0, y, z), (1, .6, 1))))
    return [(m, (v*s-A(0, 0, HOOK+.635*s), f)) for m, (v, f) in k]+[('gold', tube(np.array([[0, 0, -HOOK-.03*s+.05], [.02, 0, -HOOK-.02*s], [0, 0, -HOOK-.08*s]]), .008, 6))], [(-HOOK-.25*s, .24*s), (-HOOK-.75*s, .34*s), (-HOOK-1.15*s, .30*s)]
def flake(s):
    def d(X, Z):
        a = np.arctan2(Z, X); r = np.hypot(X, Z); a = np.abs((a+np.pi/6) % (np.pi/3)-np.pi/6); x, y = r*np.cos(a), r*np.sin(a)
        q = seg(x, y, (0, 0), (.62, 0))-.032
        for p, l in ((.24, .13), (.40, .17), (.53, .09)): q = np.minimum(q, seg(x, y, (p, 0), (p+l*.6, l*.8))-.025)
        return np.minimum(q, np.abs(r-.15)-.022)
    v, f = slab(lambda X, Z: d(Z, X), .72, 300, .028, .008); return [('birch', (v*s-A(0, 0, HOOK+.66*s), f))], [(-HOOK-.66*s, .62*s)]
def bell(s):
    k = []
    for sx in (-1, 1):
        a = np.linspace(.03, np.pi-.03, 60); r = .24*np.sin(a); z = .24*np.cos(a); r = r+.016*np.exp(-(z/.018)**2)
        v, f = revolve(np.stack([r, z], 1), 96); c = v[f].mean(1); slot = (c[:, 2] < -.05)&((np.abs(c[:, 0]) < .018)|(np.abs(c[:, 1]) < .018))
        hole = (c[:, 2] < .0)&(np.hypot(np.abs(c[:, 0])-.17, c[:, 1])**2+(c[:, 2]+.12)**2 < 0)
        M = rot(0, 0, sx*.35)*s; o = A(sx*.21*s, sx*.03, -HOOK-.32*s); k += [('brass', (v@M.T+o, f[~(slot|hole)])), ('dark', (ball(.222, 32)[0]@M.T+o, ball(.222, 32)[1]))]
    return k+bow('red velvet', .52*s, (0, -.10*s, -HOOK-.03*s)), [(-HOOK-.32*s, .42*s)]
def bow(mat, s, o=(0, 0, 0), loops=1, tails=True):   # facing -y
    k = []; t = np.linspace(0, 1, 40)
    for sx in (-1, 1):
        for j in range(loops):
            a = 2*np.pi*t; x = s*.62*np.sin(a/2)**1.0*(1-.12*j); tilt = .30+.45*j
            p = np.stack([sx*x*math.cos(tilt), -.16*s*np.sin(a)-.02, x*math.sin(tilt)*.55+.10*s*np.sin(a)], 1); wd = s*(.12+.30*np.sin(a/2)**1.2)
            sd = np.repeat(unit(A(-sx*math.sin(tilt)*.5, .0, 1.0))[None], 40, 0); k.append((mat, strip(p, sd, wd)))
        if tails:
            p = np.stack([sx*s*(.05+.38*t+.05*np.sin(t*5)), -.03-.07*s*np.sin(t*6), -s*(.9*t)], 1); k.append((mat, strip(p, np.repeat(unit(A(1, 0, .42*sx))[None], 40, 0), s*(.13+.15*t))))
    k.append((mat, ball(.10*s, 20, (0, -.05*s, 0), (.9, .8, 1.15)))); return [(m, (v+np.asarray(o), f)) for m, (v, f) in k]
def furball(mat, r, n, length=.16, c=(0, 0, 0), s=(1, 1, 1), thin=.0042):
    v, f = ball(r, 28, c, s); g = grow([tuple(p) for p in v], [tuple(int(i) for i in q) for q in f], count=n, length=length, radius=thin, tip=.35, segments=4, spread=.32, curl=.012, gravity=.12, clump=.25, seed=int(R.integers(1e6)))
    return (mat, np.array(g))
def pom(r): return cap(-HOOK-.02, .06)+[furball('white fur', r*.62, 5200, r*.52, (0, 0, -HOOK-.12-r))], [(-HOOK-.12-r, r)]
def santa(s):                                  # felt hat, fur trim and pompom
    t = np.linspace(0, 1, 40); P = []
    cx = .34*t**2.2*1.5; cz = np.where(t < .7, t*.95, .665+.10*np.sin((t-.7)/.3*np.pi*.9)-(t-.7)*.55); r = .34*(1-t)**.8+.035
    a = np.linspace(0, 2*np.pi, 48, endpoint=False); fold = 1+.05*np.sin(3*a[None]+t[:, None]*7)*np.sin(np.pi*t)[:, None]
    P = np.stack([cx[:, None]+r[:, None]*fold*np.cos(a), r[:, None]*fold*np.sin(a), cz[:, None]+0*a+.10*r[:, None]*np.cos(a)*-t[:, None]], -1); v, f = grid(P, wrap_v=True)
    k = [('felt', (v, f))]; g = grow([tuple(p) for p in v], [tuple(int(i) for i in q) for q in f], count=9000, length=.030, radius=.0022, segments=2, spread=.7, gravity=0, seed=3); k.append(('red fuzz', np.array(g)))
    b = np.linspace(0, 2*np.pi, 40); tv, tf = tube(np.stack([.345*np.cos(b), .345*np.sin(b), 0*b+.02], 1), .065, 10, False)
    k.append(('white fur', np.array(grow([tuple(p) for p in tv], [tuple(int(i) for i in q) for q in tf], count=9000, length=.075, radius=.0032, segments=4, spread=.4, curl=.010, gravity=.1, seed=5))))
    k.append(furball('white fur', .075, 3000, .07, (cx[-1]+.03, 0, cz[-1]-.05)))
    return [(m, (q[0]*s-A(0, 0, HOOK+.80*s), q[1]) if isinstance(q, tuple) else q*np.r_[s, s, s, s]-np.r_[0, 0, HOOK+.80*s, 0]) for m, q in k], [(-HOOK-.75*s, .42*s), (-HOOK-.35*s, .30*s)]
def place(parts, o, M):
    for m, g in parts:
        if isinstance(g, tuple): put(m.rstrip('|'), g, M, o, not m.endswith('|'))
        elif g.shape[-1] == 4: strands(m, g[..., :3]@M.T+o, g[..., 3])
        else: strands(m, g@M.T+o, .010)

plan = [lambda: santa(1.15)]*3+[lambda: globe(.56)]*5+[lambda: gingerbread(1.0)]*8+[lambda: cone(.85)]*8+[lambda: bell(1.05)]*6+[lambda: drop('ruby glass', .85)]*4+[lambda: drop('champagne', .85)]*4+[lambda: flake(.95)]*7
plan += [lambda: bauble('red gloss', R.uniform(.40, .50))]*18+[lambda: bauble('gold gloss', R.uniform(.34, .46))]*9+[lambda: bauble('red satin', R.uniform(.34, .44))]*7+[lambda: bauble('champagne satin', R.uniform(.32, .44))]*11+[lambda: bauble('silver', R.uniform(.28, .40))]*7
plan += [lambda: glitter('gold glitter', .38)]*6+[lambda: glitter('red glitter', .38)]*5+[lambda: pom(.30)]*6+[lambda: cane(.95)]*9+[lambda: icicle(R.uniform(1.1, 1.5))]*12
cand = np.array(cand); rho = np.hypot(cand[:, 0], cand[:, 1]); cand = cand[(rho > .80*env(cand[:, 2]))&(cand[:, 2] > 4.2)&(cand[:, 2] < 19.3)]
used = np.zeros((0, 4)); done = 0; seen = {}
for make in plan:
    kind = str(make.__code__.co_consts)+str(make.__code__.co_names)
    parts, sph = make(); big = max(r for _, r in sph)
    for attempt in range(600):
        p = cand[R.integers(len(cand))]; rr = math.hypot(p[0], p[1]); out = A(p[0]/rr, p[1]/rr, 0); face = -out[1]
        if R.random() > (.02+.98*max(0, min(1, face+.15))): continue            # mostly on the side of the camera
        if big > .37 and p[2] > 17.2: continue
        q = p+out*.14; S = np.array([[q[0], q[1], q[2]+z, r] for z, r in sph])
        gap = .10+.0009*attempt*0
        if len(used) and (np.linalg.norm(used[None, :, :3]-S[:, None, :3], axis=2) < used[None, :, 3]+S[:, None, 3]+gap).any(): continue
        if (np.linalg.norm(branchall[None]-S[:, None, :3], axis=2) < S[:, 3:]*.95).any(): continue
        if any(np.linalg.norm(q-o) < 3.0*(1-attempt/600) for o in seen.get(kind, [])): continue      # not two alike side by side
        seen.setdefault(kind, []).append(q)
        yaw = math.atan2(out[1], out[0])+math.pi/2+R.normal()*.35; place(parts+[hook()], q, rot(yaw, R.normal()*.04, R.normal()*.06))
        used = np.vstack([used, S]); done += 1; break
print(done, 'of', len(plan), 'ornaments'); cull += [tuple(u) for u in used]

# ---------------------------------------------------------------- garlands
def spiral(z1, z2, turns, k, phase, per):
    n = int(turns*per); t = np.linspace(0, 1, n); z = z1+(z2-z1)*t**.86; a = phase+turns*2*np.pi*t; r = env(z)*k
    return np.stack([r*np.cos(a), r*np.sin(a), z], 1)
anchor = spiral(4.3, 19.2, 7.2, .93, 1.0, 11); anchor[:, 2] += R.normal(size=len(anchor))*.10
pts = []
for a, b in zip(anchor[:-1], anchor[1:]):
    L = np.linalg.norm(b-a); n = max(3, int(L/.05)); t = np.linspace(0, 1, n, endpoint=False)[:, None]; p = a+(b-a)*t-A(0, 0, 1)*(.16*L)*4*t*(1-t)
    m = (a+b)/2; o = unit(A(m[0], m[1], 0)); pts.append(p+o*.05*L*4*t*(1-t))
g = np.vstack(pts); ln = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(g, axis=0), axis=1))]); q = np.arange(0, ln[-1], .155); g = np.stack([np.interp(q, ln, g[:, c]) for c in range(3)], 1)
free = (np.linalg.norm(g[:, None]-used[None, :, :3], axis=2) > used[None, :, 3]+.09).all(1)
for i, p in enumerate(g):
    if free[i]: put('gold bead', ball(.074, 16, p)); cull.append((*p, .11))
print(free.sum(), 'beads')
wire = spiral(3.7, 20.0, 10.5, .88, 2.6, 60); wire += R.normal(size=wire.shape)*.0; j = np.cumsum(R.normal(size=wire.shape), 0)*.05; j -= np.stack([np.convolve(j[:, c], np.ones(41)/41, 'same') for c in range(3)], 1); wire += j
put('wire', tube(wire, .016, 6)); bulbs = []
for i in range(2, len(wire)-1, 2):
    p = wire[i]; o = unit(A(p[0], p[1], 0)); d = unit(o*.9+A(*R.normal(size=3))*.45+A(0, 0, .35))
    if len(used) and (np.linalg.norm(used[:, :3]-(p+d*.12), axis=1) < used[:, 3]+.10).any(): continue
    c = unit(np.cross(d, A(.3, .5, .8))); M = np.stack([c, np.cross(d, c), d], 1)
    put('socket', revolve([(.004, .10), (.034, .10), (.036, .0), (.026, -.02), (.004, -.02)], 14), M, p)
    t = np.linspace(0, 1, 14); put('bulb', revolve(np.stack([.040*np.sqrt(np.clip(np.sin(np.pi*(.12+.88*t)), 0, 1))*(1-.25*t)+.0015, .10+.13*t], 1)[::-1], 14), M, p); bulbs.append(p+d*.17); cull.append((*(p+d*.15), .13))
print(len(bulbs), 'bulbs')
# star
def star(s, h):
    a = np.pi/2+np.arange(10)*np.pi/5; r = np.where(np.arange(10) % 2 == 0, s, s*.42); v = np.vstack([np.stack([r*np.cos(a), 0*a, r*np.sin(a)], 1), [[0, -h, 0], [0, h, 0]]])
    return v, np.array([[i, (i+1) % 10, 10] for i in range(10)]+[[(i+1) % 10, i, 11] for i in range(10)])
put('star', star(1.25, .30), rot(.12, 0, .03), (0, 0, TOP+.95), smooth=False); put('gold', tube(np.array([[0, 0, TOP-.9], [0, 0, TOP-.2], [0, 0, TOP+.45]]), [.13, .10, .05], 20)); cull.append((0, 0, TOP+.95, .8))

# ---------------------------------------------------------------- needles
cull = np.array(cull); cell = {}
for i, (x, y, z, r) in enumerate(cull):
    for a in range(int((x-r)//.6), int((x+r)//.6)+1):
        for b in range(int((y-r)//.6), int((y+r)//.6)+1):
            for c in range(int((z-r)//.6), int((z+r)//.6)+1): cell.setdefault((a, b, c), []).append(i)
def inside(p, grow_=1.02):
    k = np.floor(p/.6).astype(int); bad = np.zeros(len(p), bool); key = (k[:, 0]+500)*1000000+(k[:, 1]+500)*1000+(k[:, 2]+500)
    for u in np.unique(key):
        l = cell.get((int(u//1000000)-500, int(u//1000 % 1000)-500, int(u % 1000)-500))
        if l: m = key == u; bad[m] = (np.linalg.norm(p[m][:, None]-cull[l][None, :, :3], axis=2) < cull[l][None, :, 3]*grow_).any(1)
    return bad
DENS = 135
base, axis, size, new = [], [], [], []; tw = {5: [], 8: [], 10: []}
for p, st, side in twigs:
    ln = np.linalg.norm(np.diff(p, axis=0), axis=1).sum(); n = max(6, int(ln*DENS)); u = (np.arange(n)+R.random(n))/n; k = u*(len(p)-1); i = np.minimum(k.astype(int), len(p)-2); f = (k-i)[:, None]
    base.append(p[i]*(1-f)+p[i+1]*f); axis.append(unit(p[i+1]-p[i])); size.append(np.minimum(1, .55+2.2*(1-u)*ln)*np.minimum(1, .6+u*3)); new.append((1-u)*ln < .20*side*R.uniform(.2, 1.3)); tw[len(p)].append(p)
base, axis, size, new = np.vstack(base), np.vstack(axis), np.concatenate(size), np.concatenate(new)
up = unit(A(0, 0, 1)-axis*axis[:, 2:]); sd = np.cross(axis, up); ph = R.normal(size=len(base))*1.15; ph = np.where(np.abs(ph) > 2.5, ph*.4, ph)
rad = up*np.cos(ph)[:, None]+sd*np.sin(ph)[:, None]; an = R.normal(.98, .13, len(base))[:, None]; d = axis*np.cos(an)+rad*np.sin(an); l = (.235*size*R.uniform(.78, 1.12, len(base)))[:, None]
b0 = base+rad*.012; b1 = b0+d*l*.5; b2 = b1+unit(d+axis*.18+up*.06)*l*.5
ok = ~(inside(b1)|inside(b2)|inside(b0)); P = np.stack([b0, b1, b2], 1)
strands('needles', P[ok&~new], np.array([.0085, .0108, .0035])); strands('new needles', P[ok&new], np.array([.0080, .0100, .0035]))
for k, q in tw.items():
    if q: q = np.array(q); w = ~inside(q.reshape(-1, 3), 1.0).reshape(q.shape[:2]).any(1); strands('twig', q[w], np.linspace(.024 if k > 5 else .015, .008, k))

# ---------------------------------------------------------------- under the tree
a = np.linspace(0, 1, 24); th = np.linspace(0, 2*np.pi, 121)[:-1]
rr = .5+4.9*a[:, None]*(1+.035*np.sin(9*th)); z = .10+.75*(1-a[:, None])**2.2+.03+.07*np.sin(9*th+1)*a[:, None]**2+.05
v, f = grid(np.stack([rr*np.cos(th), rr*np.sin(th), np.broadcast_to(z, rr.shape)], -1), wrap_v=True); c = np.cross(v[f[0, 1]]-v[f[0, 0]], v[f[0, 2]]-v[f[0, 0]]); f = f if c[2] > 0 else f[:, ::-1]
put('skirt', (v, f)); G = np.array(grow([tuple(p) for p in v], [tuple(int(i) for i in q) for q in f], count=210000, length=.40, radius=.0060, segments=5, spread=.45, curl=.035, turns=1.4, gravity=.45, clump=.55, seed=8)); G[..., 2] = np.maximum(G[..., 2], .07); strands('skirt fur', G[..., :3], G[..., 3])
def gift(c, h, yaw, paper, rib, two=True, bowsize=1.5):
    M = rot(yaw); h = A(*h); o = A(c[0], c[1], c[2]+h[2]+.055); put(paper, rbox(h, .05), M, o); w = .17
    put(rib, rbox((w, h[1]+.014, h[2]+.010), .012), M, o)
    if two: put(rib, rbox((h[0]+.014, w, h[2]+.012), .012), M, o)
    F = rot(0, -1.45); T = o+A(0, 0, h[2]+.10)
    for k in range(3): 
        for m, (v, f) in bow(rib, bowsize*(1-.18*k), loops=1, tails=k == 0): put(m, (v@F.T, f), M@rot(k*1.05+.4), T+A(0, 0, .06*k))
gift((-4.7, -5.0, 0), (1.55, 1.2, 1.0), .30, 'paper red', 'gold ribbon'); gift((-4.4, -4.8, 2.02), (.95, .75, .42), -.15, 'paper cream', 'red velvet', bowsize=1.2)
gift((-1.5, -6.6, 0), (1.1, 1.0, .62), -.22, 'paper green', 'gold ribbon', bowsize=1.4); gift((1.3, -5.6, 0), (1.25, 1.0, 1.15), .16, 'paper stripes', 'red velvet')
gift((-7.3, -3.2, 0), (1.0, 1.0, 1.5), .55, 'paper kraft', 'paper green ribbon'); gift((3.1, -7.7, 0), (.62, .62, .5), .5, 'paper gold', 'red velvet', bowsize=1.0)
# fallen ornaments on the floor
put('red gloss', ball(.48, 72, (-3.0, -9.0, .533))); put('gold gloss', ball(.38, 72, (-3.95, -8.6, .433)))
for q, o in (((-3.0, -9.0, .533), rot(.4, 1.9)), ((-3.95, -8.6, .433), rot(-1.0, 1.3))):
    for m, g in cap(.48+.10 if q[2] > .4 else .38+.10): put(m, g, o, q)
parts, _ = cone(.95); place([(m, (v+A(0, 0, HOOK+.62*.95), f)) for m, (v, f) in parts], A(3.6, -9.6, .465), rot(.7, 1.45))

# ---------------------------------------------------------------- room
BACK, FRONT, SIDE, CEIL = 9.5, -56., 24., 28.
def box(mat, lo, hi, r=.02): lo, hi = A(*lo), A(*hi); put(mat, rbox((hi-lo)/2, min(r, *((hi-lo)*.45))), None, (lo+hi)/2)
x, k = -SIDE, 0
while x < SIDE:
    y = FRONT+R.uniform(-14, 0)
    while y < BACK:
        l = R.uniform(11, 19); y1, y2 = max(y, FRONT), min(y+l, BACK)
        if y2-y1 > .1: box('floor '+'abc'[int(R.integers(3))], (x+.006, y1+.006, -.4), (x+1.194, y2-.006, R.uniform(.047, .052)), .018)   # above Alaya's built-in ground at z = 0
        y += l
    x += 1.2
box('floor gap', (-SIDE, FRONT, -.6), (SIDE, BACK, .012))
WX0, WX1, WZ0, WZ1 = -14.2, -6.6, 8.6, 23.5       # window in the back wall
for lo, hi in (((-SIDE, BACK, 0), (WX0, BACK+.6, CEIL)), ((WX1, BACK, 0), (SIDE, BACK+.6, CEIL)), ((WX0, BACK, 0), (WX1, BACK+.6, WZ0)), ((WX0, BACK, WZ1), (WX1, BACK+.6, CEIL))): box('wall', lo, hi)
box('wall', (-SIDE-.6, FRONT, 0), (-SIDE, BACK, CEIL)); box('wall', (SIDE, FRONT, 0), (SIDE+.6, BACK, CEIL)); box('wall', (-SIDE, FRONT-.6, 0), (SIDE, FRONT, CEIL)); box('ceiling', (-SIDE, FRONT, CEIL), (SIDE, BACK+.6, CEIL+.5))
box('trim', (-SIDE, BACK-.22, 0), (SIDE, BACK, 1.5), .06); box('trim', (-SIDE, BACK-.10, 1.5), (SIDE, BACK, 7.6), .03); box('trim', (-SIDE, BACK-.42, 7.6), (SIDE, BACK, 7.95), .10); box('trim', (-SIDE, BACK-.26, 7.30), (SIDE, BACK, 7.6), .06)
x = -SIDE+.6
while x < SIDE-4:                              # wainscot panels
    for a, b in (((x, 2.1), (x+4.0, 2.35)), ((x, 6.6), (x+4.0, 6.85)), ((x, 2.1), (x+.25, 6.85)), ((x+3.75, 2.1), (x+4.0, 6.85))): box('trim', (a[0], BACK-.24, a[1]), (b[0], BACK-.08, b[1]), .07)
    x += 4.75
for a, b in (((WX0-.6, WZ0-.5), (WX1+.6, WZ0+.02)), ((WX0-.6, WZ1-.02), (WX1+.6, WZ1+.6)), ((WX0-.6, WZ0), (WX0+.02, WZ1)), ((WX1-.02, WZ0), (WX1+.6, WZ1))): box('trim', (a[0], BACK-.30, a[1]), (b[0], BACK+.3, b[1]), .06)
box('trim', (WX0-.9, BACK-.75, WZ0-.35), (WX1+.9, BACK, WZ0), .08)
for x in np.linspace(WX0, WX1, 4)[1:-1]: box('trim', (x-.10, BACK+.05, WZ0), (x+.10, BACK+.30, WZ1), .04)
for z in np.linspace(WZ0, WZ1, 6)[1:-1]: box('trim', (WX0, BACK+.05, z-.10), (WX1, BACK+.30, z+.10), .04)
put('dusk', ([[-SIDE, 26, 0], [6, 26, 0], [6, 26, 34], [-SIDE, 26, 34]], [[0, 1, 2], [0, 2, 3]]), smooth=False)
for _ in range(60): put('town', ball(R.uniform(.05, .13), 10, (R.uniform(-22, 3), 25, R.uniform(6.5, 15)))) 
s = np.linspace(0, 1, 260); cz = np.linspace(.3, 25.2, 24)      # curtain
for x0, x1 in ((-14.6, -10.7),):
    w = 1+.0*cz; X = x0+(x1-x0)*s[:, None]*np.ones(24); Y = BACK-1.1+(.34+.06*np.sin(cz*.3))*np.sin(s[:, None]*2*np.pi*8.5+.25*np.sin(cz*.35))
    put('curtain', grid(np.stack([X, Y, np.broadcast_to(cz, X.shape)], -1)))
put('brass', tube(np.array([[-18.5, BACK-1.1, 25.4], [-10, BACK-1.1, 25.4], [-4.6, BACK-1.1, 25.4]]), .13, 16)); put('brass', ball(.28, 24, (-4.5, BACK-1.1, 25.4)))
# the window on the camera's side: seen only in the ornaments, and as soft light
LX, LY0, LY1, LZ0, LZ1 = -SIDE+.05, -37., -19., 6., 25.
for i in range(3):
    for j in range(4):
        y0, y1 = LY0+(LY1-LY0)*i/3+.25, LY0+(LY1-LY0)*(i+1)/3-.25; z0, z1 = LZ0+(LZ1-LZ0)*j/4+.25, LZ0+(LZ1-LZ0)*(j+1)/4-.25
        put('softwindow', ([[LX, y0, z0], [LX, y1, z0], [LX, y1, z1], [LX, y0, z1]], [[0, 1, 2], [0, 2, 3]]), smooth=False)
put('lampshade', revolve([(1.6, 13.5), (2.5, 9.8)], 48), None, (17.5, -30, 0)); put('brass', tube(np.array([[17.5, -30, 0], [17.5, -30, 6], [17.5, -30, 12]]), .12, 12))

# ---------------------------------------------------------------- scene
names = save()
M = dict(line.split(':') for line in '''bark:.085 .050 .030|.85|0
needles:.016 .054 .027|.34|0
new needles:.060 .118 .034|.32|0
twig:.17 .095 .045|.6|0
thread:.62 .50 .28|.3|0
gold:.86 .60 .24|.18|1
gold gloss:.93 .62 .20|.045|1
gold bead:.92 .66 .28|.12|1
red gloss:.56 .010 .014|.045|1
red satin:.50 .014 .018|.34|1
champagne:.88 .70 .52|.06|1
champagne satin:.86 .70 .53|.36|1
silver:.90 .90 .91|.04|1
ruby glass:.48 .008 .030|.05|1
gold glitter:.93 .66 .26|.14|1
red glitter:.62 .015 .025|.14|1
star:.95 .68 .28|.13|1
brass:.80 .56 .24|.16|1
dark:.02 .015 .01|.6|0
snow:.86 .88 .92|.8|0
minitree:.035 .13 .055|.7|0
candy red:.60 .012 .014|.10|0
candy white:.86 .84 .80|.10|0
candy green:.03 .28 .06|.12|0
pine cone:.150 .078 .040|.70|0
frost:.70 .68 .66|.85|0
ginger:.40 .185 .070|.82|0
icing:.88 .86 .82|.42|0
birch:.66 .47 .28|.62|0
red velvet:.36 .008 .014|.55|0
felt:.34 .010 .014|.95|0
red fuzz:.42 .020 .024|.5|0
white fur:.98 .97 .955|.75|0
skirt:.70 .67 .62|.95|0
skirt fur:.98 .97 .955|.75|0
wire:.012 .035 .015|.45|0
socket:.015 .040 .018|.40|0
paper red:.42 .016 .020|.28|0
paper cream:.74 .67 .55|.45|0
paper green:.018 .105 .055|.30|0
paper green ribbon:.020 .115 .060|.35|0
paper stripes:.78 .74 .68|.40|0
paper kraft:.42 .27 .15|.75|0
paper gold:.82 .60 .28|.30|1
gold ribbon:.88 .64 .28|.30|1
floor a:.185 .088 .040|.30|0
floor b:.220 .108 .050|.33|0
floor c:.155 .072 .034|.28|0
floor gap:.02 .012 .008|.9|0
wall:.42 .36 .29|.92|0
ceiling:.72 .69 .64|.95|0
trim:.74 .71 .65|.45|0
curtain:.30 .050 .045|.85|0'''.split('\n'))
extra = {'floor a': '(shader "plank.lisp" (grain 9 1.1 9) (rough .30))', 'floor b': '(shader "plank.lisp" (grain 11 1.4 9) (rough .33))', 'floor c': '(shader "plank.lisp" (grain 10 .9 9) (rough .28))',
         'paper stripes': '(shader "../lisp/stripes.lisp" (frequency 2.2) (stripe-color .50 .02 .025) (Ks .08))', 'birch': '(shader "plank.lisp" (grain 26 26 3) (rough .6))'}
glow = {'bulb': ('1 .56 .20', 26, 5), 'dusk': ('.030 .060 .17', .6, 0), 'town': ('1 .62 .28', 9, 3), 'softwindow': ('1 .80 .60', .9, 0), 'lampshade': ('1 .58 .25', 1.0, 0)}
L = ['; Written by make.py. 1 unit = 10 cm.', '(scene (version 0.3)', '  (camera (from 3.0 -45 8.6) (at .1 0 10.55) (up 0 0 1) (fov 33) (aperture .17) (focus 39.5))',
     '  (render (height 1400) (spp 200) (depth 7) (aspect .8) (clamp 8))', '  (grade (auto .115) (bloom .11) (vignette .30) (saturation 1.05) (balance 1 1 1))']
n = 0
def light(p, c, i):
    global n; n += 1; L.append('  (light "l%d" (position %.2f %.2f %.2f) (color %s) (intensity %.1f))' % (n, *p, c, i))
light((-22, -33, 20), '1 .80 .60', 330); light((-22, -23, 12), '1 .80 .60', 230)
light((17.5, -30, 14.2), '1 .60 .30', 260); light((-8, 14, 19), '.35 .52 1', 60)
light((.8, -4.2, 2.9), '1 .60 .28', 2.2)
zz = np.linspace(4.9, 17.6, 7)
for i, z in enumerate(zz): a = 2.39996*i+4.2; r = env(z)+.75; light((r*math.cos(a), r*math.sin(a), z), '1 .54 .20', 4.2)
light((0, -1.9, TOP+.9), '1 .66 .30', 5.0)
for m in sorted({m for _, m, _ in names}):
    if m in glow: c, p, far = glow[m]; L.append(f'  (material "{m}" (color {c}) (roughness 1) (metallic 0) (shader "glow.lisp" (power {p}) (far {far})'+(' (low .50 .20 .10) (z0 5) (z1 21)' if m == 'dusk' else '')+'))')
    elif m == 'glass': L.append('  (material "glass" (color .97 .985 .98) (roughness .02) (metallic 0) (ior 1.5))')
    else: c, r, k = M[m].split('|'); L.append(f'  (material "{m}" (color {c}) (roughness {r}) (metallic {k}){" "+extra[m] if m in extra else ""})')
var = {'needles': .55, 'new needles': .45, 'skirt fur': .2, 'white fur': .15, 'red fuzz': .3, 'twig': .3}
for name, m, kind in names: L.append(f'  (object "o {name}" (material "{m}") '+(f'(mesh "{name}.obj"))' if kind == 'mesh' else f'(curves (file "{name}.hair") (variation {var.get(m, 0)})))'))
B = '(offset 6.0 -6.6 .085) (rotate 0 0 20) (scale .98)'
L += ['  (material "tskin" (color .22 .11 .05) (roughness .9) (metallic 0))', '  (material "tpale" (color .50 .34 .20) (roughness .9) (metallic 0))', '  (material "tfur" (color .30 .105 .032) (roughness .38) (metallic 0))', '  (material "tpfur" (color .84 .46 .24) (roughness .38) (metallic 0))',
      '  (material "button" (color .012 .010 .010) (roughness .10) (metallic 0))', '  (material "nose" (color .035 .022 .018) (roughness .35) (metallic 0))',
      f'  (object "t1" {B} (material "tskin") (mesh "../teddy/body.obj"))', f'  (object "t2" {B} (material "tpale") (mesh "../teddy/pale.obj"))', f'  (object "t3" {B} (material "tfur") (curves (file "../teddy/body.hair") (variation .35)))', f'  (object "t4" {B} (material "tpfur") (curves (file "../teddy/pale.hair") (variation .3)))',
      f'  (object "t5" {B} (material "button") (radius 4) (sdf (union (sphere (radius .135) (center .35 3.20 1.05)) (sphere (radius .135) (center -.35 3.20 1.05)))))', f'  (object "t6" {B} (material "nose") (radius 4) (sdf (ellipsoid (radii .17 .12 .10) (center 0 2.95 1.28)))))']
(HERE/'Xmas.alaya').write_text('\n'.join(L)+'\n')
print(sum(len(f) for q in meshes.values() for _, f in q), 'triangles', len(bulbs), 'bulbs', n, 'lights')
