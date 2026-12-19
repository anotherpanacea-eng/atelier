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
title='Sophronia'
W,H=2400,1350
medium='lithograph'
steps=['grain','crayon','tusche','etch','pull_blue','pull_ochre','pull_red']
key='272124';lake='2a6778';ochre='c99450';red='9c4737';cream='f1e1bf'
def plan():
    global cars,road,van
    cars=[]
    for i in range(18):
        theta=i*2*pi/18
        cars.append((453+405*cos(theta),477+405*sin(theta)))
    road=[(-64,630),(111,640),(270,708),(396,745),(526,735),(615,678),(731,545),(829,462),(907,421),(968,418),(1032,453),(1123,598),(1215,698),(1303,722),(1340,832)]
    van=[(1370,882,0),(1711,859,1),(2055,839,2)]
def wheel():
    for t in [418,401,347,340,71,52]:
        arc(453,477,t,t,0,2*pi,5 if t!=418 else 9,key,.97,1,146)
    for i,(x,y) in enumerate(cars):
        L(453,477,x,y,3.6,key,.89,.59)
        u,v=cars[(i+7)%18]
        L(x,y,u,v,1.95,key,.73,.47)
        ellipse(x,y,8,8,key)
        path([(x-29,y+39),(x,y),(x+28,y+39)],4,key)
        P([(x-30,y+31),(x+31,y+31),(x+21,y+62),(x-19,y+62)],key,.98)
        L(x-22,y+8,x+23,y+9,5,key)
    for u in (213,298,628,727):
        L(453,471,u,945,18,key,.96,1)
    for i in range(1,12):
        v=471+i*39
        L(453-i*20,v,453+i*22,v,3,key,.78,.7)
    ellipse(453,477,47,47,key)
    for x in [171,619]:
        box(x,925,154,31,key,.99,2)
def coaster():
    for (x,y),(u,v) in zip(road,road[1:]):
        for a in (0,17):L(x,y+a,u,v+a,6,key,.93,.76)
        n=max(2,int((u-x)/33))
        for i in range(n):
            b=x+(u-x)*i/n;c=y+(v-y)*i/n
            L(b,c,b,875,4.8,key,.86,.71)
            L(b,c+37,b+35,min(874,c+140),3,key,.79,.68)
            L(b,c-17,b,c+25,3,key,.9)
            L(b,c-14,b+(u-x)/n,c-14+(v-y)/n,2.2,key,.86)
    for v in [745,821,878]:L(-10,v,1324,v,3.5,key,.85)
    for x in range(27,1283,52):L(x,751,x+51,874,3,key,.74)
def convoy(x,y,i):
    box(x,y-21,232,17,key,1,1)
    path([(x+227,y-13),(x+263,y-11),(x+263,y-42),(x+296,y-41),(x+310,y-18),(x+310,y-8),(x+241,y-8)],8,key)
    for a in [21,54,190,253,295]:
        ellipse(x+a,y,12,12,key);ellipse(x+a,y,4,4,cream)
    if i==0:
        path([(x+10,y-28),(x+117,y-112),(x+221,y-26),(x+10,y-28)],7,key)
        path([(x+39,y-36),(x+117,y-97),(x+198,y-36)],4,key)
        ellipse(x+117,y-63,15,15,key)
    elif i==1:
        arc(x+109,y-52,87,99,pi,2*pi,6,key)
        for j in (31,61):arc(x+109,y-52,j,99,pi,2*pi,3,key)
        for v in [-29,-50,-54]:L(x+9,y+v,x+209,y+v,5,key)
        for j in range(9):L(x+25+j*21,y-47,x+25+j*21,y-24,4,key)
        box(x+93,y-169,32,18,key)
        L(x+109,y-185,x+109,y-151,4,key)
    else:
        for j in [0,1]:
            z=y-23-42*j
            box(x+23,z-33,169,30,cream)
            for a in [10,192]:box(x+a,z-38,19,42,key)
            for v in (0,-12,-18,-32):L(x+21,z+v,x+194,z+v,3.4,key)
def paint(k):
    if k=='grain':
        box(-8,-8,W+20,H+20,cream)
        for _ in range(800):
            x=r(0,W);y=r(0,H)
            L(x,y,x+r(2,25),y+r(-5,5),r(.9,5),key,.078,.64)
    if k=='crayon':
        coaster();wheel()
        # Empty tent and motionless queue rail.
        path([(735,974),(776,802),(905,747),(1042,610),(1148,735),(1264,810),(1314,954)],8,key)
        L(1042,560,1042,949,8,key)
        for x in range(765,1290,51):
            L(x,813,x+g(5),958,5,key)
        L(774,811,1263,811,9,key)
        for i in range(9):
            arc(799+i*55,814,29,28,0,pi,4,key)
        for v in van:convoy(*v)
        state=R.getstate()
        for a,b in [(0,956),(743,964),(1261,958),(1943,865)]:
            for _ in range(18):
                u=a+g(72);v=b+g(8)
                L(u,v,u+r(24,250),v-r(1,10),r(1,6),key,.52,.79,.32)
        for i in range(23):
            a=r(1150,2370);b=1147-.103*(a-1292)
            L(a,b,a-2,b-r(7,34),r(2,6),key,.65,.69)
        R.setstate(state)
        path([(1301,884),(1695,876),(2402,831)],4,key,.65,1)
        for x in range(28,723,62):
            L(x,954,x,1034,6,key)
            L(x,965,x+61,965,4,key)
    if k=='tusche':
        for _ in range(106):
            x=r(-540,2360);y=r(-80,755)
            L(x,y,x+r(200,870),y-r(4,82),r(42,201),lake,r(.044,.16),4,.39)
        for _ in range(300):
            x=r(-700,W);y=r(910,1410)
            L(x,y,x+r(51,500),y+g(8),r(3,63),ochre,r(.04,.21),1.7)
        for p in [[(870,1030),(1804,968),(2184,1075),(1308,1175)],[(1566,1334),(2415,1157),(2500,1380),(1886,1462)],[(-15,1070),(310,1049),(977,1346),(-26,1362)]]:
            P(p,'fff3d9',.88)
            path(p,6,key,.43,1.6)
    if k=='etch':
        for _ in range(1520):
            x=r(-50,W);y=r(0,H)
            L(x,y,x+r(1,6),y+g(1),r(.8,3),key,.35,.7)
    if k=='pull_blue':
        P([(-10,-10),(2405,-7),(2406,378),(1775,439),(1080,380),(-11,497)],lake,.18)
        for x,y in cars:
            L(456,479,x+4,y+2,4,lake,.81)
        for u in [290,721]:
            P([(458,478),(u+61,929),(u-28,934)],lake,.7)
        for x,y,i in van:
            box(x+256,y-38,40,25,lake,.69)
            L(x-9,y+11,x+280,y+8,9,lake,.59)
        P([(0,979),(733,955),(1277,977),(934,989),(236,1075),(0,1067)],lake,.39)
    if k=='pull_ochre':
        for i,(x,y) in enumerate(cars):
            if i%2:box(x-22,y+25,51,26,ochre,.81)
        for i in range(9):
            u=770+i*55
            P([(1040,628),(u+47,814),(u,814)],ochre,.77)
        P([(737,950),(768,814),(1266,812),(1305,952)],ochre,.65)
        for x,y,i in van:
            box(x+8,y-20,221,13,ochre,.68)
        P([(1288,1148),(2147,1049),(2184,1072),(1319,1172)],ochre,.81)
    if k=='pull_red':
        for i,(x,y) in enumerate(cars):
            if i%2==0:box(x-26,y+26,53,32,red,.94)
        ellipse(451,473,39,39,red)
        for i in [0,2,4,6,8]:
            u=769+i*55
            P([(1038,621),(u+52,818),(u,812)],red,.83)
            P([(u,815),(u+47,815),(u+42,954),(u-16,951)],red,.83)
        P([(1037,556),(1110,571),(1038,589)],red)
        P([(986,958),(1036,841),(1095,955)],key)
        for i in range(31):
            u=r(0,736);v=960+g(12)
            L(u,v,u+r(19,93),v+g(2),r(1,5),key,.48,.81)
        path([(a-3,b-4) for a,b in road],7,red,.83,1.1)
        for x,y,i in van:
            box(x+231,y-28,39,19,red,.88)
            if i==1:
                P([(x+23,y-56)]+[(x+106+87*cos(t),y-54+98*sin(t)) for t in np.linspace(pi,2*pi,25)],red,.61)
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

