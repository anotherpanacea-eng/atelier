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
        img=warp(img,grain*.36+f(1,16)*.44,tooth*.4)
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
title='Moriana'
W,H=2400,1350
medium='oil'
steps=['ground','block_in','rust','front','lights']
umber='43261f'; soot='271f21'; red='a0472a'; brass='d78b4b'
chalk='fff3ce'; ivory='ecd7b8'; coral='e98566'; jade='20635c'; blue='44636a'
def plan():
    global houses,sheets
    houses=[(225,455,4,177,721),(1001,251,4,142,1100),(1735,533,2,235,721)]
    sheets=[(-80,-43,441,1410),(281,166,314,688),(585,-117,309,770),
            (902,-190,424,846),(1308,-86,294,806),(1574,23,342,1068),
            (1810,-41,477,731),(2132,131,439,1270)]
def board(x,y,w,h,c):
    dx=r(-48,37);s=r(-82,53)
    P([(x,y),(x+w,y+s),(x+w+dx,y+h+s),(x+dx,y+h)],c)
    for _ in range(int(w*.61)):
        t=r();p=r(0,.92)
        a=x+w*t+dx*p; b=y+s*t+h*p
        length=r(.08,.42)
        L(a,b,a+length*dx,b+length*h,r(2,37),pick([soot,red,brass,'61372b','492e2b','a95d34']),r(.15,.75),2,.59)
    for i in range(0,int(w),23):
        t=i/w
        L(x+i,y+s*t,x+i+dx,y+h+s*t,7,soot,.62,1.4)
        L(x+i+6,y+s*t,x+i+dx+6,y+h+s*t,3,brass,.42,.9)
    for p in (0,.52):
        u=x+dx*p;v=y+h*p
        brush(u,v,u+w,v+s,16,soot)
        for i in range(8):
            t=r()
            ellipse(u+w*t,v+s*t,6,6,soot)
            ellipse(u+w*t-1,v+s*t-2,2,2,brass)
def facade(x,y,n,w,h):
    width=n*w
    box(x,y,width,h,ivory)
    for i in range(150):
        a=r(x,x+width);b=r(y,y+h)
        L(a,b,min(x+width,a+r(12,86)),b+g(5),r(4,31),pick([chalk,'bcbbac','f7eee2','e6b99b']),.56,2.3)
    for i in range(n):
        u=x+(i+.5)*w;v=y+h*.39
        ellipse(u,v,w*.37,w*.57,blue,1,.016,42)
        box(u-w*.37,v,w*.74,h*.57,blue)
        box(u-w*.22,v,w*.56,h*.56,'739a96')
        for t in range(12):
            a=pi+pi*t/12;b=a+pi/12-.016
            P([(u+w*z*cos(theta),v+w*z*1.43*sin(theta)) for z,theta in [(.37,a),(.37,b),(.5,b),(.5,a)]],pick([chalk,'f7d8b7','ffedcf','d9b79e']))
        for j in range(13):
            a=r(u-w*.32,u+w*.29)
            brush(a,v+r(0,.28*h),a+g(9),v+.46*h,r(2,13),pick([jade,blue,'bacbb1']),.36)
        for j in [-.16,.17]:
            L(u+w*j,v-w*.24,u+w*j,y+h*.91,6,'eed8a8')
        for t in [.44,.71]:
            L(u-w*.37,y+t*h,u+w*.37,y+t*h,12,ivory,.97,1)
    for i in range(n+1):
        u=x+i*w;v=y+h*.38
        for off,wt,c in [(0,33,'ad5448'),(-4,26,coral),(-10,9,'ffc499'),(7,3,'cc6851')]:
            brush(u+off,v,u+off,y+h,wt,c,.97,.031)
        for z,wt,c in [(8,51,ivory),(-2,65,chalk),(17,42,'c28462')]:
            L(u-wt/2,v+z,u+wt/2,v+z,10,c,.99,1)
        for q in [-20,20]:ellipse(u+q,v+1,10,10,'ffc67d')
    for t in [.08,.19,.69,.74,.97]:
        L(x-10,y+h*t,x+width+12,y+h*t,22,chalk,1,2)
        L(x-10,y+h*t+13,x+width+12,y+h*t+13,6,'b9967d',.88,1)
    for i in range(1,n*6):
        ellipse(x+w*i/6,y+.131*h,7,12,pick([jade,'69a295','997057']))
    peak=(x+width*.49,y-width*.32)
    P([(x-44,y+14),peak,(x+width+47,y+14)],chalk)
    P([(x+13,y-4),(peak[0],peak[1]+28),(x+width-16,y-4)],jade)
    for _ in range(130):
        t=r(.075,.925)
        a=x+t*width;b=y-r(4,min(t,1-t)*width*.5)
        L(a,b,a+r(3,28),b+g(4),r(2,12),pick(['98be9d','317365','579e8a','d5cc91']),.57,1)
    ellipse(peak[0],y-58,44,43,'f9c57e')
    ellipse(peak[0],y-58,34,33,'df8967')
    ellipse(peak[0]-8,y-66,23,24,ivory)
    path([(x-44,y+9),peak,(x+width+47,y+9)],21,chalk,.98,2)
def paint(k):
    if k=='ground':box(-5,-5,W+10,H+10,'77432d')
    if k=='block_in':
        box(-4,-4,W+9,H+8,soot)
        for x,y,n,w,h in houses:box(x,y,n*w,h,ivory)
    if k=='rust':
        for x,y,w,h in sheets:board(x,y,w,h,pick([umber,red,'774630']))
        for x,y in [(208,161),(2231,268),(813,71)]:
            brush(x,1404,x,y,92,soot)
            brush(x-24,1350,x-24,y,17,'935539')
            for z in range(y,1350,190):L(x-68,z,x+64,z-7,35,soot,.93,4)
        for x,y,w in [(-50,853,390),(272,1092,443),(645,1032,392),(953,1150,531),(1445,1001,396),(1744,1057,490),(2021,768,497)]:
            board(x,y,w,620,pick([red,umber,'702e1b']))
        for x,y,u,v in [(-74,713,321,204),(1924,1407,2413,819),(224,1374,821,1130),(1359,1261,2096,1127)]:
            brush(x,y,u,v,76,'583b2c')
            brush(x,y-30,u,v-30,11,'c6894e')
            for t in [.13,.33,.75,.93]:
                a=x+t*(u-x);b=y+t*(v-y)
                ellipse(a,b,11,10,soot);ellipse(a-2,b-4,5,3,'e1a362')
    if k=='front':
        for house in houses:facade(*house)
        # Suspended aquarium of green glass between pale marble buildings.
        x=1481;y=383
        box(x,y,308,594,'498c89')
        for _ in range(122):
            a=r(1492,1777);b=r(390,886)
            brush(a,b,a+g(4),b+r(17,101),r(4,31),pick(['afe4cd','20605c','b4cab0','568b85','79bdb9']),.52)
        for i in range(12):
            u=r(1514,1742);v=r(498,912)
            brush(u-14,v+4,u+16,v-6,7,'fff9d5')
        for a in range(1486,1790,60):
            L(a,y,a,980,9,'eed9ae')
        for v in [383,431,656,831,976]:
            L(1461,v,1804,v,19,chalk,.97,1)
        for a in [1500,1612,1694]:
            L(a,438,a+55,599,12,'eaffed',.47)
        # Cut the lower masonry off at the raw edges of the sheet.
        board(-60,1043,701,550,'873922')
        board(582,1217,705,380,'592d25')
        board(1365,1039,473,552,'69331f')
        board(1802,958,731,553,'49221e')
        for a,b,u,v in [(-28,1014,640,1077),(523,1296,1231,1170),(1790,966,2442,757)]:
            brush(a,b,u,v,61,'392225')
            brush(a,b-22,u,v-22,10,'aa623f')
            for t in [.14,.64,.95]:
                x=a+(u-a)*t;y=b+(v-b)*t
                ellipse(x,y,10,10,soot);ellipse(x-2,y-2,3,3,'c88652')
        for j in range(40):
            x=r(1640,2460);y=r(1054,1390)+.23*(1830-x)
            d=r(23,71);v=d*r(.86,2.4)
            box(x-d,y,2*d,v,pick([red,'674033','904227']),.98,3)
            for i in range(11):
                u=x+r(-d,d)
                brush(u,y,u+g(5),y+v,r(3,15),pick([umber,soot,brass]),r(.21,.65))
            ellipse(x,y,d+1,d*.3,'bf7543');ellipse(x,y+1,d-6,d*.25,soot)
        # Two elbows of soot-black pipe, a torn rope and a few nail heads.
        for a,b,c in [(102,835,125),(2227,346,91)]:
            brush(a,b,a,1427,c,soot,.99,.025)
            brush(a,b,a+220,b,c,soot,.98,.035)
            brush(a-26,b,a-26,1350,15,'865438')
            for v in range(b,1400,245):
                brush(a-c*.62,v,a+c*.62,v,24,'19191b')
                L(a-c*.62,v-9,a+c*.62,v-9,4,brass)
        for k0 in range(2):
            path([(190+k0*12,191),(216+k0*12,361),(161+k0*13,646),(191+k0*13,934)],9,'c4955b',.85,1.6)
    if k=='lights':
        for x,y,n,w,h in houses:
            brush(x-50,y+6,x+w*n*.49,y-w*n*.32,11,'fffae9',.98)
            for i in range(n):
                if 1470<x+(i+.5)*w<1810:continue
                arc(x+(i+.5)*w,y+.39*h,w*.41,w*.6,3.27,4.95,9,'fffcee',.93,1.3,15)
            for i in range(95):
                a=r(x,x+w*n);v=y+pick([.07,.19,.69])*h+g(5)
                if (a>1700 and v>784) or (1440<a<1809 and v>370) or (a<329 and v>739):continue
                L(a,v,a+r(5,49),v+g(3),r(3,10),'fffdf1',.91,1.5,.28)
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

