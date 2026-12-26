"""Write the meshes and the fur of Teddy.alaya beside this file: python3 examples/teddy/make.py"""
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from fur import grow, write_hair

# centre, radii. The bear sits on z = 0 and looks along -y.
BODY = [((0, 0, 1.25), (1.0, .86, 1.22)), ((0, -.08, 3.0), (.98, .88, .86)),
        ((-.78, .02, 3.70), (.36, .20, .36)), ((.78, .02, 3.70), (.36, .20, .36)),
        ((-1.10, -.42, 1.62), (.36, .62, .36)), ((1.10, -.42, 1.62), (.36, .62, .36)),
        ((-.72, -1.02, .44), (.42, .80, .42)), ((.72, -1.02, .44), (.42, .80, .42))]
PALE = [((0, -.84, 2.78), (.44, .36, .34)), ((-.72, -1.76, .47), (.31, .10, .32)), ((.72, -1.76, .47), (.31, .10, .32)),
        ((-.78, -.12, 3.70), (.23, .11, .23)), ((.78, -.12, 3.70), (.23, .11, .23))]


def ellipsoids(parts, hidden, rows=40, cols=72):
    points, faces = [], []
    for c, r in parts:
        base = len(points)
        points += [tuple(c[k]+r[k]*v for k, v in enumerate((math.sin(a)*math.cos(b), math.sin(a)*math.sin(b), math.cos(a))))
                   for a in (math.pi*(i+.02)/(rows+.04) for i in range(rows+1)) for b in (2*math.pi*j/cols for j in range(cols))]
        for i in range(rows):
            for j in range(cols):
                q = [base+i*cols+j, base+(i+1)*cols+j, base+(i+1)*cols+(j+1) % cols, base+i*cols+(j+1) % cols]
                m = [sum(points[k][x] for k in q)/4 for x in range(3)]
                # Drop what lies inside another part, so that no fur grows there.
                if any((c2, r2) != (c, r) and sum(((m[x]-c2[x])/r2[x])**2 for x in range(3)) < .97
                       for c2, r2 in hidden): continue
                faces += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
    return points, faces


if __name__ == "__main__":
    for name, parts, options in [
            ('body', BODY, dict(count=230000, length=.27, radius=.0052, curl=.030, turns=1.7, gravity=.35, clump=.55, spread=.30, seed=3)),
            ('pale', PALE, dict(count=45000, length=.12, radius=.0045, curl=.016, turns=1.4, gravity=.25, clump=.40, spread=.30, seed=5))]:
        points, faces = ellipsoids(parts, BODY+PALE)
        with (HERE/(name+'.obj')).open('w') as f:
            f.write('o '+name+'\nsm 1\n')
            f.writelines('v %.5f %.5f %.5f\n' % p for p in points)
            f.writelines('f %d %d %d\n' % tuple(i+1 for i in t) for t in faces)
        write_hair(HERE/(name+'.hair'), grow(points, faces, **options))
        print(name, len(faces), 'triangles', options['count'], 'strands')
