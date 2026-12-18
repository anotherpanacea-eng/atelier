"""Octavia | The air between floors. Original procedural study, seed 1.
Blender was used to author the scene for a prospective enhanced division.
Coordinates in paper pixels, y down. All geometry is regenerated at each run.
"""
import math
from math import sin, cos, pi, hypot
from pathlib import Path
import random, argparse, json, hashlib, zlib
import numpy as np
from scipy.ndimage import gaussian_filter as blur, map_coordinates as sample, zoom

W,H = 1600,2560
shape = H,W

def lerp(a,b,t):
    return a + (b-a)*t

def noise(r, sy, sx=None):
    sy,sx = round(H/sy),round(W/(sx or sy))
    return zoom(r.standard_normal((sy,sx),dtype=np.float32),(H/sy,W/sx),order=1)

def plan(r):
    # Eye level across the gorge, light from the open sky at midday.
    # Near split column on left, net in middle distance, far spurs lost in vapour.
    global faces,house_sites,thread
    faces=[
       [(-90,120),(8,168),(85,205),(103,246),(183,265),(207,435),(248,507),
        (294,492),(321,526),(319,564),(357,616),(338,665),(297,696),(302,753),
        (252,927),(235,982),(200,1103),(161,1158),(173,1235),(121,1372),(67,1570),(-70,1710)],
       [(1670,-140),(1556,-42),(1531,95),(1484,141),(1440,263),(1438,309),
        (1383,395),(1348,406),(1320,478),(1264,520),(1284,569),(1332,606),
        (1326,670),(1404,810),(1384,882),(1450,1009),(1454,1115),(1493,1184),
        (1514,1325),(1470,1421),(1476,1533),(1540,1670),(1650,1847)]]
    house_sites=[(503,32,39,16),(583,43,53,28),(629,29,35,21),
      (696,58,69,34),(751,31,46,23),(819,41,51,16),(858,27,32,22),
      (956,63,61,31),(1010,38,45,16),(1080,31,39,24),(1154,28,29,16)]
    thread=r.uniform(-3,3)

def line(p,w=1.6,a=.64,j=.38,step=6,tail=.35,skip=0):
    # Split nib, pressure variation. Each short ribbon is a strip of quads.
    pts=[]
    for (x,y),(u,v) in zip(p,p[1:]):
        n=max(1,math.ceil(hypot(u-x,v-y)/step))
        pts += [(lerp(x,u,i/n),lerp(y,v,i/n)) for i in range(n)]
    pts.append(p[-1])
    off=0
    strip=[]
    for i,(x,y) in enumerate(pts):
        X,Y=pts[min(i+1,len(pts)-1)]
        u,v=pts[max(0,i-1)]
        q=max(.001,hypot(X-u,Y-v))
        nx,ny=(v-Y)/q,(X-u)/q
        off=.46*off+R.gauss(0,j)
        d=.5*w*R.uniform(.72,1.23)*lerp(tail,1,abs(sin(pi*i/(len(pts)-1)))**.45)
        strip.append(((x+nx*(off+d),y+ny*(off+d)),(x+nx*(off-d),y+ny*(off-d))))
        if skip and R.random()<skip:
            if len(strip)>1: ribbon(strip,a)
            strip=[]
    if len(strip)>1: ribbon(strip,a)

def speck(x,y,w,h,a=.73):
    poly([(x+cos(t)*w*R.uniform(.69,1.2),y+sin(t)*h*R.uniform(.65,1.18)) for t in (i*pi/4 for i in range(8))],a)

def split(p,rough=.13,limit=6):
    def subdiv(x,y,u,v):
        l=hypot(x-u,y-v)
        if l<=limit: return [(x,y)]
        f=R.uniform(.37,.63)
        d=R.gauss(0,rough*.56)
        a,b=lerp(x,u,f)+(v-y)*d,lerp(y,v,f)-(u-x)*d
        return subdiv(x,y,a,b)+subdiv(a,b,u,v)
    z=[]
    for s,t in zip(p,p[1:]): z+=subdiv(*s,*t)
    return z+[p[-1]]

def wash():
    # Dilute distant ledges. The openings are reserved paper.
    ridges=[
     [(-40,-60),(104,14),(169,104),(219,107),(274,206),(274,275),(336,339),(376,514),(421,654),(386,814),(381,1010),(82,1440),(-80,1600)],
     [(1710,22),(1408,54),(1339,129),(1287,154),(1236,342),(1165,416),(1145,566),(1160,661),(1230,756),(1503,1204),(1690,1310)],
     [(-70,654),(223,887),(337,1154),(327,1253),(370,1328),(324,1488),(266,1692),(221,1988),(-70,2207)],
     [(1680,874),(1522,985),(1370,1181),(1355,1311),(1294,1365),(1222,1600),(1254,1760),(1625,2090)],
     [(-100,1755),(141,1885),(201,1972),(362,2089),(437,2203),(599,2316),(784,2352),(884,2460),(1091,2630),(-70,2630)],
     [(1660,1960),(1490,1936),(1247,2169),(1076,2230),(1004,2325),(872,2360),(559,2610),(1670,2630)]]
    for k,p in enumerate(ridges):
        for i in range(4):
            poly(split([(x+R.gauss(0,14),y+R.gauss(0,23)) for x,y in p],.22,11),[.026,.018,.02,.017,.015,.019][k])
    for x,y,l in [(492,1375,670),(1140,1593,932),(302,1697,460),(933,2251,650)]:
        for i in range(8):
            u=x+R.gauss(0,72)
            v=y+R.gauss(0,17)
            length=l*R.uniform(.4,1)
            line([(u-length/2,v+21),(u-50,v),(u+length/2,v-66)],R.uniform(10,55),.018,4,38,.03)

def crag(x,y,w,h,slant,a):
    # Broad corner planted first, dragged down into a comb of loose hairs.
    v=R.uniform(-.29,.16)*w
    p=[(x,y),(x+w*.7,y+v),(x+w,y+v+h*.086),
       (x+w*.83+slant*.49,y+.44*h),(x+w*.51+slant,y+h),
       (x+w*.28+slant*.67,y+h*.62),(x+slant*.28,y+h*.34),(x,y)]
    poly(split(p,.158,5),a)
    edge=R.choice([0,1])
    if R.random()<.8:
        c=x+edge*w
        for i in range(R.randint(2,8)):
            b=c+R.gauss(0,.095*w)
            t=R.uniform(.24,1.34)
            e=y+v*edge+R.gauss(0,7)
            line([(b,e),(b+slant*.26+(0.5-edge)*w*.18,e+h*.24),
               (b+(slant+(0.5-edge)*w*.82)*t,e+h*t)],R.uniform(.8,5),a*R.uniform(.55,1.55),1.2,11,.1,.08)
    if R.random()<.47:
        line(split(p[:3],.12),R.uniform(1.1,5.6),a*1.35,.91)

def ink():
    for n,f in enumerate(faces):
        for i in range(3):
            poly(split([(x+R.gauss(0,6+i*4),y+R.gauss(0,7)) for x,y in f],.19),[.12,.111,.08][i])
        # Strata run along differently inclined faults on the two walls.
        for x,y,w,h,d,a in ([
           (-32,136,128,482,-64,.29),(55,200,119,329,-72,.26),(164,271,43,226,-59,.51),
           (12,476,143,722,-156,.36),(133,477,103,441,-171,.32),(213,526,116,377,-101,.36),
           (283,583,63,203,-65,.46),(49,797,150,686,-181,.27),(111,901,126,308,-107,.26),
           (-32,1104,147,498,-77,.38),(72,1206,96,370,-89,.25)] if not n else [
           (1502,-49,92,432,122,.35),(1433,253,94,329,78,.39),(1546,210,132,713,65,.31),
           (1340,441,118,528,191,.4),(1270,526,83,223,127,.56),(1457,584,103,476,132,.36),
           (1378,701,108,301,88,.23),(1420,849,151,552,119,.34),
           (1453,1117,136,645,140,.23),(1509,1356,93,402,81,.31)]):
            crag(x,y,w,h,d,a)
            for i in range(9):
                u=R.uniform(-.1,.83)
                t=R.uniform(-.06,.56)
                q=R.uniform(.11,.78)
                crag(x+w*u+d*t,y+h*t,w*R.uniform(.13,.5),h*q,d*q+R.gauss(0,13),R.uniform(.075,.39))
        for s,e in zip(f,f[1:]):
            if R.random()<.79:
                line(split([s,e],.26),R.uniform(2,8),R.uniform(.23,.68),1.3,5,.33,.07)
        for i in range(31):
            x,y=R.choice(f)
            x+=R.gauss(0,19)
            y+=R.gauss(0,33)
            crag(x,y,R.uniform(10,39),R.uniform(35,154),R.uniform(-65,-8) if n==0 else R.uniform(13,58),R.uniform(.08,.39))
def deck(x):
    t=(x-305)/1028
    return lerp(586,475,t)+334*4*t*(1-t)+thread*sin(t*8)

def cable(x,lane):
    t=(x-305)/1028
    if lane < 0: return deck(x)+4*t*(1-t)*lane*68
    return deck(x)+sin(pi*t)*(lane*(73+7*sin(18*t)) + (14*lane+3)*sin(t*32+.9)*.36)

def rope(x,u,k,w,a,broken=.018):
    line([(v,cable(v,k)) for v in np.linspace(x,u,83)],w,a,.39,5,.77,broken)

def arch(x,y,u,v,h,w,a=.66):
    line([(lerp(x,u,t),lerp(y,v,t)+4*h*t*(1-t)) for t in np.linspace(0,1,14)],w,a,.24,5,.5)

def lodge(x,w,h,z):
    # Hammock belly, timber ribs, bamboo rail, gently kicked-up eaves.
    y=cable(x,.93)
    X=x+R.uniform(-5,5)
    L,U=X-w/2,X+w/2
    Y=y+z
    b=Y+h*.78
    for v in [L+1,U-1]:
        line([(v,cable(v,.84)),(v+R.uniform(-2,2),Y+10)],1.48,.8,.23)
    for u in (L,U):
        line([(x,y-3),(u,Y+h*.27)],1.18,.61,.19)
    s=R.uniform(-4,4)
    body=[(L,Y+9),(U,Y+10+s),(U-1,b-6),(X+w*.21,b+3),(X-w*.1,b+6),(L+3,b-2),(L,Y+9)]
    poly(body,.137)
    line(body,2,.84,.29,4,.79)
    g=R.uniform(.52,.78)
    poly([(L+w*g,Y+9),(U,Y+8+s),(U-2,b-5),(L+w*g,b+1)],.48)
    for u in np.arange(L+2,U,4):
        line([(u,Y+8),(u+R.uniform(-2,2),b)],R.uniform(.47,1.4),R.uniform(.3,.77),.23)
    for v in [b-5,b-2]:
        line([(L-3,v),(X,v+2),(U+5,v-2)],1.65,.88)
    for u in np.arange(L+4,L+w*g-3,7):
        poly([(u,Y+14),(u+4,Y+13),(u+4,Y+20),(u,Y+22)],.86)
    roof=[(L-5,Y+9),(L+w*.16,Y+6),(X-2,Y-3),(X+w*.21,Y-2),(U+1,Y+6+s),(U+6,Y+6+s),
          (U+1,Y+11+s),(X,Y+14),(L-3,Y+12),(L-5,Y+9)]
    poly(roof,.75)
    line(roof,1.64,.81,.32)
    line([(X-6,Y-3),(X+8,Y-3)],1.69,.88)
    for u in (L+2,U-2):
        line([(u,Y+6),(u,b+2)],2,.75)
    if w>40:
        arch(L-8,b,U+11,b-4,7,3)
        for u in np.arange(L-6,U+11,6):
            line([(u,b-7),(u-1,b+4)],1.31,.78)
        arch(L-11,b-7,U+12,b-9,3,1.24)

def bucket(x,y,d,w):
    line([(x,y),(x+2,y+d)],1.28,.76,.21,6,.72)
    v=y+d
    line([(x-w,v+8),(x+2,v),(x+w,v+8)],1.2,.63,.12)
    p=[(x-w,v+7),(x+w,v+7),(x+w*.61,v+9+w),(x-2,v+11+w),(x-w*.71,v+9+w),(x-w,v+7)]
    poly(p,.49)
    line(p,1.44,.78,.19)
    line([(x-w,v+10),(x+w,v+11)],1.24,.83,.09)

def pine(x,y,x1,y1,k):
    p=[(x,y),(x+6*k,y-14*k),(lerp(x,x1,.51),lerp(y,y1,.35)),(lerp(x,x1,.63),y1+6*k),(x1,y1)]
    line(p,4.5*k,.8,.63)
    for i in range(6):
        u,v=p[R.randrange(1,len(p))]
        a,b=u+R.uniform(-30,31)*k,v-R.uniform(5,21)*k
        line([(u,v),(a,b+6),(a+4,b)],1.8*k,.83,.48)
        for j in range(12):
            xx=a+R.gauss(0,8)*k
            yy=b+R.gauss(0,3)*k
            line([(xx,yy),(xx+R.uniform(-5,6)*k,yy-R.uniform(3,8)*k)],1.79*k,R.uniform(.4,.93))

def fine_line():
    for t in [(198,321,235,257,.92),(269,514,308,454,1.1),(291,516,338,492,.67),
              (1381,457,1317,379,1.19),(1385,417,1357,381,.76),(1427,331,1399,270,.85),
              (1508,133,1476,106,.61),(202,1015,243,967,.7),(1463,1047,1410,1005,.87)]:
        pine(*t)
    # Sagging slat street with two high lines, lighter at the back.
    for k,w,a in [(-1.36,1.55,.74),(-.52,1.36,.65),(-.32,.9,.48),(-.15,1.93,.72),(0,2.96,.88),(.18,1.26,.58),(.52,1.52,.58),(.94,2.22,.81),(1.05,1.1,.56)]:
        rope(304,1337,k,w,a)
    for x in np.arange(326,1324,5.4):
        if R.random()<.13: continue
        u=x+R.uniform(-2,3)
        line([(u-3,cable(x,-.19)-2),(u+2,cable(x,.03)+2)],R.uniform(1.1,3.4),R.uniform(.56,.89),.16,5,.86)
    for x in np.arange(331,1310,37):
        line([(x-3,cable(x,-1.36)),(x+1,deck(x)+7)],R.uniform(.92,1.5),R.uniform(.42,.7),.33)
        line([(x-1,cable(x,-.64)),(x+1,deck(x)+4)],2.01,.69,.31)
    # Woven diagonals knotted where two bays meet.
    for x in np.arange(349,1273,28):
        for k in [-1,1]:
            u=x+56*k
            line([(lerp(x,u,t),cable(lerp(x,u,t),t)+3*sin(t*pi)) for t in np.linspace(0,1,10)],1.33,R.uniform(.46,.81),.26,5,.54,.03)
        speck(x,cable(x,.94),2.25,1.86)
    # Three woven sleeping bags, cinched where they meet the hemp.
    for x,w,h,z in house_sites:
        if x in (503,629,858,1080):
            y=cable(x,1)
            v=y+z
            u=x+w*.54
            l=x-w*.47
            bag=[(x-5,v-5),(l,v+h*.26),(l+2,v+h*.72),(x-4,v+h*.93),
                 (x+5,v+h*.97),(u,v+.66*h),(u-1,v+h*.22),(x+4,v-5),(x-5,v-5)]
            poly(bag,.26)
            line(bag,2,.83,.35)
            for d in [-4,3]:
                line([(x+d,y-4),(x+d,v-4),(x+d*3,v+h*.45),(x+d*1.2,v+h*.94)],1.36,.82,.23)
            for e in np.arange(.23,.8,.1):
                arch(l,v+h*e,u,v+h*e,4,1,.57)
            line([(x-8,v-3),(x+7,v-4)],3.3,.89)
            speck(x+2,v+h*.31,4,5,.89)
        else: lodge(x,w,h,z)
    # Lower winding footway, a rope ladder, wind-dried washing and hanging loads.
    for x,u,h in [(513,571,21),(602,674,26),(719,805,23),(834,931,39),(982,1068,29)]:
        y,v=cable(x,1)+57,cable(u,1)+57
        for a,b in [(x,y),(u,v)]: line([(a,cable(a,1)),(a,b+5)],1.31,.72)
        for q in [0,4,-13]:
            arch(x,y+q,u,v+q,h,1.79 if q==0 else 1.07)
        for a in np.arange(x+5,u-2,9):
            t=(a-x)/(u-x)
            b=lerp(y,v,t)+4*h*t*(1-t)
            line([(a,b-14),(a+1,b+6)],1.05,.62,.13)
    for x,d,w in [(641,92,11),(790,146,14),(1124,66,9)]:
        y=cable(x,1)
        for v in [x,x+w]:
            line([(v,y),(v+3,y+.45*d),(v-2,y+d)],1.53,.77,.23)
        for j in np.arange(5,d,8):
            a=x+3*sin(j/d*pi)
            line([(a-1,y+j),(a+w+1,y+j+R.uniform(-2,2))],1.54,.72,.2)
    for x,d,w in [(460,48,5),(545,85,7),(689,97,6),(742,67,4),(884,138,8),(925,73,5),(1053,65,6),(1183,56,5)]:
        bucket(x,cable(x,1),d,w)
    arch(797,deck(797)-53,918,deck(918)-64,12,1.6)
    for x in (797,918): line([(x,deck(x)-70),(x,deck(x))],1.91,.81)
    for x in [809,823,848,865,890,901]:
        t=(x-797)/121
        y=lerp(deck(797)-53,deck(918)-64,t)+48*t*(1-t)
        d=R.uniform(14,26)
        poly([(x,y),(x+8,y),(x+7,y+d),(x-3,y+d-2)],R.uniform(.38,.84))
    # A single small traveller leaning into the grade.
    x=638
    y=deck(x)-4
    speck(x-3,y-28,3.2,3.2,.98)
    line([(x-11,y-27),(x-3,y-33),(x+4,y-29)],2.35,.91)
    poly([(x-6,y-25),(x+1,y-24),(x+7,y-10),(x-6,y-10)],.94)
    line([(x-2,y-21),(x-10,y-16),(x-14,y-17)],2.5,.92)
    for u in [-4,6]: line([(x,y-12),(x+u,y+1)],2.67,.91)
    for x in (306,327,1314,1331):
        y=deck(x)
        line([(x-5,y+19),(x+2,y-31)],4,.79)
        for i in range(5):
            line([(x-8,y-4*i),(x+7,y+2-4*i)],2,.76)

def dot():
    for f in faces:
        for x,y in f[2:-2]:
            if R.random()<.26: continue
            for i in range(R.randint(6,31)):
                u=x+R.gauss(0,14)
                v=y+.18*(x-u)+R.gauss(0,7)
                w=R.uniform(1.15,6.1)
                speck(u,v,w,w*R.uniform(.38,1.13),R.uniform(.48,.94)*max(.11,min(1,(1470-y)/510)))
    for x,w,h,z in house_sites:
        y=cable(x,.93)+z
        for u in (x-w*.52,x+w*.52):
            speck(u,y+10,2.4,2.2,.94)
        if w>40:
            u=x+w*.53
            for i in range(17):
                speck(u+R.gauss(0,2.4),y+h*.72+i*1.36,1.82,2.1,R.uniform(.42,.91))
def dry(p,r):
    # The exposed light paper broadens as the foreground crags descend into mist.
    y,x=np.ogrid[:H,:W]
    vapor=noise(r,116,214)*.52+noise(r,38,105)*.31+noise(r,15,31)*.15
    jag=noise(r,6)*1.07+noise(r,2)*.81
    tooth=noise(r,1)
    dy=noise(r,34,51)*2.5+jag+tooth*.71
    dx=noise(r,28,19)*2.3+jag*.82+noise(r,2)*1.24
    ink=sample(p,[(y+dy).astype('f'),(x+dx).astype('f')],order=1,mode='nearest')
    run=blur(ink,2.6)
    wet=blur(run,11)
    haze=blur(ink,28)
    ink=.77*ink+.19*run+.04*haze+.27*np.maximum(run-ink,0)+.18*np.maximum(wet-run,0)
    ink+=np.minimum(ink,.52)*(tooth*.053+vapor*.11+jag*.057)
    tide=np.clip((y-852+.27*x+124*vapor)/1040,0,1).astype('f')
    tide[:,800:]=np.clip((y-688-.13*(x[:,800:]-800)+127*vapor[:,800:])/1070,0,1)
    tide=tide*tide*(3-2*tide)
    ink*=1-.963*tide*np.clip((2040-y)/274,0,1).astype('f')
    ink+=np.minimum(.063,haze)*np.clip((y-975)/340,0,1)*.28
    ink+=np.minimum(.13,haze)*np.clip(.22+vapor*.13,0,.5)
    return np.clip(ink,0,1)

def size_paper(r):
    return (noise(r,180)*1.29+noise(r,35)*.86+noise(r,3,6)*1.12+
            noise(r,1)*2.13+noise(r,1,13)*.73+noise(r,8,2)*.62)

def surface(p,paper):
    # flax, oyster, dove, slate, pine soot and carbon.
    mixes=[(246,241,226),(213,213,201),(168,179,175),(106,123,125),(56,67,68),(25,28,28)]
    rgb=np.empty((H,W,3),np.uint8)
    for i,inks in enumerate(zip(*mixes)):
        rgb[:,:,i]=np.clip(np.interp(p,[0,.15,.34,.58,.82,1],inks)+paper*(1-.29*p)+.5,0,255)
    return rgb

def seed_for(n,key):
    return int(np.random.SeedSequence([n,zlib.crc32(key.encode())]).generate_state(1)[0])

def setup(key,seed):
    global R
    R=random.Random(seed)
    return np.random.default_rng(seed)
from PIL import Image

# Scan-convert one pressure ribbon or axe cut at a time. Scanline pairs
# are evaluated on a local lattice, then deposit pigment directly on the sheet.
def poly(points,a):
    pts=np.asarray(points,dtype=np.float64)
    left,top=np.maximum(np.floor(pts.min(0)).astype(int),0)
    right,bottom=np.minimum(np.ceil(pts.max(0)).astype(int),[W,H])
    w,h=right-left,bottom-top
    if w<=0 or h<=0: return
    s=8 if w*h<180000 else 3
    x,y=((pts-[left,top])*s).T
    u,v=np.roll(x,1),np.roll(y,1)
    lo=np.clip(np.ceil(np.minimum(y,v)-.5).astype(int),0,h*s)
    hi=np.clip(np.ceil(np.maximum(y,v)-.5).astype(int),0,h*s)
    count=hi-lo
    edges=np.repeat(np.arange(len(pts)),count)
    if not len(edges): return
    row=np.arange(len(edges))+(lo-count.cumsum()+count)[edges]
    xi=x[edges]+(row+.5-y[edges])*(u[edges]-x[edges])/(v[edges]-y[edges])
    ix=np.clip(np.ceil(xi-.5).astype(int),0,s*w)
    raster=np.zeros((h*s,w*s+1),dtype=np.uint8)
    np.bitwise_xor.at(raster,(row,ix),1)
    np.bitwise_xor.accumulate(raster,axis=1,out=raster)
    coverage=raster[:,:-1].reshape(h,s,w,s).sum(axis=(1,3),dtype=np.float32)/(s*s)
    dst=sheet[top:bottom,left:right]
    dst+=(1-dst)*coverage*min(1,a*strength)

def ribbon(strip,a):
    poly([left for left,right in strip]+[right for left,right in reversed(strip)],a)

def main():
    global sheet,strength
    steps={'wash':wash,'ink':ink,'dry':dry,'fine_line':fine_line,'dot':dot}
    ap=argparse.ArgumentParser()
    ap.add_argument('--seed',action='append',default=[],metavar='N or PASS=N')
    ap.add_argument('--set',action='append',default=[],metavar='PASS.strength=VALUE')
    ap.add_argument('--through',choices=list(steps))
    ap.add_argument('--out',type=Path,default=Path('picture.png'))
    args=ap.parse_args()
    n,overrides=1,{}
    for t in args.seed:
        if '=' not in t: n=int(t)
        else:
            key,v=t.split('=',1)
            if key!='plan' and key not in steps: ap.error('unknown pass '+key)
            overrides[key]=int(v)
    params={k:{'strength':1.0} for k in steps}
    for t in args.set:
        name,v=t.split('=',1)
        key,param=name.split('.',1)
        if key not in params or param!='strength' or not 0<=float(v)<=2:
            ap.error('use PASS.strength between 0 and 2')
        params[key][param]=float(v)
    def seed(k): return overrides.get(k,seed_for(n,k))
    plan(setup('plan',seed('plan')))
    ledger={'picture_seed':n,'passes':[{'name':'plan','seed':seed('plan')}]}
    sheet=np.zeros(shape,np.float32)
    paper=np.zeros_like(sheet)
    for key,fn in steps.items():
        rng=setup(key,seed(key))
        strength=params[key]['strength']
        if key=='dry':
            wetted=fn(sheet,rng)
            if strength==1: sheet=wetted
            else: sheet=np.clip(sheet+(wetted-sheet)*strength,0,1)
            paper=size_paper(rng)*strength
        else: fn()
        pixels=surface(sheet,paper)
        digest=hashlib.sha256(pixels.tobytes()).hexdigest()[:16]
        ledger['passes'].append(dict(name=key,seed=seed(key),params=params[key],digest=digest))
        print(key,digest,flush=True)
        if args.through==key: break
    Image.fromarray(pixels).save(args.out)
    args.out.with_suffix('.passes.json').write_text(json.dumps(ledger,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':
    main()

