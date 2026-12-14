from pathlib import Path
from math import cos, sin, pi, tau, sqrt
from collections import defaultdict
from random import Random

root = Path(__file__).resolve().parent
(root / "assets").mkdir(exist_ok=True)
meshes = defaultdict(lambda: ([], []))
palette = {
    'stone':(.74,.62,.44), 'masonry':(.41,.117,.045),
    'oak':(.28,.12,.052), 'oakDark':(.18,.068,.029), 'oakLight':(.37,.18,.082),
    'oakMid':(.32,.142,.06), 'grain':(.21,.082,.036), 'trim':(.105,.046,.023),
    'cream':(.76,.59,.37), 'ceiling':(.83,.77,.64), 'floor':(.31,.19,.104), 'rug':(.68,.44,.22),
    'rugDeep':(.23,.088,.040), 'rugOchre':(.61,.26,.063), 'rugEcru':(.81,.59,.34),
    'orange':(.65,.19,.055), 'orangeDark':(.45,.109,.033), 'orangeEdge':(.78,.28,.09),
    'olive':(.34,.39,.087), 'oliveDark':(.18,.23,.044), 'linen':(.82,.67,.44),
    'brass':(.68,.39,.14), 'black':(.037,.028,.024), 'glass':(.067,.12,.116),
    'glassLight':(.16,.21,.185), 'paper':(.77,.68,.49), 'red':(.52,.08,.053),
    'brown':(.21,.092,.047), 'blue':(.108,.224,.225), 'sky':(.43,.67,.73),
    'hill':(.21,.36,.28), 'hillLight':(.39,.48,.29), 'curtain':(.60,.34,.12),
    'curtainDark':(.42,.20,.075), 'leaf':(.16,.29,.087), 'leafLight':(.29,.39,.10),
    'shade':(.90,.63,.32), 'lamp':(.12,.37,.31), 'paperGold':(.80,.47,.17),
}

def add(mat, vertices, faces):
    verts, polys = meshes[mat]
    offset = len(verts)
    verts.extend(vertices)
    polys.extend(tuple(offset + i + 1 for i in face) for face in faces)

def zbox(mat, center, size, bevel=0, yaw=0, group=None):
    x,y,z = center
    a,b,c = (t/2 for t in size)
    if not bevel:
        vs=[(-a,-b,-c),(a,-b,-c),(a,b,-c),(-a,b,-c),
            (-a,-b,c),(a,-b,c),(a,b,c),(-a,b,c)]
        fs=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    else:
        r=min(bevel,a*.92,b*.92,c*.92)
        layers=[(-c,a-r,b-r,0)]
        for i in range(1,5):
            theta=(pi/2)*i/4
            layers.append((-c+r*(1-cos(theta)),a-r+r*sin(theta),b-r+r*sin(theta),r*sin(theta)))
        layers+= [(-h,aa,bb,rr) for h,aa,bb,rr in layers[::-1]]
        vs=[]
        for h,aa,bb,rr in layers:
            # Keep a small corner radius at the planar cap to preserve topology.
            rr=max(rr, .0001)
            for sx,sy,theta in [(1,1,0),(-1,1,pi/2),(-1,-1,pi),(1,-1,3*pi/2)]:
                for j in range(5):
                    t=theta+(pi/2)*j/4
                    vs.append((sx*(aa-rr)+rr*cos(t),sy*(bb-rr)+rr*sin(t),h))
        n=20
        fs=[tuple(range(n-1,-1,-1)),tuple(range(len(vs)-n,len(vs)))]
        for k in range(len(layers)-1):
            for i in range(n):
                j=(i+1)%n
                fs.append((k*n+i,k*n+j,(k+1)*n+j,(k+1)*n+i))
    verts=[]
    for u,v,w in vs:
        p=(x+u*cos(yaw)-v*sin(yaw),y+u*sin(yaw)+v*cos(yaw),z+w)
        verts.append(group(p) if group else p)
    add(mat,verts,fs)

def lathe(mat, x,y, profile, n=40):
    vs=[(x+radius*cos(tau*i/n),y+radius*sin(tau*i/n),z)
        for z,radius in profile for i in range(n)]
    faces=[tuple(range(n-1,-1,-1))]
    for k in range(len(profile)-1):
        for i in range(n):
            j=(i+1)%n
            faces.append((k*n+i,k*n+j,(k+1)*n+j,(k+1)*n+i))
    faces.append(tuple(range(len(vs)-n,len(vs))))
    add(mat,vs,faces)

def plane(mat, points):
    add(mat,points,[tuple(range(len(points)))])

def disk_wall(mat,x,y,z,ax,az,start=0,end=tau,n=50):
    points=[(x,y,z)]+[(x+ax*cos(start+(end-start)*i/n),y,z+az*sin(start+(end-start)*i/n))
                       for i in range(n+1)]
    add(mat,points,[(0,i+1,i+2) for i in range(n)])

def oval_floor(mat,x,y,z,ax,ay,n=72):
    vs=[(x,y,z)]+[(x+ax*cos(tau*i/n),y+ay*sin(tau*i/n),z) for i in range(n)]
    add(mat,vs,[(0,i+1,(i+1)%n+1) for i in range(n)])

rng=Random(73)
# Open-front room, wall panels, window and a coarse geometric wool rug.
zbox('floor',(0,-.6,-.065),(11.8,10.6,.13))
zbox('oakDark',(0,3.96,2.7),(11.2,.21,5.4))
zbox('oakDark',(-5.52,-.66,2.7),(.18,9.3,5.4))
zbox('ceiling',(0,-.90,5.49),(11.15,9.75,.18))
zbox('trim',(0,3.73,5.33),(11.05,.16,.14))
zbox('trim',(-5.32,-.70,5.33),(.16,9.10,.14))
for i in range(42):
    x=-5.45+.267*i
    zbox(rng.choice(('oak','oakMid','oakLight','oakDark','oakMid')), (x,3.824,2.70),(.260,.054,5.4))
    for _ in range(5):
        gx=x+rng.uniform(-.11,.11)
        gz=rng.uniform(.1,5.3)
        ln=min(rng.uniform(.19,1.42),2*min(gz,5.4-gz))
        w=rng.uniform(.003,.012)
        plane(rng.choice(('grain','oak','oakMid')),[(gx,3.796,gz-ln/2),(gx+w,3.796,gz),(gx+.006,3.796,gz+ln/2),(gx-w,3.796,gz)])
for i in range(34):
    y=-5.15+.267*i
    zbox('masonry',(-5.401,y,2.70),(.053,.267,5.4))
zbox('trim',(0,3.74,.13),(11.04,.11,.26))
zbox('trim',(-5.34,-.7,.13),(.11,9.3,.26))
for j in range(21):
    x=-5.3+.53*j
    for k in range(4):
        a=-5.8+2.38*k+(j%2)*.46
        b=min(a+2.36,3.82)
        if b>a:
            zbox(rng.choice(('floor','oakMid','oak','oakLight')), (x,(a+b)*.5,.007),(.519,b-a,.014))
oval_floor('rugDeep',-.86,-.65,.024,3.76,2.27)
oval_floor('rugOchre',-.86,-.65,.026,3.61,2.14)
oval_floor('rugEcru',-.86,-.65,.028,3.34,1.96)
oval_floor('rug',-.86,-.65,.030,3.22,1.86)
oval_floor('rugOchre',-.86,-.65,.032,3.06,1.70)
oval_floor('rug',-.86,-.65,.034,2.92,1.60)
for x in [-3.15,-2.24,-1.33,-.42,.49,1.40]:
    for y in [-1.35,-.62,.11]:
        plane('rugEcru',[(x-.32,y,.036),(x,y-.24,.036),(x+.32,y,.036),(x,y+.24,.036)])
        plane('rugOchre',[(x-.18,y,.037),(x,y-.13,.037),(x+.18,y,.037),(x,y+.13,.037)])
for i in range(1650):
    x=rng.uniform(-4.62,2.90); y=rng.uniform(-2.9,1.61)
    dist=((x+.86)/3.73)**2+((y+.65)/2.24)**2
    if .91<dist<1:
        plane(rng.choice(('rugOchre','rugDeep','brown')),[(x,y,.039),(x+.019,y+.012,.039),(x-.009,y+.021,.039)])
# Picture window with a simple exterior silhouette, mullions and woven curtains.
zbox('trim',(-2.28,3.73,3.46),(4.59,.16,2.31),.04)
zbox('cream',(-2.28,3.625,3.46),(4.37,.09,2.12))
plane('sky',[(-4.34,3.576,2.49),(-.22,3.576,2.49),(-.22,3.576,4.43),(-4.34,3.576,4.43)])
disk_wall('paperGold',-3.17,3.571,3.87,.31,.31)
plane('hillLight',[(-4.34,3.570,2.50),(-.22,3.570,2.50),(-.22,3.570,3.20),(-1.20,3.570,3.39),(-2.3,3.570,3.17),(-3.32,3.570,3.42),(-4.34,3.570,3.20)])
plane('hill',[(-4.34,3.568,2.50),(-.22,3.568,2.50),(-.22,3.568,3.02),(-1.50,3.568,3.09),(-2.30,3.568,2.91),(-3.40,3.568,3.05),(-4.34,3.568,2.92)])
for x in (-4.35,-2.28,-.21):
    zbox('cream',(x,3.54,3.46),(.072,.075,1.99))
for z in (2.48,3.46,4.45):
    zbox('cream',(-2.28,3.53,z),(4.23,.095,.063))
zbox('oakLight',(-2.28,3.50,2.39),(4.63,.33,.12),.035)
for center in (-4.40,-.10):
    for i in range(11):
        x=center+(i-5)*.059
        tuck=cos(i*1.1)*.055
        zbox('curtain' if i%3 else 'curtainDark',(x,3.43+tuck,3.39),(.075,.145,2.37),.036)
zbox('brass',(-2.24,3.41,4.64),(5.20,.045,.045),.020)
# Low orange sofa, tufting, piping and pillows.
for x in (-3.47,-.14):
    for y in (1.55,2.85):
        lathe('trim',x,y,[(.015,.095),(.28,.118)],20)
zbox('orangeDark',(-1.81,2.16,.50),(4.03,1.81,.67),.19)
zbox('orange',(-1.81,2.94,1.19),(3.55,.47,1.27),.19)
for i,x in enumerate((-2.94,-1.81,-.68)):
    zbox('orangeDark',(x,2.82,1.25),(1.11,.47,1.08),.20)
    zbox('orange',(x,2.71,1.27),(1.06,.42,1.01),.19)
    for bx in (x-.22,x+.22):
        for bz in (1.26,1.56):
            zbox('orangeDark',(bx,2.491,bz),(.080,.025,.080),.012)
    zbox('orange',(x,1.91,.89),(1.10,1.31,.33),.14)
    zbox('orangeEdge',(x,1.265,.87),(.95,.027,.038),.013)
for x in (-3.61,-.01):
    zbox('orange',(x,2.14,1.02),(.51,1.86,.86),.23)
    zbox('orangeEdge',(x,1.239,1.02),(.32,.046,.043),.016)
def tilt_x(x0,y0,z0,angle):
    def transform(p):
        x,y,z=p
        return x0+x*cos(angle)+z*sin(angle),y0+y,z0-x*sin(angle)+z*cos(angle)
    return transform
for x,z,angle,mat in [(-3.12,1.28,-.24,'olive'),(-.49,1.24,.32,'linen')]:
    pillow=tilt_x(x,2.48,z,angle)
    zbox(mat,(0,0,0),(.66,.27,.62),.126,group=pillow)
    for i in range(5):
        zbox('oliveDark' if mat=='olive' else 'curtain',((i-2)*.087,-.138,0),(.027,.013,.40),.005,group=pillow)
# Walnut coffee table and legs, magazines, ashtray and cup.
zbox('stone',(-1.02,-.56,.69),(2.74,1.31,.16),.068)
zbox('oakDark',(-1.02,-.56,.578),(2.44,1.11,.12),.04)
for x in (-2.08,.04):
    for y in (-1.01,-.11):
        lathe('trim',x,y,[(.034,.038),(.59,.082)],16)
for k,(mat,a) in enumerate([('oliveDark',.10),('red',-.13),('paperGold',.21)]):
    z=.792+k*.038
    zbox('paper',(-1.69,-.51,z),(.73,.51,.028),.008,yaw=a)
    zbox(mat,(-1.69,-.51,z+.016),(.75,.53,.010),.003,yaw=a)
zbox('cream',(-1.69,-.57,.895),(.49,.045,.008),yaw=.21)
zbox('cream',(-1.67,-.45,.895),(.44,.026,.008),yaw=.21)
lathe('oliveDark',-.70,-.57,[(.77,.23),(.80,.27),(.855,.27),(.85,.23),(.809,.18)])
lathe('cream',-.08,-.43,[(.77,.10),(.79,.15),(.81,.15),(.81,.13)])
lathe('cream',-.08,-.43,[(.809,.071),(.83,.084),(.99,.109),(1.005,.106),(1.008,.084),(.93,.07)])
lathe('brown',-.08,-.43,[(.974,.083),(.977,.084)])
# Avocado lounge chair in the foreground, angled inward.
ch_angle=-.54
def chair(p):
    x,y,z=p
    return -3.76+x*cos(ch_angle)-y*sin(ch_angle),-1.68+x*sin(ch_angle)+y*cos(ch_angle),z
for x in (-.61,.61):
    for y in (-.53,.53):
        px,py,_=chair((x,y,0))
        lathe('trim',px,py,[(.018,.071),(.35,.088)],16)
zbox('oakDark',(0,0,.43),(1.54,1.42,.25),.067,group=chair)
zbox('olive',(0,-.035,.67),(1.22,1.25,.42),.178,group=chair)
zbox('olive',(0,.61,1.13),(1.42,.43,1.24),.20,group=chair)
zbox('oliveDark',(0,.387,1.49),(1.13,.035,.08),.015,group=chair)
for x in (-.71,.71):
    zbox('oakLight',(x,0,.99),(.18,1.18,.15),.065,group=chair)
    zbox('oakDark',(x,-.40,.68),(.13,.15,.53),.035,group=chair)
# Walnut TV cabinet and convex CRT with concentric stepped bezel.
tvx,tvy=3.42,2.53
rotation=-.14
def tv(p):
    x,y,z=p
    return tvx+x*cos(rotation)-y*sin(rotation),tvy+x*sin(rotation)+y*cos(rotation),z
zbox('oakDark',(0,0,.54),(2.92,1.39,.89),.065,group=tv)
for x in (-1.19,1.19):
    zbox('trim',(x,0,.13),(.26,1.04,.23),.04,group=tv)
zbox('oakLight',(0,0,1.00),(2.99,1.46,.16),.045,group=tv)
zbox('oak',(0,0,1.73),(2.73,1.34,1.39),.12,group=tv)
zbox('oakDark',(0,-.663,1.72),(2.59,.09,1.24),.042,group=tv)
zbox('brass',(-.25,-.719,1.75),(1.96,.114,1.17),.052,group=tv)
zbox('black',(-.25,-.789,1.75),(1.80,.084,1.04),.040,group=tv)
def crt():
    vs=[tv((-.25,-.934,1.75))]
    n,rings=72,10
    for k in range(1,rings+1):
        r=k/rings
        for i in range(n):
            t=tau*i/n
            u=cos(t); v=sin(t)
            vs.append(tv((-.25+.83*r*(1 if u>=0 else -1)*abs(u)**.54,
                           -.934+.091*r*r,1.75+.456*r*(1 if v>=0 else -1)*abs(v)**.54)))
    faces=[(0,i+1,(i+1)%n+1) for i in range(n)]
    for k in range(rings-1):
        for i in range(n):
            j=(i+1)%n
            a=1+k*n
            faces.append((a+i,a+n+i,a+n+j,a+j))
    add('glass',vs,faces)
crt()
for i in range(12):
    zbox('black',(.957,-.721,1.39+.048*i),(.43,.028,.026),.005,group=tv)
for x,z in ((.84,2.12),(1.10,2.12)):
    for mat,rr,yy in [('brass',.098,-.759),('black',.072,-.811)]:
        vs=[tv((x+rr*cos(tau*i/24),yy,z+rr*sin(tau*i/24))) for i in range(24)]
        plane(mat,vs)
    zbox('cream',(x,-.822,z+.038),(.013,.013,.043),group=tv)
for x in (-.80,.80):
    zbox('brass',(x,-.717,.57),(.39,.068,.055),.015,group=tv)
# Cylindrical table, ceramic lamp, dracaena and a framed period print.
lathe('oakDark',.86,2.36,[(.02,.46),(.11,.48),(.69,.41),(.73,.58),(.78,.58)],48)
lathe('oakLight',.86,2.36,[(.75,.57),(.82,.58),(.84,.56)],48)
lathe('lamp',.86,2.36,[(.84,.24),(.88,.28),(1.03,.34),(1.26,.37),(1.48,.28),(1.61,.14),(1.68,.11)])
lathe('brass',.86,2.36,[(1.59,.10),(1.95,.077)])
lathe('shade',.86,2.36,[(1.83,.71),(1.86,.72),(2.61,.467),(2.64,.456),
                         (2.63,.443),(1.87,.685),(1.84,.69)],64)
lathe('curtain',.86,2.36,[(1.83,.715),(1.86,.722),(1.88,.711)],64)
lathe('curtain',.86,2.36,[(2.603,.474),(2.631,.466),(2.647,.457)],64)
px,py=-4.75,2.65
lathe('orangeDark',px,py,[(.015,.28),(.09,.33),(.57,.46),(.62,.47),(.65,.45)])
lathe('brown',px,py,[(.630,.42),(.635,.43)])
for i in range(20):
    t=i*2.39996
    h=.69+rng.random()*1.50
    spread=.42+rng.random()*.61
    base=(px,py,.61+rng.uniform(.0,.38))
    mid=(px+spread*.51*cos(t),py+spread*.51*sin(t),h+.18)
    end=(px+spread*cos(t),py+spread*sin(t),h)
    nx,ny=-sin(t)*.097,cos(t)*.097
    add('leaf' if i%3 else 'leafLight',[base,(mid[0]+nx,mid[1]+ny,mid[2]-.04),
                                      end,(mid[0]-nx,mid[1]-ny,mid[2]-.04),mid],
        [(0,1,4),(1,2,4),(2,3,4),(3,0,4)])
zbox('trim',(3.36,3.74,3.65),(2.27,.13,1.90),.035)
zbox('linen',(3.36,3.656,3.65),(2.13,.039,1.77))
zbox('brown',(3.36,3.63,3.65),(1.81,.018,1.46))
for i,(x,z,w,h,mat) in enumerate([(3.42,3.79,.58,.51,'orange'),(3.42,3.79,.43,.37,'rugOchre'),
                                  (3.42,3.79,.30,.25,'rugEcru'),(3.42,3.79,.17,.14,'paperGold'),
                                  (3.15,3.41,.49,.31,'blue'),(3.15,3.41,.36,.22,'olive')]):
    disk_wall(mat,x,3.617-i*.001,z,w,h)
# A record sleeve and a couple of books by the television.
for z,mat in [(1.103,'blue'),(1.166,'linen')]:
    zbox(mat,(4.55,2.35,z),(.45,.41,.052),.008,yaw=.18)
zbox('red',(4.54,2.38,1.217),(.49,.44,.037),.006,yaw=.09)

lights=[
    ('window wash',(-3.00,2.25,4.11),(.82,.93,1),38),
    ('warm room source',(1.0,-1.7,4.8),(1,.83,.66),76),
    ('front fill',(3.3,-4.2,3.64),(1,.90,.77),53),
    ('side fill',(-3.55,-2.65,3.62),(1,.83,.65),29),
    ('lamp under shade',(.86,2.36,1.78),(1,.61,.30),2.4),
]
def rgb_text(rgb, gain=1.):
    return ' '.join(f'{c*gain:.4f}' for c in rgb)

def shader_clause(mat, rgb):
    """dr_sbcl solid textures, lit as plain diffuse surfaces."""
    woods = {'oak':(1.2,True), 'oakLight':(.9,True), 'oakDark':(.8,True), 'oakMid':(1.05,True),
             'floor':(1.2,False)}
    if mat in woods:
        scale, upright = woods[mat]
        axes = ' (space-axes 2 0 1)' if upright else ''
        return (f' (shader "wood" (Ks 0) (Kd 1) (ring-scale 11) (light-wood {rgb_text(rgb,1.21)})'
                f' (dark-wood {rgb_text(rgb,.72)}) (space-scale {scale}){axes})')
    if mat == 'stone':
        return f' (shader "marble" (Ks 0) (Kd 1) (marble-color {rgb_text(rgb,.13)}) (space-scale 2.1))'
    if mat == 'masonry':  # a Z-up side wall: courses run along Y, stacked in Z
        return (f' (shader "brick" (brickcolor {rgb_text(rgb)}) (mortarcolor .52 .392 .285)'
                ' (brickwidth .58) (brickheight .195) (mortarthickness .024) (axis 2)'
                ' (space-scale .87) (space-axes 1 2 0))')
    if mat == 'lamp':
        return ' (shader "ceramic" (Kd 1) (Ks .48) (roughness .22))'
    return ''

lines=['(scene (version 0.3)',
       ' (camera (from 5.10 -9.60 4.60) (at -.20 1.10 2.03) (up 0 0 1) (fov 40))',
       ' (render (height 750) (spp 128) (depth 3) (aspect 1.333333))']
for name,pos,rgb,power in lights:
    lines.append(f' (light "{name}" (position {" ".join(map(str,pos))}) (color {" ".join(map(str,rgb))}) (intensity {power*.7:.1f}))')
for mat,(vertices,faces) in meshes.items():
    rgb=palette[mat]
    rough=.29 if mat=='glass' else .41 if mat in ('brass','lamp','oakLight') else .72
    metal=.68 if mat=='brass' else .25 if mat=='glass' else .0
    lines.append(f' (material "{mat}" (color {" ".join(map(str,rgb))}) (roughness {rough}) (metallic {metal}){shader_clause(mat,rgb)})')
    with (root/'assets'/f'{mat}.obj').open('w') as file:
        print('sm',file=file)
        for vertex in vertices:
            print('v '+' '.join(f'{t:.6f}' for t in vertex),file=file)
        for face in faces:
            print('f '+' '.join(map(str,face)),file=file)
    lines.append(f' (object "mesh_{mat}" (mesh "assets/{mat}.obj") (material "{mat}"))')
(root/'LivingRoom1970s.alaya').write_text('\n'.join(lines)+'\n)\n')
print(f'{len(meshes)} material meshes; {sum(len(f) for _,f in meshes.values()):,} polygon faces')
