"""The orangutan waves in the wind: python3 examples/orangutan/film.py FOLDER [SECONDS]   (after make.py; numpy, scikit-image, torch with CUDA)
Simulates every long strand on the GPU and writes the geometry of each frame to FOLDER/geo/NNNN; render_film.py renders them.
Strands are chains of fixed length with gravity, bending toward the groomed shape, drag in a gusty wind and collision with the body."""
import math, shutil, sys, time
from pathlib import Path
import numpy as np, torch
HERE = Path(__file__).resolve().parent
exec((HERE/'make.py').read_text().split('\nbody, bare')[0].replace('SHARE = ', 'SHARE = 1. #'), globals())   # the shape of the body, without growing the hair again
OUT = Path(sys.argv[1])/'geo'; SECONDS = float(sys.argv[2]) if len(sys.argv) > 2 else 8.
FPS, SUB, WARM = 24, 10, 1.5
DEV = 'cuda'; torch.manual_seed(1); T = lambda a: torch.as_tensor(np.asarray(a), dtype=torch.float32, device=DEV)

# --- the pose: rotations about the y axis ---
ELBOW, WRIST, NECK = A(1.30, -.10, 2.42), A(1.52, -.30, 3.30), A(0, 0, 2.45)
def ease(a, b, t): x = min(max((t-a)/(b-a), 0), 1); return x*x*(3-2*x)
def pose(t):
    """Angles of forearm, hand and head at time t (radians)."""
    on = ease(.2, 1.1, t); f = 2*math.pi*.95; s = t-.2
    return on*(.03+.27*math.sin(f*s)), on*.20*math.sin(f*s-.9), on*(.055*math.sin(f*s/2)+.02)
def gust(t): return .10+.90*ease(1.3, 2.3, t)*(1-.70*ease(3.6, 4.4, t))+.80*ease(4.7, 5.5, t)*(1-ease(6.6, 7.8, t))-.27*ease(6.6, 7.8, t)
def weights(p):
    """How much each point of the rest pose follows forearm, hand and head."""
    x, z = p[:, 0], p[:, 2]; axis = WRIST-ELBOW; long = np.linalg.norm(axis); s = (p-ELBOW)@(axis/long); arm = ramp(.88, 1.0, x)*(z > 1.9)
    return np.stack([arm*ramp(-.12, .28, s), arm*ramp(long-.10, long+.16, s), ramp(2.32, 2.72, z)*(1-ramp(.90, 1.0, np.abs(x)))], 1).astype('f4')
def turn(p, c, a, back=False):
    """p turned about the y axis through c by the angles a."""
    a = -a if back else a; s, k = torch.sin(a), torch.cos(a); x, z = p[..., 0]-c[0], p[..., 2]-c[2]
    return torch.stack([c[0]+k*x+s*z, p[..., 1], c[2]-s*x+k*z], -1)
def posed(p, w, t):
    a, b, c = pose(t); w = w.reshape(w.shape[0], *([1]*(p.dim()-2)), 3)
    return turn(turn(turn(p, WRIST, w[..., 1]*b), ELBOW, w[..., 0]*a), NECK, w[..., 2]*c)

# --- what make.py wrote ---
def read_hair(name):
    raw = (HERE/f'{name}.hair').read_bytes(); n, k = struct.unpack('<2I', raw[4:12]); m = k//n; o = 128+2*n
    return raw[:o], np.frombuffer(raw, '<f4', 3*k, o).reshape(n, m, 3), raw[o+12*k:]
def read_obj(name):
    v, f = [], []
    for line in (HERE/f'{name}.obj').open(): (v if line[:2] == 'v ' else f).append(line) if line[:2] in ('v ', 'f ') else None
    v = np.array([l.split()[1:] for l in v], 'f4'); return T(v), T(weights(v)), ''.join(f)
hair = [read_hair(f'hair{i}') for i in range(4)]; velvet = read_hair('velvet')
split = np.cumsum([0]+[len(h[1]) for h in hair]); rest = np.concatenate([h[1] for h in hair]); N, M, _ = rest.shape
rootw = T(weights(rest[:, 0])); velw = T(weights(velvet[1][:, 0])); velp = T(velvet[1]); meshes = {k: read_obj(k) for k in ('body', 'skin')}
dots = {k: T(np.fromfile(HERE/f'{k}.f32', '<f4').reshape(-1, 4)) for k in ('eyes', 'pupils', 'nostrils', 'mouth')}
normal = T(slope(furry, rest[:, 0])); rest = T(rest); seg = (rest[:, 1:]-rest[:, :-1]).norm(dim=2); print(f'{N:,} strands, {N*M:,} points', flush=True)

# --- collision: every part of the body moves rigidly and keeps a list of the strands near it ---
def hit(q, p):
    """Distance and outward direction."""
    if q[0] == 'e':
        r = T(q[2]); v = p-T(q[1]); a = (v/r).norm(dim=-1); g = v/(r*r); m = g.norm(dim=-1).clamp_min(1e-6); return a*(a-1)/m, g/m[..., None]
    a = T(q[1]); b = T(q[2])-a; v = p-a; h = ((v@b)/(b@b)).clamp(0, 1); v = v-h[..., None]*b; m = v.norm(dim=-1).clamp_min(1e-6); return m-(q[3]+(q[4]-q[3])*h), v/m[..., None]
solid = []
for q in FURRY+SKIN:
    c = A(*q[1]) if q[0] == 'e' else (A(*q[1])+A(*q[2]))/2; bone = None
    if c[2] > 2.7 and abs(c[0]) < .95: bone = 2
    elif c[0] > 1.05 and c[2] > 3.4: bone = 1
    elif q == FURRY[4]: bone = 0
    d = torch.cat([hit(q, r)[0] for r in rest.split(50000)]); near = torch.nonzero(d.amin(1) < (.75 if q in FURRY else .4))[:, 0]
    if len(near): solid.append((q, bone, near, torch.minimum(d[near]*.72, .03+.17*(d[near]/.4).clamp(0, 1))))     # the hair underneath carries the strand: it keeps most of its height
def collide(x, t):
    fore, hand, head = (T(a) for a in pose(t)); touch = torch.zeros(N, M, dtype=torch.bool, device=DEV)
    for q, bone, near, gap in solid:
        p = x[near]
        if bone == 2: p = turn(p, NECK, head, True)
        if bone in (0, 1): p = turn(p, ELBOW, fore, True)
        if bone == 1: p = turn(p, WRIST, hand, True)
        d, n = hit(q, p); push = (gap-d).clamp_min(0); push[:, :2] = 0; p = p+push[..., None]*n
        if bone == 1: p = turn(p, WRIST, hand)
        if bone in (0, 1): p = turn(p, ELBOW, fore)
        if bone == 2: p = turn(p, NECK, head)
        inside = push > 0; x[near] = torch.where(inside[..., None], p, x[near]); touch[near] |= inside
    x[..., 2] = torch.maximum(x[..., 2], floor); return touch
floor = rest[..., 2].clamp(max=.02)

# --- forces. The groomed shape already hangs, so G is only the part of the weight that the bending does not carry ---
G, DRAG, SPEED = 9., 4.2, 10.; WIND = T((.90, .42, .10)); WIND = WIND/WIND.norm()
s = torch.linspace(0, 1, M, device=DEV); stiff = (20+130*(1-s)**2)[None, :, None]; free = (.30+.70*s**.7)[None, :, None]     # the lower part of a strand lies under others
facing = (-(normal@WIND)).clamp(-1, 1); shelter = (.72+.28*facing)[:, None, None]; loose = (torch.rand(N, 1, 1, device=DEV)*.5+.75)
def wind(x, t):
    a = x@WIND; y, z = x[..., 1], x[..., 2]; w = SPEED*gust(t)
    swell = 1+.38*torch.sin(2.6*a-7.5*t+1.1*z)+.22*torch.sin(5.1*a-13.1*t-1.9*z+1.3*y+1.)
    out = WIND*(w*swell)[..., None]; out[..., 2] += w*(.26*torch.sin(3.4*a-10.3*t+2.2*y)+.13*torch.sin(7.7*a-19*t+3*z)); out[..., 1] += w*.18*torch.sin(3.*a-8.9*t+2.7*z+2)
    return out
def step(x, v, t, dt):
    goal = posed(rest, rootw, t); drag = DRAG*free*loose
    v = (v+dt*(stiff*(goal-x)+drag*shelter*wind(x, t)))/(1+dt*(drag+.8)); v[..., 2] -= dt*G*free[..., 0]
    p = x+dt*v; p[:, :2] = goal[:, :2]; fix = torch.zeros_like(p); prev = p[:, 1]
    q = [p[:, 0], p[:, 1]]
    for i in range(2, M):                       # follow the leader: every segment keeps its length
        d = p[:, i]-prev; prev = prev+d*(seg[:, i-1]/d.norm(dim=1).clamp_min(1e-9))[:, None]; q.append(prev)
    q = torch.stack(q, 1); fix = q-p; touch = collide(q, t); v = (q-x)/dt; v[:, :-1] -= .85*fix[:, 1:]/dt
    v = torch.where(touch[..., None], v*.9, v); fast = v.norm(dim=2, keepdim=True); return q, v*(14/fast.clamp_min(14))

def trim(x):
    """Leaves out the few strands that hang across the face when the air is calm."""
    over = ((((x[..., 0]/.42)**2+((x[..., 2]-2.88)/.44)**2) < 1) & (x[..., 1] < -.68)).any(1).cpu().numpy(); print(f'{over.sum()} strands cut in front of the face')
    for i, (a, p, tail) in enumerate(hair):
        d = np.frombuffer(tail, '<f4').reshape(-1, M).copy(); d[over[split[i]:split[i+1]]] = 0; hair[i] = (a, p, d.tobytes())
def save(n, t, x):
    to = OUT/f'{n:04d}'; to.mkdir(parents=True, exist_ok=True); points = x.cpu().numpy()
    for i, (head, _, tail) in enumerate(hair):
        with (to/f'hair{i}.hair').open('wb') as o: o.write(head); o.write(points[split[i]:split[i+1]].astype('<f4').tobytes()); o.write(tail)
    with (to/'velvet.hair').open('wb') as o: o.write(velvet[0]); o.write(posed(velp, velw, t).cpu().numpy().astype('<f4').tobytes()); o.write(velvet[2])
    for k, (p, w, f) in meshes.items():
        p = posed(p[:, None], w, t)[:, 0].cpu().numpy(); (to/f'{k}.obj').write_text('o x\nsm 1\n'+('v %.5f %.5f %.5f\n'*len(p)) % tuple(p.ravel().tolist())+f)
    for k, p in dots.items():
        q = p.clone(); q[:, :3] = turn(p[:, :3], NECK, T(pose(t)[2])); q.cpu().numpy().astype('<f4').tofile(to/f'{k}.f32')
    shutil.copy(HERE/'backdrop.obj', to)

with torch.no_grad():
    x, v, begin = rest.clone(), torch.zeros_like(rest), time.time(); dt = 1/FPS/SUB
    for i in range(int(-WARM*FPS*SUB), int(SECONDS*FPS)*SUB):
        if i == 0: trim(x)
        if i >= 0 and i % SUB == 0:
            save(i//SUB, i*dt, x)
            if i//SUB % 24 == 0: print(f'frame {i//SUB}, {time.time()-begin:.0f} s, speed mean {v.norm(dim=2).mean():.2f} 99.9 % {v.norm(dim=2)[::7].flatten().kthvalue(int(.999*v[::7, :, 0].numel()))[0]:.1f}, tips moved {(x-posed(rest, rootw, i*dt))[:, -1].norm(dim=1).mean():.3f}', flush=True)
        x, v = step(x, v, max((i+1)*dt, 0) if i >= 0 else i*dt, dt)
        if not torch.isfinite(x).all(): raise SystemExit('the simulation blew up')
print('done')
