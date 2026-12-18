"""Procedural original. Blender authored for a prospective enhanced division."""
import math, random, hashlib, json, zlib, argparse
from pathlib import Path
from math import sin,cos,pi,hypot
import numpy as np
from scipy.ndimage import gaussian_filter as blur, zoom, map_coordinates

def seedkey(n,k):
    return int(np.random.SeedSequence([n,zlib.crc32(k.encode())]).generate_state(1)[0])

def tint(c,d):
    return tuple(max(0,min(255,i+d)) for i in color(c))
def color(c):
    if isinstance(c,str): return tuple(bytes.fromhex(c))
    return c
def mix(c,b,f):
    return tuple(i+(j-i)*f for i,j in zip(color(c),color(b)))
def r(a=0,b=1):return R.uniform(a,b)
def g(s=1):return R.gauss(0,s)
def pick(seq):return R.choice(seq)
def P(p,c,a=1):
    mark(p,color(c),min(1,max(0,a*force)))
def box(x,y,w,h,c,a=1,j=0):
    P([(x+g(j),y+g(j)),(x+w+g(j),y+g(j)),(x+w+g(j),y+h+g(j)),(x+g(j),y+h+g(j))],c,a)
def ellipse(x,y,w,h,c,a=1,j=.03,n=24):
    P([(x+cos(i*2*pi/n)*w*(1+g(j)),y+sin(i*2*pi/n)*h*(1+g(j))) for i in range(n)],c,a)
def L(x,y,u,v,w,c,a=1,j=.3,tip=.8):
    # A ribbon cut with two uneven edges and independent tip pressure.
    length=max(.01,hypot(u-x,v-y))
    dx,dy=(y-v)/length,(u-x)/length
    n=max(2,min(72,int(length/(5+w*.24))))
    left=[];right=[]
    for i in range(n+1):
        t=i/n
        q=x+(u-x)*t; z=y+(v-y)*t
        f=w*.5*(tip+(1-tip)*sin(pi*t)**.6)
        l=f+g(j); b=f+g(j)
        left.append((q+dx*l,z+dy*l));right.append((q-dx*b,z-dy*b))
    P(left+right[::-1],c,a)
def path(p,w,c,a=1,j=.3,tip=.9):
    for s,t in zip(p,p[1:]):L(*s,*t,w,c,a,j,tip)
def arc(x,y,w,h,t,u,weight,c,a=1,j=.2,n=25):
    p=[(x+w*cos(t+(u-t)*i/n),y+h*sin(t+(u-t)*i/n)) for i in range(n+1)]
    path(p,weight,c,a,j,1)
def brush(x,y,u,v,w,c,a=.85,rough=.08):
    # Loaded flat brush with a dark heel and stray light filaments.
    l=max(.1,hypot(x-u,y-v));dx=(y-v)/l;dy=(u-x)/l
    L(x,y,u,v,w,c,a,rough*w,.79)
    for _ in range(5):
        k=r(-.58,.58)*w
        t=r(-.13,.27);s=r(.53,1.18)
        L(x+(u-x)*t+dx*k,y+(v-y)*t+dy*k,x+(u-x)*s+dx*k,y+(v-y)*s+dy*k,
          max(.68,w*r(.025,.17)),tint(c,r(-32,33)),a*r(.29,.74),w*.018,.24)
def field(rng,h=1,w=None):
    m=max(2,round(H/h)); n=max(2,round(W/(w or h)))
    a=rng.standard_normal((m,n),dtype='f')
    return a if (m,n)==(H,W) else zoom(a,(H/m,W/n),order=1)
def warp(img,dx,dy):
    yy,xx=np.ogrid[:H,:W]
    coords=np.array([dy+yy,dx+xx],np.float32)
    return np.stack([map_coordinates(img[:,:,i],coords,order=1,mode='nearest') for i in range(3)],2)
def finish(img,seed):
    rng=np.random.default_rng(seed)
    f=lambda *s:field(rng,*s)
    img=img.astype('f')
    grain=f(); macro=f(30); tooth=f(2,3)
    if medium=='watercolour':
        m=f(7)*.52+grain*.35
        img=warp(img,m,f(3)*.56)
        bleed=blur(img,(1.45,1.45,0))
        img=img*.76+bleed*.24
        dry=(255-img.mean(2))/118
        texture=grain*2.35+tooth*1.3+macro*1.32+(f(8)+tooth+grain)*dry*3.21
    elif medium=='mezzotint':
        tide=np.clip((np.arange(H)[:,None]-1250)/760,0,1)
        img=warp(img,grain*.36+f(1,16)*.44+(f(4,134)*6+f(1,63)*2.7)*tide,tooth*.4+f(4,69)*tide)
        level=img.mean(2)/255
        texture=(grain*12+tooth*6+f(4,1)*5)*(1.42-abs(level-.46)*2.3)+macro*1.8
    elif medium=='lithograph':
        img=warp(img,grain*.45+tooth*.4,f(2)*.52)
        bite=(1-img.mean(2)/255)**.6
        texture=3.6*grain+3*tooth+macro*2.1+bite*(grain*12+f(4)*7+35*(grain>1.35))
    else:
        img=warp(img,grain*.54+f(9,3)*.96,tooth*.67+f(2,7)*.65)
        v=blur(img.mean(2),.83)
        ridge=(np.roll(v,1,0)-np.roll(v,-1,0))*.24+(np.roll(v,1,1)-np.roll(v,-1,1))*.11
        canvas=np.sin(np.arange(W)*2.75)[None,:]*np.cos(np.arange(H)[:,None]*2.6)
        texture=grain*2.7+tooth*1.8+ridge+canvas*3.2+macro*1.68+f(11,1)*2.1
    return np.clip(img+texture[:,:,None]+.5,0,255).astype('uint8')
def perform(k,seed,multiplier):
    global R,force
    R=random.Random(seed)
    force=multiplier
    if k=='plan':plan()
    else:paint(k)
title='Valdrada'
W,H=1600,2560
medium='mezzotint'
steps=['rock','scrape','burnish','scrape_water','pull']
def silver(v):return (v*.963,v*.99,min(255,v*1.038))
black='0c0d12'
def plan():
    global banks,reply
    # Upper terraces measured from their parapets.
    banks=[(-64,668,255,2),(169,442,281,3),(443,607,172,2),(608,270,196,2),
        (790,528,371,4),(1153,357,224,2),(1363,594,281,3)]
    # New measurements from the lake. There is no coordinate transform.
    reply=[(-94,1840,299,4),(190,2110,223,2),(407,1900,214,3),
        (618,2224,178,2),(793,1986,353,4),(1148,2160,251,3),(1394,1890,296,3)]
def rail(x,y,w,v):
    for i in range(0,int(w),15):
        L(x+i,y-36,x+i,y,3.2,silver(v),.93)
        ellipse(x+i,y-28,3,3,silver(v+13))
    for b in [-36,-32,0,11]:L(x,y+b,x+w,y+b,3 if b else 9,silver(v))
def skyline(x,y,w,n):
    light=r(82,153)
    box(x,y,w,1210-y,silver(light*.67))
    box(x,y,w*.19,1210-y,silver(20))
    P([(x-9,y),(x+w*.32,y-r(28,104)),(x+w*.71,y-41),(x+w+15,y)],silver(light*.7))
    for _ in range(57):
        a=r(x+w*.18,x+w);b=r(y,1125)
        L(a,b,a+g(2),b+r(16,105),r(2,15),silver(light),.32,1.3)
    for h in range(y+10,1198,182):
        for i in range(n):
            a=x+w*.2+(i+.12)*w*.78/n;z=w*.57/n
            box(a,h+37,z,112,black)
            ellipse(a+z*.5,h+39,z*.5,z*.47,black)
            if r()<.46:
                box(a+z*.65,h+42,z*.23,98,silver(light*1.2))
            if r()<.26:
                box(a,h+95,z,49,silver(light*1.22))
                L(a+z*.49,h+83,a+z*.49,h+149,5,black)
            L(a-3,h+149,a+z+5,h+149,6,silver(light*1.31))
        L(x,h+159,x+w,h+159,16,black)
        rail(x-4,h+153,w+20,int(light*1.18))
    for b in [0,9,17]:
        L(x-12,y+b,x+w+8,y+b,5,silver(light*1.2))
    for u in [x+5,x+w-6]:L(u,y-27,u,y+99,5,silver(light))
def paint(k):
    if k=='rock':
        box(-7,-7,W+14,H+14,black)
        for _ in range(3600):
            x=r(0,W);y=r(0,H)
            L(x,y,x+3,y+10,1,silver(58),.38)
    if k=='scrape':
        for _ in range(700):
            x=r(-180,1640);y=r(113,856)
            L(x,y,x+r(47,377),y-r(8,50),r(4,69),silver(114),r(.022,.12),3,.09)
        for row in banks:skyline(*row)
        box(-8,1106,1620,160,black)
        for x in range(-6,1600,132):
            box(x,1107,132,107,silver(119))
            ellipse(x+61,1194,51,66,black)
            box(x+10,1197,101,67,black)
        rail(0,1102,1610,160)
        # One room with a half-drawn curtain, close to the water.
        box(691,799,434,278,black)
        box(713,816,384,220,silver(175))
        P([(712,816),(1096,816),(1024,887),(803,887)],silver(115))
        box(800,887,226,148,silver(209))
        for a in (726,754,1009,1040,1061):
            box(a,814,22,218,silver(pick([18,38,69])))
        box(850,905,103,132,silver(37))
        box(866,914,68,88,silver(111))
        rail(670,1040,483,192)
    if k=='burnish':
        for x,y,w,n in banks:
            for a in [x+w*.19,x+w*.98]:
                L(a,y,a,y+157,4,silver(224))
            L(x-6,y,x+w+9,y,4,silver(226))
            for j in range(46):
                u=r(x,x+w);b=y+pick([2,12,165,341])+g(2)
                if 670<u<1120 and b>799:continue
                L(u,b,u+r(5,27),b+g(.6),r(1,4),silver(241),.7)
        for j in range(1270):
            u=r(-25,W);b=r(260,1150)
            if b<614 and not (200<u<410 or 628<u<796 or 1200<u<1349):continue
            if b<430 and not 623<u<789:continue
            if 670<u<1130 and b>793:continue
            L(u,b,u+r(1,9),b-r(2,19),1,silver(150),r(.12,.51),.4,.3)
        for i in range(12):
            a=61+132*i
            arc(a,1194,54,72,3.23,4.84,3.1,silver(193),.94,.61,13)
            for j in range(6):
                L(a+56+j,1166,a+55+j,1219,1.6,silver(43),.48)
        for i in range(6):
            L(881+i*8,919,870+i*6,947,2,silver(183),.6)
        for i in range(13):
            L(736+i*3,814,719+i*5,1019,1.8,silver(121),.68)
        box(788,890,14,138,silver(248))
        L(696,810,1101,810,6,silver(240))
        for y in [1089,1118,1243,1260]:L(0,y,1600,y,3,silver(214),.82,.82)
    if k=='scrape_water':
        # New shapes with flat bottom gables, staggered levels, a colder room.
        for x,b,w,n in reply:
            v=r(37,85)
            P([(x,1310),(x+w,1295),(x+w+8,b),(x+w*.53,b+69),(x+14,b-4)],silver(v*.69))
            for j in range(118):
                a=x+r(3,.91*w);y=r(1350,b)
                L(a,y,a+r(5,w*.15),y+g(3),r(3,20),silver(v+23),.34,1.41)
            for y in range(b-28,1360,-167):
                for i in range(n):
                    a=x+(i+.12)*w/n
                    z=w*.64/n
                    box(a,y-128,z,107,black,.94,3)
                    ellipse(a+.52*z,y-21,z*.5,z*.46,black)
                    for j in range(6):
                        p=a+z*.14+g(4);v2=y-27-j*14
                        L(p,v2,p+1,v2-12,r(2,8),silver(v+21),.74)
                for j in range(2):
                    L(x+g(6),y-129+j*6,x+w+g(8),y-128+j*6,4,silver(v*1.5),.84,1.6)
                for u in range(x,x+w,19):
                    L(u,y-130,u+g(5),y-103,3,silver(v+19),.8)
        for x in range(2,1600,133):
            box(x,1300,120,108,silver(92),.89,3)
            ellipse(x+55,1324,48,60,black)
        box(722,1481,365,248,silver(98),1,2)
        P([(720,1712),(1097,1711),(998,1590),(775,1591)],silver(164))
        box(808,1491,142,116,silver(25))
        ellipse(880,1547,53,51,silver(149))
        ellipse(886,1540,40,42,silver(57))
        for u in [717,748,965,993,1052,1078]:
            L(u,1469,u+g(6),1719,19,black,.91,.9)
        for _ in range(2600):
            a=r(-100,1625);b=r(1281,2382);w=r(6,146)
            L(a,b,a+w,b+g(2),r(.6,6.6),pick([black,black,black,black,silver(81)]),r(.3,.96),.73,.3)
        for _ in range(550):
            a=r(-64,W);b=r(1252,1439)
            L(a,b,a+r(1,94),b+g(.9),r(.6,3.5),silver(r(58,164)),.76,.54,.31)
    if k=='pull':
        # A few ragged nicks in the plate tone and a rubbed plate edge.
        for i in range(610):
            x=r(0,W);y=r(0,H)
            L(x,y,x+r(1,7),y+g(1),r(.5,1.6),silver(110),.47)
        for i in [10,16]:
            path([(i,i),(W-i,i),(W-i,H-i),(i,H-i),(i,i)],1.6,silver(77),.69,.6)
from PIL import Image,ImageDraw
S=2
def mark(p,c,a):
    if len(p)<3 or a<.001:return
    pen.polygon([(int(x*S),int(y*S)) for x,y in p],fill=tuple(int(v+.5) for v in c)+(round(255*a),))
def main():
    global pen
    ap=argparse.ArgumentParser()
    ap.add_argument('--seed',action='append',default=[])
    ap.add_argument('--set',action='append',default=[])
    ap.add_argument('--out',type=Path,default=Path('picture.png'))
    ap.add_argument('--through',choices=steps)
    opt=ap.parse_args()
    n=1;seeds={};params={k:{'charge':1.0} for k in steps}
    for pair in opt.seed:
        if '=' not in pair:n=int(pair)
        else:
            k,v=pair.split('=')
            if k not in ['plan']+steps:ap.error('Unknown seed')
            seeds[k]=int(v)
    for pair in opt.set:
        key,v=pair.split('=')
        k,s=key.split('.')
        if k not in params or s!='charge' or not 0<=float(v)<=2:ap.error('Use PASS.charge between 0 and 2')
        params[k][s]=float(v)
    ledger={'picture_seed':n,'passes':[]}
    sheet=Image.new('RGB',(W*S,H*S))
    pen=ImageDraw.Draw(sheet,'RGBA')
    for k in ['plan']+steps:
        seed=seeds.get(k,seedkey(n,k))
        perform(k,seed,1 if k=='plan' else params[k]['charge'])
        rec=dict(name=k,seed=seed)
        if k!='plan':
            printout=sheet.resize((W,H),Image.Resampling.BOX)
            if k==steps[-1]:
                printout=Image.fromarray(finish(np.asarray(printout),seed))
            rec.update(params=params[k],digest=hashlib.sha256(printout.tobytes()).hexdigest()[:16])
        ledger['passes'].append(rec)
        if k==opt.through:break
    printout.save(opt.out)
    opt.out.with_suffix('.passes.json').write_text(json.dumps(ledger,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()

