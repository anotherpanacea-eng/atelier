"""A procedural study for CalvinoBench v1. Authored in Blender.
Division unresolved. No external artwork or image inputs.
"""
import argparse,hashlib,json,random,zlib
from pathlib import Path
from math import pi,sin,cos,hypot,atan2,sqrt
import numpy as np
from scipy.ndimage import gaussian_filter as blur,zoom,map_coordinates

def seed(n,k): return int(np.random.SeedSequence([n,zlib.crc32(k.encode())]).generate_state(1)[0])
def R(lo=0,hi=1):return rng.uniform(lo,hi)
def G(sd=1):return rng.gauss(0,sd)
def one(items):return rng.choice(items)
def rgb(c):
    if isinstance(c,str):return tuple(bytes.fromhex(c))
    if isinstance(c,(int,float)):return (c,c,c)
    return c
def shade(c,d):return tuple(max(0,min(255,x+d)) for x in rgb(c))
def mix(c,b,t):return tuple(x+(y-x)*t for x,y in zip(rgb(c),rgb(b)))
def p(points,c,a=1):
    if len(points)>=3 and a>0:deposit(points,rgb(c),min(1,a*pressure))
def rect(x,y,w,h,c,a=1,j=0):
    p([(x+g*w+G(j),y+b*h+G(j)) for g,b in [(0,0),(1,0),(1,1),(0,1)]],c,a)
def oval(x,y,w,h,c,a=1,j=.015,count=32):
    p([(x+w*cos(t)*(1+G(j)),y+h*sin(t)*(1+G(j))) for t in (i*2*pi/count for i in range(count))],c,a)
def line(x,y,X,Y,w,c,a=1,j=.26,end=.91):
    n=min(56,max(2,int(hypot(X-x,Y-y)/(7+w*.21))))
    l=max(hypot(X-x,Y-y),.01)
    dx,dy=(Y-y)/l,(x-X)/l
    edges=[[],[]]
    for i in range(n+1):
        t=i/n
        radius=w*.5*(end+(1-end)*sin(pi*t)**.5)
        for k in [0,1]:
            d=(1-2*k)*(radius+G(j))
            edges[k].append((x+(X-x)*t+d*dx,y+(Y-y)*t+d*dy))
    p(edges[0]+edges[1][::-1],c,a)
def path(nodes,w,c,a=1,j=.24,end=.94):
    for b,d in zip(nodes,nodes[1:]):line(*b,*d,w,c,a,j,end)
def arc(x,y,w,h,start,stop,weight,c,a=1,j=.18,n=32):
    path([(x+w*cos(t),y+h*sin(t)) for t in np.linspace(start,stop,n+1)],weight,c,a,j,1)
def brush(x,y,u,v,w,c,a=.85):
    line(x,y,u,v,w,c,a,.067*w,.73)
    d=max(.01,hypot(u-x,v-y))
    for _ in range(4):
        t=R(-.085,.24);q=R(.69,1.09);k=R(-.56,.56)*w
        z=k*(v-y)/d;l=k*(x-u)/d
        line(x+t*(u-x)+z,y+t*(v-y)+l,x+q*(u-x)+z,y+q*(v-y)+l,max(.7,w*R(.025,.165)),shade(c,G(19)),.58*a,.031*w,.28)

def finish(arr,number):
    stream=np.random.default_rng(number)
    def f(h=1,w=None):
        n,m=max(2,round(H/h)),max(2,round(W/(w or h)))
        field=stream.standard_normal((n,m),dtype='f')
        if n==H and m==W:return field
        return zoom(field,(H/n,W/m),order=1)
    def bend(z,dx,dy):
        y,x=np.ogrid[:H,:W]
        coords=np.array([y+dy,x+dx],dtype='f')
        return np.stack([map_coordinates(ch,coords,order=1,mode='nearest') for ch in np.moveaxis(z,2,0)],axis=2)
    z=arr.astype('f');dust=f();pulp=f(2,4)
    if medium=='oil':
        z=bend(z,dust*.47+f(8,3)*.77,pulp*.59+f(3,9)*.62)
        level=blur(z.mean(2),.9)
        relief=.23*(np.roll(level,1,0)-np.roll(level,-1,0))+.12*(np.roll(level,1,1)-np.roll(level,-1,1))
        noise=relief+dust*2.53+pulp*1.7+f(11,1)*1.8+f(43)*1.95
    elif medium=='block':
        z=bend(z,dust*.33+f(9)*.47,pulp*.46)
        density=1-z.mean(2)/255
        grain=f(1,35)
        noise=2.6*dust+1.6*pulp+1.15*f(45)+density*(6*grain+f(6)*4+43*(dust+grain*.66>2.26))
    else:
        z=bend(z,dust*.25,pulp*.34)
        noise=dust*2.4+pulp*1.4+f(1,14)*.91+f(37)*1.1
    return np.clip(z+noise[:,:,None]+.5,0,255).astype('uint8')

def lay(k,number,amount):
    global rng,pressure
    rng=random.Random(number);pressure=amount
    if k=='plan':plan()
    else:paint(k)
city='Clarice'
W,H=2400,1350
medium='oil'
steps=['tone_ground','underpainting','block_in','dry','glaze','scumble','accents']
raw='926342';sun='efbf7e';chalk='ffe1a9';olive='4e5430';ink='271f20';shadow='583932';tile='b86439'
def plan():
    global nicks
    nicks=[(R(-30,2419),R(910,1348),R(6,54)) for _ in range(172)]
def slab(x,y,w,h,c):
    p([(x,y),(x+w,y+G(4)),(x+w*.97,y+h),(x+G(4),y+h+G(3))],c)
    p([(x,y),(x+w,y),(x+w+13,y-10),(x+18,y-10)],shade(c,32))
    line(x,y+h,x+w,y+h+G(2),4,shadow,.52,.96)
    for _ in range(6):
        a=x+R(3,w*.72);b=y+R(1,h)
        line(a,b,a+R(6,w*.27),b-G(3),R(3,17),shade(c,G(29)),.73,1.8,.31)
def shaft(x,y,w,h,c):
    p([(x-w*.41,y),(x+w*.41,y),(x+w*.5,y+h),(x-w*.5,y+h)],c)
    for j in range(32):
        f=j/32-.5
        line(x+w*f*.82,y,x+w*f,y+h,w*.05,shade(c,G(13)-138*(f+.5)**2+11),.94,1.68)
    for i in range(8):
        f=i/8-.45
        line(x+w*f*.8,y,x+w*f,y+h,w*.031,shadow,.52,1.33)
    for k in range(1,6):
        v=y+h*k/6
        line(x-w*.47,v,x+w*.47,v+3,4,shadow,.65,1.71)
    for t,d in [(y,1.26),(y+18,1.01),(y+h-36,1.12),(y+h-11,1.29)]:
        slab(x-w*d/2,t,w*d,22,c)
def arcade(x,y,w,h,d):
    # Blocks between two irregular concentric arcs.
    for i in range(21):
        a=pi+pi*i/21;b=a+pi/21-.002
        p([(x+(w+z)*cos(t),y+(h+z)*sin(t)) for t,z in [(a,0),(a,d),(b,d),(b,0)]],shade(sun,G(16)-55*(1+cos(a))))
        line(x+w*cos(a),y+h*sin(a),x+(w+d)*cos(a),y+(h+d)*sin(a),5,shadow,.99,1.6)
        for _ in range(17):
            t=R(a,b);s=R(0,d)
            u=x+(w+s)*cos(t);v=y+(h+s)*sin(t)
            line(u,v,u+G(15),v+G(11),R(1,15),one([chalk,raw,shadow]),.49,1.48,.22)
    arc(x,y,w,h,pi,2*pi,22,ink,.88,2.4,80)
    arc(x,y,w+16,h+16,pi,2*pi,12,chalk,.83,2,80)
    arc(x,y,w+d,h+d,pi,2*pi,19,sun,.94,1,80)
def capital(x,y):
    # A fallen Corinthian capital becomes a stand in the yard.
    slab(x-181,y+184,351,57,'aa734e')
    slab(x-137,y+157,279,33,sun)
    p([(x-183,y),(x+169,y),(x+94,y+164),(x-102,y+174)],'825237')
    for j in range(2):
        for i in range(8-j):
            a=x-142+j*11+i*38;v=y+50+72*j
            c=shade(sun,G(16)-i*13)
            brush(a,v+49,a-9,v-29,26,c,.93)
            for d in range(5):
                brush(a+4,v+d*11,a+(d%2-.5)*42,v+d*11-24,9,c)
            line(a,v+37,a-8,v-3,3,chalk,.82)
    for a in [x-158,x+145]:
        oval(a,y+25,41,39,sun)
        path([(a+cos(t)*t*2.95,y+25+sin(t)*t*2.95) for t in np.arange(.1,12,.31)],6,shadow,1,.75)
    slab(x-207,y-27,417,31,sun)
    # Plaited basket.
    p([(x-126,y-123),(x+105,y-120),(x+73,y-37),(x-105,y-35)],'72401e')
    for j in range(11):
        v=y-116+j*7
        line(x-126+j*2,v,x+108-j*3,v+2,5,one(['c78138','9d5924','da9f4d']),.85,1)
    for j in range(17):
        line(x-121+13*j,y-117,x-99+10.6*j,y-39,3,shadow,.67,.46)
    oval(x-9,y-118,119,14,ink)
    arc(x-10,y-107,87,86,pi,2*pi,12,'a66b38',1,.83)
    for i in range(7):
        a=x-90+i*25
        oval(a,y-121-G(4),15,19,'d8aa74')
        oval(a-4,y-128,9,11,chalk)
    line(x-137,y-114,x+113,y-111,11,'dfa55c')
ivory='d4a06c'
def paint(k):
    if k=='tone_ground':rect(-8,-8,W+16,H+16,'a8683e')
    if k=='underpainting':
        rect(0,0,W,H,shadow)
        oval(1250,650,722,625,raw)
        p([(0,1300),(681,822),(2399,921),(2406,1368)],sun)
    if k=='block_in':
        rect(0,0,W,935,'a2b9bc')
        for _ in range(240):
            x=R(0,2160);y=R(0,853)
            line(x,y,x+R(43,764),y+G(49),R(17,126),one(['f7d6a1','fff2cd','6298b6']) if y<410 else chalk,.27,5,.26)
        for i in range(51):
            x=R(570,2180);y=R(621,824)
            rect(x,y,184,946-y,shade('b28a67',G(18)),1,4)
            p([(x-9,y),(x+82,y-R(22,67)),(x+186,y)],'ac7855')
            for j in range(4):rect(x+j*29+23,y+27,13,41,'624a43')
        for i in range(6):
            shaft(740+125*i,486,69,451,'d99f6a')
        for i in range(4):slab(663+i*175,424,179,57,sun)
        for i in range(72):
            x=R(530,1692);y=R(485,958)
            brush(x,y,x+R(160,482),y+G(19),R(23,58),chalk,.12)
        for x in [1672,1714,1774,1842,1907,1953]:
            oval(x,724,42,R(145,287),olive,.98,.19)
        for _ in range(489):
            x=R(-399,2420);y=R(909,1374)
            line(x,y,x+R(58,440),y+G(15),R(3,54),one([sun,chalk,raw,'9d663b']),.59,3)
        for i in range(16):
            for j in range(6):
                slab(-145+j*155+(i%2)*63,-48+i*74,153,76,shade('875637',G(14)))
        rect(-5,-5,452,989,ink)
        for j in range(13):
            for i in range(3):
                slab(1977+i*160+48*(j%2),j*83-9,168,84,shade('ad7753',G(23)))
        arcade(1379,569,621,483,201)
        shaft(649,485,223,558,'d09864')
        shaft(2074,463,269,574,'c18761')
        shaft(245,-212,347,1324,'785036')
        for x in [60,432,567,1987,2206]:
            for j in range(36):
                a=x+G(61);b=R(14,791)
                brush(a,b,a+G(5),b+R(18,171),R(3,26),one([shadow,ink,raw]),.48)
        for x,y,w in nicks:
            slab(x,y,w*1.53,w*.45,one([raw,'ab7044','c28e60']))
        for j in range(16):
            slab(1844+G(151),R(953,1077),R(81,253),R(42,96),one([raw,'be8051','d29b63']))
        # Heavy misused silk, its embroidered hem hanging below the rope.
        path([(313,446),(656,580),(1112,652),(1638,666),(2134,578)],5,ink)
        p([(767,597),(1077,647),(1059,937),(738,883)],'942e21')
        for i in range(31):
            u=769+i*10
            brush(u,601+1.51*i,u-28,877+1.7*i,14,one(['a63420','6d201e','cd5b2b']),.86)
        for j in range(6):
            for i in range(8):
                x=783+36*i-j*4;y=639+6*i+38*j
                path([(x-10,y),(x,y-13),(x+10,y),(x,y+13),(x-10,y)],3,'dea047')
        for y in [856,866,883]:line(739,y,1056,y+52,6,'e69f49')
        capital(516,1013)
        # Old marble urn in the light.
        slab(1384,1082,239,44,ivory)
        rect(1455,1000,98,84,ivory)
        oval(1504,948,128,109,'c28b5a')
        oval(1473,935,96,94,'f7cf90')
        oval(1503,897,144,32,sun)
        oval(1503,895,125,20,shadow)
        for i in range(17):
            u=1500+G(56);v=R(751,881)
            line(1500,901,u,v,5,olive)
            for j in range(6):
                oval(u+G(27),v+G(22),R(12,31),R(9,19),one([olive,'243a2b','62632b']),1,.16,11)
    if k=='dry':
        for _ in range(1174):
            x=R(0,W);y=R(0,H)
            line(x,y,x+R(1,63),y+G(3),R(1,6),one([ink,chalk]),.12,.75)
    if k=='glaze':
        p([(-8,-11),(834,-8),(445,1065),(985,1368),(-7,1366)],'302027',.54)
        p([(395,1078),(2324,1339),(2381,1378),(731,1360)],'351e25',.52)
        p([(2126,247),(2531,19),(2456,1356),(2196,1350)],shadow,.58)
        p([(745,331),(1833,822),(2287,1312),(984,1040)],'ffc86c',.12)
    if k=='scumble':
        for _ in range(193):
            x=R(732,1718);y=R(814,1059)
            brush(x,y,x+R(15,232),y+G(13),R(3,37),chalk,.057)
        for _ in range(162):
            t=R(3.3,5.44)
            x=1379+655*cos(t);y=569+540*sin(t)
            brush(x,y,x+G(23),y+G(31),R(3,16),chalk,.52)
    if k=='accents':
        for i in range(7):
            oval(422+i*25,883+G(4),7,9,'fff2c8',.78)
        line(391,902,626,901,9,'ae6c36')
        for j in range(12):
            u=406+18*j
            line(u,915,u+7,946,3,'e2a44d',.81)
        # Thin reflected light on the worn marble and long cast of the urn.
        p([(1515,1126),(1621,1086),(2139,1146),(2102,1171)],'51362d',.72)
        p([(1541,927),(1624,913),(1630,983),(1567,1042),(1553,1086),(1499,1085),(1512,1025)],'6d422c',.64)
        arc(1503,899,140,26,0,3.1,8,'ffdd91')
        for i in range(8):
            u=1404+24*i
            line(u,939,1500+(u-1500)*.5,1016,5,'ad703f',.7,1)
        brush(1384,1083,1583,1083,8,'fff2bc')
        for j in range(101):
            u=R(1624,1983);v=R(540,869)
            brush(u,v,u+G(8),v-R(4,52),R(4,16),one(['3a4425','9b883c','72692d']),.58)
        for x in [367,654]:
            arc(x,1038,32,31,3.4,5.81,7,chalk,.99,.89,15)
        for i in range(32):
            x=R(1400,1577);y=R(746,880)
            brush(x,y,x+R(5,32),y-12,R(4,11),'b3aa38')
        for x,y,w in nicks[::3]:line(x,y,x+w,y-3,4,chalk,.81,.78,.24)
        for x,y in [(419,983),(1399,1075),(575,502),(1988,459)]:
            brush(x,y,x+152,y+3,7,'fff2bf')
from PIL import Image,ImageDraw
scale=2
def deposit(points,c,a):
    pen.polygon([(int(x*scale),int(y*scale)) for x,y in points],fill=tuple(round(v) for v in c)+(round(255*a),))
def main():
    global pen
    ap=argparse.ArgumentParser()
    ap.add_argument('--seed',action='append',default=[])
    ap.add_argument('--set',action='append',default=[])
    ap.add_argument('--through',choices=steps)
    ap.add_argument('--out',type=Path,default=Path('picture.png'))
    opt=ap.parse_args()
    n=1;override={};amounts={k:1.0 for k in steps}
    for item in opt.seed:
        if '=' not in item:n=int(item)
        else:
            k,v=item.split('=')
            if k not in ['plan']+steps:ap.error('Unknown pass')
            override[k]=int(v)
    for item in opt.set:
        key,v=item.split('=')
        k,attr=key.split('.')
        if k not in amounts or attr!='pressure' or not 0<=float(v)<=2:ap.error('Use PASS.pressure from 0 to 2')
        amounts[k]=float(v)
    log={'picture_seed':n,'passes':[]}
    sheet=Image.new('RGB',(W*scale,H*scale))
    pen=ImageDraw.Draw(sheet,'RGBA')
    for k in ['plan']+steps:
        s=override.get(k,seed(n,k))
        lay(k,s,amounts.get(k,1))
        rec={'name':k,'seed':s}
        if k!='plan':
            proof=sheet.resize((W,H),Image.Resampling.BOX)
            if k==steps[-1]:proof=Image.fromarray(finish(np.asarray(proof),s))
            rec.update(params={'pressure':amounts[k]},digest=hashlib.sha256(proof.tobytes()).hexdigest()[:16])
        log['passes'].append(rec)
        if k==opt.through:break
    proof.save(opt.out)
    opt.out.with_suffix('.passes.json').write_text(json.dumps(log,indent=2)+'\n',encoding='utf-8')
if __name__=='__main__':main()

