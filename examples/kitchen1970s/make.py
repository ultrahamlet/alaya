#!/usr/bin/env python3
"""Model an American kitchen circa 1976 and export its Alaya scene and meshes."""
import argparse
import math
import random
from pathlib import Path


# Alaya materials use linear RGB.
MATERIALS = {
    "plaster": ((.63,.49,.29),.91,0), "cream": ((.88,.77,.54),.72,0),
    "grout": ((.25,.17,.095),.94,0), "gold": ((.68,.35,.081),.59,0),
    "honey": ((.52,.24,.067),.66,0), "ochre": ((.42,.187,.055),.64,0),
    "tan": ((.68,.49,.24),.66,0), "floor_dark": ((.25,.105,.037),.7,0),
    "oak": ((.46,.225,.093),.48,0), "oak_light": ((.56,.31,.151),.48,0),
    "oak_dark": ((.312,.132,.047),.49,0), "grain": ((.39,.181,.067),.52,0),
    "edge": ((.234,.104,.039),.57,0), "laminate": ((.74,.57,.32),.46,0),
    "avocado": ((.225,.295,.069),.31,0), "avocado_trim": ((.105,.142,.029),.38,0),
    "dark": ((.028,.020,.014),.49,0), "glass": ((.044,.038,.027),.18,0),
    "chrome": ((.79,.76,.68),.23,1), "steel": ((.51,.53,.50),.36,1),
    "bronze": ((.63,.32,.093),.32,1), "brown": ((.23,.069,.025),.55,0),
    "rust": ((.63,.138,.033),.67,0), "orange": ((.83,.22,.033),.54,0),
    "butter": ((.89,.58,.11),.58,0), "ivory": ((.88,.80,.61),.45,0),
    "cloth": ((.75,.49,.22),.94,0), "paper": ((.79,.64,.40),.86,0),
    "plant": ((.085,.204,.038),.74,0), "leaf": ((.21,.38,.066),.73,0),
    "outdoor": ((.36,.52,.19),.92,0),
}
meshes = {name: ([], []) for name in MATERIALS}
rng = random.Random(1976)

def add(mat, verts, faces):
    vs, fs = meshes[mat]
    base = len(vs)
    vs.extend(verts)
    fs.extend([[base + i for i in f] for f in faces])


def box(mat, x0, x1, y0, y1, z0, z1):
    v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
    add(mat, v, [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4),
                 (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)])


def rounded(mat, x0, x1, y0, y1, z0, z1, r, n=8):
    """Box with rounded edges: a sphere whose octants are pushed to the corners."""
    centre = ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2)
    half = ((x1-x0)/2-r, (y1-y0)/2-r, (z1-z0)/2-r)
    lat = [(math.pi/2*i/n, -1) for i in range(-n, 1)] + [(math.pi/2*i/n, 1) for i in range(n+1)]
    lon = [(math.pi/2*(q+i/n), q) for q in range(4) for i in range(n+1)]
    signs = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    verts = []
    for a, sz in lat:
        for b, q in lon:
            sx, sy = signs[q]
            verts.append((centre[0]+sx*half[0]+r*math.cos(a)*math.cos(b),
                          centre[1]+sy*half[1]+r*math.cos(a)*math.sin(b),
                          centre[2]+sz*half[2]+r*math.sin(a)))
    w, h = len(lon), len(lat)
    faces = [(j*w+i, j*w+(i+1) % w, (j+1)*w+(i+1) % w, (j+1)*w+i)
             for j in range(h-1) for i in range(w)]
    faces += [tuple(range(w-1, -1, -1)), tuple(range((h-1)*w, h*w))]
    add(mat, verts, faces)


def tube(mat, a, b, r, r2=None, n=24, caps=True):
    """Cylinder or cone frustum from point a to point b."""
    r2 = r if r2 is None else r2
    d = [b[i]-a[i] for i in range(3)]
    length = math.sqrt(sum(x*x for x in d))
    d = [x/length for x in d]
    t = (0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0)
    u = [d[1]*t[2]-d[2]*t[1], d[2]*t[0]-d[0]*t[2], d[0]*t[1]-d[1]*t[0]]
    m = math.sqrt(sum(x*x for x in u))
    u = [x/m for x in u]
    v = [d[1]*u[2]-d[2]*u[1], d[2]*u[0]-d[0]*u[2], d[0]*u[1]-d[1]*u[0]]
    verts = []
    for p, radius in ((a, r), (b, r2)):
        for i in range(n):
            c, s = math.cos(2*math.pi*i/n), math.sin(2*math.pi*i/n)
            verts.append(tuple(p[k]+radius*(c*u[k]+s*v[k]) for k in range(3)))
    add(mat, verts, [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)])
    if caps:
        add(mat, verts[:n], [tuple(range(n-1, -1, -1))])
        add(mat, verts[n:], [tuple(range(n))])


def ball(mat, c, rx, ry=None, rz=None):
    ry, rz = ry or rx, rz or rx
    n, m = 28, 16
    verts = [(c[0]+rx*math.sin(math.pi*j/m)*math.cos(2*math.pi*i/n),
              c[1]+ry*math.sin(math.pi*j/m)*math.sin(2*math.pi*i/n),
              c[2]-rz*math.cos(math.pi*j/m)) for j in range(1, m) for i in range(n)]
    verts += [(c[0], c[1], c[2]-rz), (c[0], c[1], c[2]+rz)]
    faces = [(j*n+i, j*n+(i+1) % n, (j+1)*n+(i+1) % n, (j+1)*n+i)
             for j in range(m-2) for i in range(n)]
    faces += [((m-1)*n, (i+1) % n, i) for i in range(n)]
    faces += [((m-1)*n+1, (m-2)*n+i, (m-2)*n+(i+1) % n) for i in range(n)]
    add(mat, verts, faces)


def path(mat, points, r):
    for a, b in zip(points, points[1:]):
        tube(mat, a, b, r, n=14, caps=False)
    for p in points:
        ball(mat, p, r)


def panel(mat, x0, x1, z0, z1, y):
    box("edge", x0, x1, y-.03, y+.015, z0, z1)
    box("oak_light", x0+.006, x1-.006, y-.042, y-.028, z0+.007, z1-.007)
    box("oak_dark", x0+.034, x1-.034, y-.044, y-.03, z0+.037, z1-.037)
    box(mat, x0+.043, x1-.043, y-.049, y-.033, z0+.048, z1-.048)
    for _ in range(13):
        x=rng.uniform(x0+.05, x1-.05)
        z=rng.uniform(z0+.052, z1-.08)
        end=min(z1-.05,z+rng.uniform(.025,.245))
        w=rng.uniform(.0005,.0022)
        bend=rng.uniform(-.009,.009)
        y0=y-.0493
        add("grain", [(x,y0,z),(x+w,y0,z),(x+w+bend,y0,(z+end)/2),
                      (x+bend,y0,end),(x+bend-w/2,y0,(z+end)/2)],[(0,1,2,3,4)])


def pull(x,y,z, half=.055):
    tube("bronze",(x-half,y,z),(x+half,y,z),.011,n=12)
    for dx in (-half,half):
        tube("bronze",(x+dx,y,z),(x+dx,y+.044,z),.009,n=12)


def disc(mat,x,y,z0,z1,r,n=36):
    tube(mat,(x,y,z0),(x,y,z1),r,n=n)


def flower(x,y,z,r):
    for i in range(5):
        a=i*math.tau/5
        ball("rust",(x+r*.66*math.cos(a),y,z+r*.66*math.sin(a)),r*.48,.002,r*.48)
    ball("butter",(x,y-.003,z),r*.36,.002,r*.36)


# Room shell with a clear opening for the window and warm patterned vinyl.
left,right=-2.6,2.6
wx0,wx1=-.94,.71
wz0,wz1=1.19,2.28
box("cream",left,right,-5,.15,2.74,2.84)
box("plaster",left-.12,left,-5,0,0,2.74)
box("plaster",right,right+.12,-5,0,0,2.74)
for x0,x1,z0,z1 in [(left,wx0,0,2.74),(wx1,right,0,2.74),
                    (wx0,wx1,0,wz0),(wx0,wx1,wz1,2.74)]:
    box("paper",x0,x1,0,.12,z0,z1)
box("grout",left,right,-5,.05,-.075,0)
size=.34
for i in range(16):
    for j in range(15):
        x,y=left+i*size,-5+j*size
        if x>=right or y>=0:
            continue
        a,b=min(x+size-.003,right),min(y+size-.003,0)
        box(rng.choice(("honey","ochre","gold","tan")),x+.002,a,y+.002,b,0,.009)
        if i<15 and j<14:
            cx,cy=x+size/2,y+size/2
            for k in range(4):
                t=k*math.pi/2
                add("floor_dark",[(cx+math.cos(t+s)*r,cy+math.sin(t+s)*r,.0095)
                                 for s,r in ((0,.125),(.46,.055),(math.pi,.012),(-.46,.055))],
                    [(0,1,2,3)])
            disc("tan",cx,cy,.009,.010,.022,12)
for x in (left+.015,right-.015):
    box("edge",x-.015,x+.015,-4.8,0,.013,.104)

# Framed botanical prints on the breakfast wall.
for cy,cz in ((-1.33,1.67),(-1.71,1.65)):
    box("oak_dark",left+.008,left+.048,cy-.162,cy+.162,cz-.237,cz+.237)
    box("oak_light",left+.041,left+.051,cy-.149,cy+.149,cz-.224,cz+.224)
    box("ivory",left+.052,left+.054,cy-.122,cy+.122,cz-.193,cz+.193)
    tube("plant",(left+.057,cy-.044,cz-.123),(left+.057,cy+.028,cz+.11),.004,n=8)
    for j in range(6):
        side=(-1)**j
        ball("leaf",(left+.058,cy-.04+.016*j+side*.037,cz-.092+.034*j),.003,.036,.015)
    for j in range(5):
        a=j*math.tau/5
        ball("rust",(left+.062,cy+.028+.031*math.cos(a),cz+.11+.031*math.sin(a)),
             .005,.024,.025)
    ball("butter",(left+.065,cy+.028,cz+.11),.005,.017,.017)

# Sash and a pleated cafe valance with hand-placed flower motifs.
for x in (wx0,(wx0+wx1)/2,wx1):
    box("oak_light",x-.029,x+.029,-.047,.076,wz0,wz1)
for z in (wz0,1.69,wz1):
    box("oak_light",wx0-.03,wx1+.03,-.046,.076,z-.026,z+.026)
box("ivory",wx0-.08,wx1+.08,-.162,.04,wz0-.035,wz0-.005)
tube("bronze",(wx0-.11,-.13,2.36),(wx1+.11,-.13,2.36),.015)
for i in range(24):
    x=wx0-.08+i*.077
    y=-.12-.024*math.sin(i*1.4)
    tube("cloth",(x,y,2.12),(x,y,2.35),.044,.043,n=12)
    if i%2==0:
        flower(x,y-.041,2.18+.065*(i%3),.028)
for i in range(9):
    x=wx0-.08+i*.053
    y=-.11-.019*math.cos(i*1.7)
    z=1.31+.022*i
    tube("cloth",(x,y,z),(x,y,1.70),.036,.037,n=12)
    if i%2==0:
        flower(x,y-.035,z+.12,.025)
for i in range(8):
    x=wx1+.04-i*.054
    y=-.11-.019*math.cos(i*1.7)
    z=1.30+.023*i
    tube("cloth",(x,y,z),(x,y,1.70),.036,.037,n=12)
    if i%2==0:
        flower(x,y-.035,z+.12,.025)
for i in range(43):
    x=rng.uniform(-5,5)
    y=rng.uniform(2.3,6.7)
    z=rng.uniform(.04,.84)
    ball(rng.choice(("outdoor","leaf","plant")),(x,y,z),rng.uniform(.24,.8),
         rng.uniform(.25,.77),rng.uniform(.25,.74))
for x,y,z,r in ((-2.0,7,2.25,1.11),(-.25,8.5,2.47,.94),(1.5,8,2.54,1.05)):
    tube("oak_dark",(x,y,0),(x+.08,y,z),.084,.035,n=13)
    for i in range(9):
        ball(rng.choice(("plant","leaf","outdoor")),
             (x+rng.uniform(-.69,.69),y+rng.uniform(-.75,.75),z+rng.uniform(-.54,.54)),
             r*rng.uniform(.32,.68),r*.55,r*.58)
box("oak_light",-4,4,2.35,2.42,.07,.69)
for x in [-3.8+i*.22 for i in range(36)]:
    box("cream",x,x+.021,2.31,2.36,.13,.77)


def cabinets(a,b,count,z0,z1,depth,base=False):
    box("oak_dark",a,b,-depth,0,z0,z1)
    width=(b-a)/count
    for i in range(count):
        x=a+i*width+.012
        end=x+width-.024
        y=-depth
        mid=(x+end)/2
        if base:
            panel("oak",x,end,z0+.02,z1-.195,y)
            panel("oak_light",x,end,z1-.177,z1-.015,y)
            pull(mid,y-.072,z1-.09)
            pull(mid,y-.072,z1-.255)
        else:
            panel("oak",x,end,z0+.012,z1-.012,y)
            pull(mid,y-.076,z0+.115)
    if base:
        box("edge",a,b,-depth+.083,0,.012,z0)
    else:
        box("oak_light",a-.018,b+.018,-depth-.065,0,z1,z1+.03)


cabinets(-1.41,.86,4,.10,.875,.61,True)
cabinets(1.75,2.59,2,.10,.875,.61,True)
cabinets(-2.52,-1.48,2,1.97,2.51,.43)
cabinets(1.76,2.59,2,1.51,2.51,.38)
cabinets(.77,1.73,2,1.98,2.51,.35)

# Laminate counter, and a real recessed double basin under the window.
for x0,x1,y0,y1 in [(-1.436,-.564,-.672,0),(.36,.872,-.672,0),
                     (-.565,.36,-.672,-.516),(-.565,.36,-.105,0),
                     (1.736,2.594,-.672,0)]:
    box("edge",x0,x1,y0,y1,.869,.894)
    box("laminate",x0,x1,y0,y1,.894,.928)
# Basin is enclosed within the upper counter cavity. Omit the backing at the bowl area.
for a,b in ((-.562,-.113),(-.100,.357)):
    box("steel",a,b,-.521,-.50,.923,.946)
    box("steel",a,b,-.12,-.103,.923,.946)
    for x in (a,b-.015):
        box("steel",x,x+.015,-.504,-.118,.874,.943)
    box("steel",a+.015,b-.015,-.50,-.12,.873,.881)
    disc("dark",(a+b)/2,-.31,.881,.884,.025)
path("chrome",[(-.13,-.078,.93),(-.13,-.078,1.13),(-.13,-.12,1.178),
               (-.13,-.202,1.178),(-.13,-.255,1.142)],.014)
for x in (-.275,.02):
    tube("chrome",(x,-.074,.929),(x,-.074,.974),.021)
    ball("ivory",(x,-.074,.987),.025)
for i in range(20):
    x=-1.41+i*.193
    if .87<x<1.70:
        continue
    for j in range(3):
        z=.946+j*.123
        box(("ivory","tan","cream")[(i+2*j)%3],x,min(x+.189,2.595),-.019,-.005,z,z+.119)
        if (i+j*3)%5==1:
            flower(x+.091,-.023,z+.055,.022)


# Squared-off avocado appliances, black gaskets, oven glazing and exposed coils.
rounded("avocado_trim",-2.47,-1.49,-.72,-.064,.093,1.932,.037,4)
box("dark",-2.39,-1.57,-.66,-.095,.012,.11)
for z0,z1 in ((.128,1.39),(1.409,1.921)):
    rounded("avocado",-2.466,-1.497,-.786,-.687,z0,z1,.035,4)
    box("avocado_trim",-2.445,-2.424,-.792,-.773,z0+.032,z1-.028)
    tube("chrome",(-1.63,-.833,z1-.27),(-1.63,-.833,z1-.073),.016,n=18)
    for z in (z1-.265,z1-.075):
        tube("chrome",(-1.63,-.833,z),(-1.63,-.779,z),.012,n=18)
box("chrome",-2.33,-2.13,-.79,-.784,1.78,1.805)

rounded("avocado",.928,1.701,-.704,-.024,.054,.91,.025,4)
box("dark",.94,1.69,-.635,-.05,.013,.083)
rounded("avocado",.93,1.7,-.146,-.011,.893,1.198,.023,4)
box("dark",.956,1.672,-.159,-.143,.993,1.16)
for x in (1.006,1.098,1.514,1.606):
    tube("chrome",(x,-.157,1.074),(x,-.174,1.074),.027,n=20)
    tube("dark",(x,-.175,1.074),(x,-.194,1.074),.023,n=20)
    box("ivory",x-.002,x+.003,-.197,-.194,1.077,1.09)
box("butter",1.228,1.423,-.166,-.158,1.055,1.106)
box("dark",1.264,1.387,-.168,-.166,1.066,1.095)
for x in (1.083,1.531):
    for y in (-.502,-.282):
        disc("chrome",x,y,.908,.915,.093)
        disc("dark",x,y,.915,.922,.082)
        for r in (.027,.051,.074):
            p=[(x+r*math.cos(k*math.tau/29),y+r*math.sin(k*math.tau/29),.927)
               for k in range(30)]
            for a,b in zip(p,p[1:]):
                tube("steel",a,b,.0045,n=6,caps=False)
rounded("avocado",.952,1.673,-.737,-.684,.169,.834,.018,3)
rounded("dark",1.023,1.602,-.748,-.729,.315,.658,.008,3)
rounded("glass",1.059,1.565,-.754,-.743,.35,.615,.004,3)
pull(1.311,-.789,.735,.272)
pull(1.31,-.752,.138,.24)
rounded("avocado_trim",.883,1.734,-.527,-.02,1.61,1.771,.038,4)
box("bronze",.91,1.707,-.516,-.497,1.655,1.672)
box("dark",1.36,1.65,-.529,-.515,1.67,1.711)
for i in range(9):
    x=1.377+.028*i
    box("steel",x,x+.009,-.533,-.527,1.675,1.705)

# Kettle, canisters, cutting board, mixer, sink-side soaps and potted herbs.
ball("orange",(1.083,-.50,1.014),.113,.108,.094)
disc("chrome",1.083,-.50,1.094,1.117,.053)
ball("dark",(1.083,-.50,1.129),.019)
tube("orange",(1.16,-.50,1.021),(1.267,-.49,1.087),.029,.016)
path("dark",[(.998,-.49,1.085),(1.009,-.49,1.181),(1.042,-.49,1.214),
             (1.125,-.49,1.214),(1.158,-.49,1.182),(1.165,-.49,1.081)],.013)
rounded("butter",-1.31,-.94,-.464,-.174,.929,1.061,.04,4)
box("chrome",-1.253,-.997,-.474,-.451,1.003,1.019)
for x,h,m in ((1.895,.229,"butter"),(2.09,.193,"orange"),(2.278,.163,"avocado")):
    disc(m,x,-.204,.928,.928+h,.082)
    disc("oak_dark",x,-.204,.928+h,.946+h,.088)
    ball("oak_light",(x,-.204,.951+h),.022)
    flower(x,-.289,1.02,.031)
rounded("oak",.46,.81,-.461,-.163,.93,.955,.008,3)
tube("butter",(.49,-.235,.953),(.49,-.235,1.135),.043,.032)
tube("ivory",(.49,-.235,1.135),(.49,-.235,1.173),.021)
tube("rust",(.327,-.085,1.187),(.327,-.085,1.292),.053,.07)
for i in range(13):
    a=rng.uniform(0,math.tau)
    d=rng.uniform(.025,.104)
    z=rng.uniform(1.33,1.52)
    x=.327+d*math.cos(a)
    y=-.085+d*math.sin(a)
    tube("plant",(.327,-.085,1.28),(x,y,z),.0037,n=8)
    ball("leaf" if i%3 else "plant",(x,y,z),.031,.020,.014)
# Rotary wall phone and spring cord.
rounded("butter",-1.35,-1.126,-.1,-.013,1.24,1.54,.031,4)
tube("brown",(-1.238,-.103,1.33),(-1.238,-.119,1.33),.057)
tube("ivory",(-1.238,-.119,1.33),(-1.238,-.124,1.33),.042)
for i in range(10):
    a=i*.55
    x=-1.238+.034*math.cos(a)
    z=1.33+.034*math.sin(a)
    tube("dark",(x,-.124,z),(x,-.128,z),.006,n=10)
path("butter",[(-1.329,-.14,1.50),(-1.30,-.15,1.526),
               (-1.181,-.15,1.526),(-1.148,-.139,1.50)],.024)
p=[(-1.313+.017*math.cos(i*.63)+.064*(i/125)**2,
    -.095+.015*math.sin(i*.63),1.49-.334*i/125) for i in range(126)]
for a,b in zip(p,p[1:]):
    tube("brown",a,b,.0047,n=6,caps=False)

# Breakfast nook with a rounded pedestal table and spindle-backed vinyl chairs.
tx,ty=-.89,-2.12
disc("oak_dark",tx,ty,.024,.083,.33)
tube("oak", (tx,ty,.078),(tx,ty,.716),.095,.117)
disc("oak_dark",tx,ty,.704,.755,.603,64)
disc("laminate",tx,ty,.750,.771,.589,64)
disc("tan",tx,ty,.770,.772,.563,64)

def chair(cx,cy,angle):
    c,s=math.cos(math.radians(angle)),math.sin(math.radians(angle))
    def at(f,side,z):
        return cx+c*f-s*side,cy+s*f+c*side,z
    disc("oak_dark",cx,cy,.421,.462,.231)
    tube("rust",(cx,cy,.457),(cx,cy,.515),.225,.213,n=42)
    ball("rust",(cx,cy,.501),.212,.212,.023)
    for f in (-.156,.156):
        for side in (-.151,.151):
            tube("oak_dark",at(f*1.24,side*1.22,.011),at(f,side,.447),.018,.027)
    for side in (-.18,.18):
        tube("oak",at(.14,side,.448),at(.25,side,.94),.023,.028)
    for side in (-.122,-.061,0,.061,.122):
        tube("oak_light",at(.17,side,.50),at(.232,side,.902+.038*(1-abs(side)/.122)),.013,.02)
    top=[at(.25,k*.045,.94+.052*(1-(abs(k)/4)**2)) for k in range(-4,5)]
    path("oak_dark",top,.025)

chair(-1.69,-2.13,186)
chair(-.15,-1.83,30)
# Fruit and stoneware. The woven placemats are concentric mesh bands.
for x,y,col in ((-1.22,-2.31,"rust"),(-.54,-2.23,"honey")):
    disc(col,x,y,.772,.778,.148)
    disc("ivory",x,y,.778,.787,.098)
    disc("oak_dark",x,y,.785,.789,.065)
    disc("butter",x,y,.788,.806,.039)
    tube("butter",(x,y,.793),(x,y,.873),.036,.050,caps=False)
    disc("brown",x,y,.857,.86,.047)
    path("butter",[(x+.04,y,.85),(x+.073,y,.855),(x+.083,y,.834),
                   (x+.069,y,.814),(x+.04,y,.821)],.008)
disc("ivory",tx,ty+.10,.771,.791,.081)
tube("ivory",(tx,ty+.10,.788),(tx,ty+.10,.906),.076,.17,caps=False)
for i in range(9):
    a=i*2.399
    r=.037+i*.011
    ball(("orange","butter","rust")[i%3],(tx+r*math.cos(a),ty+.10+r*math.sin(a),
                                         .895+(.028 if i<4 else 0)),.047)
path("butter",[(tx-.13,ty+.11,.932),(tx-.08,ty+.04,.983),(tx+.003,ty+.008,1.008),
               (tx+.102,ty+.031,.988)],.023)

# Amber swag lamp and the kitchen's wall clock.
tube("brown",(tx,ty,2.15),(tx,ty,2.74),.009)
tube("bronze",(tx,ty,2.157),(tx,ty,2.053),.058,.114,n=36)
tube("gold",(tx,ty,2.067),(tx,ty,1.874),.111,.257,n=56,caps=False)
tube("bronze",(tx,ty,1.881),(tx,ty,1.863),.252,.263,n=56,caps=False)
ball("ivory",(tx,ty,1.944),.037)
cx,cz=-.09,2.519
tube("oak_dark",(cx,.006,cz),(cx,-.058,cz),.138,n=48)
tube("ivory",(cx,-.059,cz),(cx,-.065,cz),.118,n=48)
for i in range(12):
    a=i*math.tau/12
    end=(cx+.106*math.cos(a),-.071,cz+.106*math.sin(a))
    tube("dark",(cx+.094*math.cos(a),-.071,cz+.094*math.sin(a)),end,.0029,n=8)
tube("dark",(cx,-.071,cz),(cx+.057,-.071,cz+.032),.005,n=8)
tube("dark",(cx,-.072,cz),(cx-.048,-.072,cz+.075),.003,n=8)
tube("orange",(cx,-.072,cz),(cx-.072,-.072,cz-.048),.0017,n=8)
disc("oak_dark",2.20,-.202,.928,.940,.074)

# Small ceramic backsplash accents and an oven towel.
for i in range(7):
    x=1.1+i*.044
    y=-.804-.007*math.cos(i*1.6)
    box(("paper","cloth","rust","cloth")[(i+1)%4],x,x+.044,y,y+.013,.493+.004*(i%3),.736)
    for z in (.52,.534,.55):
        box("rust",x,x+.044,y-.002,y+.001,z,z+.0045)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=Path(__file__).resolve().parent/"scene")
    parser.add_argument("--height",type=int,default=720)
    parser.add_argument("--spp",type=int,default=64)
    parser.add_argument("--depth",type=int,default=6)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    lines=[
        "(scene (version 0.2)",
        "  (camera (from 1.69 -4.96 1.59) (at -0.18 -0.57 1.19) (up 0 0 1) (fov 39))",
        f"  (render (height {args.height}) (spp {args.spp}) (depth {args.depth}) (aspect 1.77777778))",
        '  (light "Afternoon sun" (direction -.36 -1 -.75) (color 1 .86 .66) (intensity 3.1))',
        '  (light "Dining pendant" (position -.89 -2.12 1.853) (color 1 .74 .44) (intensity 1.35))',
        '  (light "Doorway daylight" (position 1.39 -4.84 2.18) (color .91 .95 1) (intensity 3.9))',
        '  (light "Window skylight" (position -.48 .45 2.08) (color .82 .91 1) (intensity 2.7))',
    ]
    for name,(rgb,rough,metal) in MATERIALS.items():
        vs,fs=meshes[name]
        if not fs:
            continue
        color=" ".join(map(str,rgb))
        lines.append(f'  (material "{name}" (color {color}) (roughness {rough}) (metallic {metal}))')
        with (args.out/f"{name}.obj").open("w") as out:
            out.writelines("v %.5f %.5f %.5f\n" % v for v in vs)
            out.writelines("f "+" ".join(str(i+1) for i in f)+"\n" for f in fs)
        lines.append(f'  (object "mesh_{name}" (mesh "{name}.obj") (material "{name}"))')
    (args.out/"Kitchen1976.alaya").write_text("\n".join(lines)+")\n")


if __name__=="__main__":
    main()
