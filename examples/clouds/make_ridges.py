"""Regenerate the cloud demo's terrain meshes and cloud formation."""
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def ridge_height(x, center, width, peak):
    distance = (x-center)/width
    return peak*math.exp(-distance*distance) + 1.3*math.sin(.29*x) + .55*math.cos(.94*x)


def ridge(name, y, center, width, peak, extent, depth):
    columns, rows = 160, 20
    bands = [[] for _ in range(3)]
    vertices = []
    for j in range(rows+1):
        t = j/rows
        for i in range(columns+1):
            x = extent*(2*i/columns-1)
            crest = ridge_height(x,center,width,peak)
            z = crest*(.27 + .73*math.sin(math.pi*t*.84)) - 5.5*(1-t)**2
            z += .66*math.sin(x*.45+j*.55)+.24*math.cos(x*1.5-j*.86)
            yy = y + depth*t + .16*math.sin(x*.27)
            vertices.append((x,yy,z))
    for j in range(rows):
        for i in range(columns):
            a = j*(columns+1)+i+1
            b = a+columns+1
            x = extent*(2*i/columns-1)
            stripes = math.sin(.16*x+j*.24) + .52*math.cos(.67*x-j*.32)
            band = 0 if stripes<-.38 else 2 if stripes>.55 else 1
            bands[band].extend([(a,a+1,b+1),(a,b+1,b)])
    for band,faces in enumerate(bands):
        used = sorted({i for face in faces for i in face})
        remap = {index:i+1 for i,index in enumerate(used)}
        with (ROOT/f"{name}{band}.obj").open("w") as out:
            for index in used:
                print("v " + " ".join(f"{v:.5f}" for v in vertices[index-1]),file=out)
            for face in faces:
                print("f " + " ".join(str(remap[i]) for i in face),file=out)


ridge('far',92,-18,28,13,128,52)
ridge('middle',49,23,18,10,95,43)
ridge('near',18,-21,16,7,58,37)
ridge('front',3,17,10,6.8,53,22)

rng=random.Random(23)
lobes=[]


def lobe(x,y,z,a,b,c):
    lobes.append(dict(center=[round(v,3) for v in (x,y,z)],
                      radius=[round(v,3) for v in (a,b,c)]))


# Wind-stretched base, a tall central turret, and smaller cells in the distance.
for i in range(12):
    x=-30+4.0*i
    lobe(x,43+rng.uniform(-3,6),13.9+rng.uniform(-1.3,1.6),
         rng.uniform(4.1,6.6),rng.uniform(4.8,8.2),rng.uniform(1.7,3.3))
for x,y,z,a,b,c in [
    (-18,44,17.0,7.0,6.0,5.1),(-13,47,20.1,6.5,6.6,6.1),
    (-9,48,23.6,6.9,5.9,7.6),(-6,49,26.5,6.0,5.4,6.5),
    (-2,48,22.2,5.8,6.8,6.2),(3,49,19.9,6.1,6.0,5.2),
    (8,50,17.8,6.5,5.1,4.8),(-2,43,16.1,7.1,5.3,4.5),
    (-17,40,14.2,7.3,5.2,3.8),(-25,48,17.5,6.9,6.2,4.2),
    (15,65,12.7,6.5,6.1,3.2),(23,67,14.6,6.2,6.6,4.6),
    (29,73,16.8,8.1,6.4,4.2),(36,73,14.8,7.9,6.3,3.2),
    (40,75,12.8,6.5,5.2,2.2),(-38,70,11.5,7.7,4.4,2.1),
]:
    lobe(x,y,z,a,b,c)
for i in range(22):
    parent=lobes[12+i%10]
    x,y,z=parent['center']
    a,b,c=parent['radius']
    lobe(x+rng.uniform(-.68,.68)*a,y+rng.uniform(-.68,.68)*b,z+rng.uniform(-.38,.84)*c,
         a*rng.uniform(.31,.59),b*rng.uniform(.25,.58),c*rng.uniform(.34,.52))
for i in range(9):
    x=-43+5.3*i
    lobe(x,65+rng.uniform(-3,3),8.9+rng.uniform(-.55,.6),
         rng.uniform(4.3,7.2),rng.uniform(2.9,5.4),rng.uniform(.65,1.4))

cloud = {'seed':23, 'bounds':{'min':[-55,28,6], 'max':[56,83,37]},
         'sun':[.38,1,.105], 'lobes':lobes}
(ROOT/'EveningRidges.json').write_text(json.dumps(cloud,indent=2)+'\n')

base = [
    ('far',(.22,.24,.32)), ('middle',(.17,.20,.28)),
    ('near',(.15,.19,.22)), ('front',(.17,.17,.16)),
]
lines=['(scene (version 0.3)',
       ' (camera (from 0 -13 5.5) (at 0 43 11.9) (up 0 0 1) (fov 38))',
       ' (render (height 630) (spp 4) (depth 0))',
       ' (light "sunset" (direction -.38 -1 -.105) (color 1 .57 .27) (intensity 2.2))',
       ' (light "skyfill" (direction .4 .65 -1) (color .36 .51 .85) (intensity 1.12))']
for name,color in base:
    for band,factor in enumerate((.80,1,1.13)):
        suffix=f'{name}{band}'
        rgb=' '.join(f'{v*factor:.4f}' for v in color)
        lines.append(f' (material "mat_{suffix}" (color {rgb}) (roughness .92) (metallic 0))')
        lines.append(f' (object "{suffix}" (mesh "{suffix}.obj") (material "mat_{suffix}"))')
(ROOT/'EveningRidges.alaya').write_text('\n'.join(lines)+'\n)\n')
