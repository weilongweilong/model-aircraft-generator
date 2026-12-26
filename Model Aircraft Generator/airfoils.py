"""Airfoil catalog and local Selig/Lednicer DAT reader."""
import math
from pathlib import Path
import json
import re
import bisect

NACA = '2412 2415 4412 4415 2309 0012 0015 0009 6412 0010 0018 2410 4410 3412 4418'.split()
LIBRARY = json.loads(Path(__file__).with_name('profiles.json').read_text(encoding='utf-8'))
FOILS = {**{key:'NACA '+key for key in NACA}, **{key:row[0] for key,row in LIBRARY.items()}}

def naca(code, n=32):
    """One continuous TE-upper -> LE -> TE-lower curve with a blunt TE."""
    m, p, t = int(code[0])/100, int(code[1])/10, int(code[2:])/100
    top, bot = [], []
    for i in range(n + 1):
        x = (1 - math.cos(i * math.pi/n))/2
        yt = 5*t*(.2969*math.sqrt(x)-.126*x-.3516*x*x+.2843*x**3-.1015*x**4)
        if m:
            k = m / (p**2 if x < p else (1-p)**2)
            yc = k*((2*p*x-x*x) if x < p else (1-2*p+2*p*x-x*x))
            theta = math.atan(2*k*(p-x))
        else:
            yc = theta = 0.
        dx, dz = yt*math.sin(theta), yt*math.cos(theta)
        top.append((x-dx, yc+dz))
        bot.append((x+dx, yc-dz))
    return top[::-1] + bot[1:]



def section(code, custom=None):
    if code == 'dat':
        if not custom or not custom.get('points'):
            raise ValueError('请选择本地 .dat 文件。 Select a local .dat file.')
        return custom['points']
    if code in NACA:
        return naca(code)
    return LIBRARY[code][1]


def _sample(points):
    # Work along each surface from LE to TE. Interpolate by arc length to
    # preserve the near-vertical tangent at the nose, even on sparse files.
    distances = [0.]
    for a,b in zip(points, points[1:]):
        distances.append(distances[-1]+math.dist(a,b))
    result = []
    for j in range(33):
        s = distances[-1]*(1-math.cos(j*math.pi/32))/2
        k = max(1,bisect.bisect_left(distances,s))
        f = (s-distances[k-1])/(distances[k]-distances[k-1])
        result.append(tuple(a+(b-a)*f for a,b in zip(points[k-1],points[k])))
    return result


def parse_dat(text):
    if len(text)>524288:
        raise ValueError('DAT 文件不能超过 512 KB。 DAT files must be 512 KB or smaller.')
    raw = []
    for line in text.lstrip('\ufeff').splitlines():
        words = re.split(r'[,\s]+',re.split('[#;!]',line)[0].strip())
        if len(words)<2:
            continue
        try:
            x,y = (float(w.replace('D','E').replace('d','e')) for w in words[:2])
        except ValueError:
            continue
        if not math.isfinite(x+y):
            raise ValueError('坐标中含有非有限值。 Coordinates must be finite numbers.')
        raw.append((x,y))
    if len(raw)<7 or len(raw)>12000:
        raise ValueError('请检查 DAT 坐标行数。 Check the coordinate count. Use Selig or Lednicer format.')
    a,b=raw[0]
    if a>=4 and b>=4 and a.is_integer() and b.is_integer() and a+b==len(raw)-1:
        n=int(a)
        sides=[raw[1:n+1],raw[n+1:]]
        for side in sides:
            if side[0][0]>side[-1][0]:
                side.reverse()
    else:
        le=min(range(len(raw)),key=lambda i:raw[i][0])
        sides=[raw[le::-1],raw[le:]]
    x0,y0=sides[0][0]
    chord=(sides[0][-1][0]+sides[1][-1][0])/2-x0
    if chord<=0 or math.dist(sides[0][0],sides[1][0])>.005*chord:
        raise ValueError('无法识别前缘，请检查两侧起点和坐标顺序。 Leading edge missing. Check both start points and their order.')
    clean=[]
    for side in sides:
        rows=[]
        for x,y in side:
            p=((x-x0)/chord,(y-y0)/chord)
            if rows and math.dist(rows[-1],p)<.000001:
                continue
            if abs(p[1])>.4 or p[0]>1.02 or (rows and p[0]<rows[-1][0]-.002):
                raise ValueError('坐标超出范围或顺序错误。 Check the coordinate range and point order on both surfaces.')
            rows.append(p)
        if len(rows)<4 or abs(rows[-1][0]-1)>.015:
            raise ValueError('上下翼面需各含前后缘和至少四点。 Each surface needs both edges and at least four points.')
        rows[0]=(0.,0.)
        clean.append(_sample(rows))
    upper,lower=sorted(clean,key=lambda r:sum(y for x,y in r),reverse=True)
    def height(rows,x):
        for a,b in zip(rows,rows[1:]):
            if a[0]<=x<=b[0] and b[0]>a[0]:
                return a[1]+(x-a[0])*(b[1]-a[1])/(b[0]-a[0])
        return rows[-1][1]
    thickness=[height(upper,i/100)-height(lower,i/100) for i in range(1,100)]
    if min(thickness)<-1e-5 or not .012<=max(thickness)<=.35:
        raise ValueError('翼面交叉或厚度异常，请检查 DAT。 Check the DAT file for crossing surfaces or invalid thickness.')
    # Keep a short closing line for stable solid lofting at very thin TEs.
    yc=(upper[-1][1]+lower[-1][1])/2
    half=max(.00025,(upper[-1][1]-lower[-1][1])/2)
    upper[-1]=(1.,yc+half)
    lower[-1]=(1.,yc-half)
    return [[round(x,8),round(y,8)] for x,y in upper[::-1]+lower[1:]]
