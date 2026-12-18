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
    elif medium=='cyan':
        # Exposure of the sensitised ground. The physical mask keeps the white.
        v=z.mean(2)
        v=map_coordinates(v,np.array([np.arange(H)[:,None]+pulp*.35,np.arange(W)[None,:]+dust*.38],dtype='f'),order=1,mode='nearest')
        feather=blur(v,2.5)
        v=np.where(v<164,.57*v+.43*feather,v)
        depth=np.linspace(0,1,H,dtype='f')[:,None]**1.64
        light=v/255
        z=np.stack([9+depth*7,34+depth*55,72+depth*70],2)
        z=z*(1-light[:,:,None])+np.array([245,247,234],dtype='f')*light[:,:,None]
        noise=dust*3.45+pulp*1.4+f(47)*1.81+f(130,8)*1.94
    elif medium=='cut':
        # Carbon is opaque over the ochre impression. Preserve paper in uncut spaces.
        lum=z.mean(2)
        black=np.clip((142-lum)/44,0,1)
        z=z*(1-black[:,:,None])+np.array([24,24,21],dtype='f')*black[:,:,None]
        z=bend(z,dust*.34+f(3)*.38,pulp*.41)
        grain=f(1,28)
        noise=2*dust+1.36*pulp+black*(7*grain+f(3,16)*4+76*(grain+dust*.76>2.74))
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
city='Thekla'
W,H=1600,2560
medium='cyan'
steps=['coat','mask','star_masks','expose']
def plan():
    global decks,pulleys
    decks=[(46,1564,338,105,11),(568,1901,399,97,8),(1127,1423,394,118,11),
        (894,1722,287,84,11),(196,2081,678,153,5)]
    pulleys=[(984,664,1127),(1382,604,1289),(1246,628,923)]
def bar(x,y,u,v,w,val=248,soft=0):
    if soft:
        for d in [4,2]:
            line(x,y,u,v,w+d*soft,val,.15,.36,1)
    line(x,y,u,v,w,val,.98,.36,1)
def rig(x,y,u,v,depth,width,intensity):
    # Truss with alternating diagonal braces.
    n=max(2,int(hypot(u-x,v-y)/depth))
    bar(x,y,u,v,width,intensity)
    bar(x,y+depth,u,v+depth,width*.83,intensity)
    for j in range(n):
        a=x+(u-x)*j/n;b=y+(v-y)*j/n
        bar(a,b+depth*(j%2),a+(u-x)/n,b+(v-y)/n+depth*(1-j%2),width*.56,intensity)
        bar(a,b,a,b+depth,width*.33,intensity)
def mast(x,y,w,h,q):
    for d in [0,w,w*.36]:bar(x+d,y,x+d,y+h,8,q)
    n=int(h/(w*1.27))
    for j in range(n):
        b=y+h*j/n
        bar(x,b,x+w,b,5,q)
        bar(x,b+(j%2)*h/n,x+w,b+(1-j%2)*h/n,5,q)
def ladder(x,y,u,v,w,q,blurred=0):
    bar(x,y,u,v,6,q,blurred);bar(x+w,y,u+w,v,6,q,blurred)
    n=int(hypot(x-u,y-v)/26)
    for i in range(n):
        a=x+(u-x)*i/n;b=y+(v-y)*i/n
        bar(a-3,b,a+w+3,b,4,q,blurred)
def hoist():
    mast(411,818,108,1720,234)
    rig(136,805,1477,565,79,11,249)
    p([(415,770),(464,465),(521,748)],234)
    p([(437,708),(465,528),(502,700)],3)
    for x,y in [(137,808),(275,779),(927,668),(1475,563)]:
        bar(464,468,x,y,4,246)
    for i in range(7):
        rect(153+i*24,879-4*i,21,107,214)
    rect(523,823,106,89,248)
    for i in range(3):rect(535+29*i,832,21,37,7)
    bar(388,911,628,911,13)
    for x,y,b in pulleys:
        bar(x,y,x+2,b,3,236)
        bar(x+11,y,x+8,b,2,213)
        oval(x+6,b,12,15,249)
        arc(x+5,b+21,12,16,-.33,4.62,4,231)
    # A smaller crane hanging in slings, clear of the catwalks.
    bar(995,1151,791,1234,4,231)
    bar(995,1151,1141,1290,4,231)
    rig(675,1214,1212,1304,43,7,242)
    mast(865,1293,57,214,240)
    path([(679,1221),(898,1146),(1208,1303)],4,233)
    bar(898,1146,892,1254,9)
    rect(931,1307,54,43,237)
    for i in range(3):rect(938+14*i,1313,10,19,14)
    for j in range(4):rect(1130+16*j,1330+j*2,12,62,208)
    bar(717,1267,719,1517,3)
    p([(706,1513),(731,1513),(718,1553)],245)
def scaffold(x,y,w,d,n,val,soft):
    for u in np.arange(x,x+w+4,w/4):
        bar(u,y+G(43)-65,u+G(12),2541,R(5,14),val,soft)
    for i in range(n):
        b=y+i*d
        bar(x-19,b,x+w+9,b+G(6),8,val,soft)
        for a in np.arange(x,x+w,w/2):
            bar(a,b,a+w/2,b+d,4,val,soft)
            if i%3==0:bar(a,b+d,a+w/2,b,4,val,soft)
        if i%3==1:
            for t in [5,10,16,22]:bar(x-19,b+t,x+w+10,b+t,3.1,val,soft)
            for a in np.arange(x,x+w,31):bar(a,b,a,b-36,3,val)
            bar(x-19,b-37,x+w+9,b-37,3,val)
def paint(k):
    if k=='coat':
        rect(-7,-7,W+15,H+17,255)
        rect(53,79,1497,2412,2)
        for i in range(360):
            x=R(41,1550)
            line(x,38+15*sin(x*.009)+G(7),x+G(7),2487+G(8),R(4,27),3,.86,2,.64)
        for x in (51,1546):
            for i in range(43):
                u=x+G(14)
                line(u,R(32,1836),u+G(6),R(1920,2527),R(1,12),R(2,51),.88,2)
    if k=='mask':
        for x,y,w in [(89,1321,212),(1175,1534,304),(665,1811,206)]:
            scaffold(x,y,w,113,11,72,2)
        mast(1270,941,79,1512,122)
        rig(1064,1008,1501,803,54,7,141)
        path([(1084,1005),(1312,776),(1501,808)],3,123)
        bar(1312,778,1312,897,7,139)
        hoist()
        for x,y,w,d,n in decks:scaffold(x,y,w,d,n,one([181,219,241]),0)
        # Swags of rope and the uneven crossing on the upper level.
        for i in range(9):
            x=R(80,966);u=R(1040,1512);y=R(1492,2257);v=y+G(99)
            path([(x+t*(u-x),y+t*(v-y)+t*(1-t)*R0) for R0 in [R(88,583)] for t in np.linspace(0,1,41)],2.8,one([126,235]))
        rig(272,1663,1129,1587,43,7,235)
        for u in range(280,1131,53):
            b=1663-(u-272)*.089
            bar(u,b,u,b-65,4)
        bar(267,1598,1127,1522,3)
        ladder(275,2370,604,1631,60,254)
        ladder(1100,2286,1202,1651,52,221)
        ladder(1350,1732,1421,1306,35,193,1)
        ladder(130,1711,210,1278,35,92,2)
        ladder(690,2480,838,2065,69,238)
        for x in range(61,1540,59):
            y=R(2242,2389)
            bar(x,y,x+G(9),2490,R(35,58),R(68,179),1)
        for j in range(41):
            u=R(91,1504)
            bar(u,2314+G(23),u+G(3),2482,R(2,11),one([58,89,121,179]),1)
        bar(66,2372,1535,2328,21,249)
        bar(411,2481,773,2020,25,252)
        bar(1488,2455,1074,1823,22,243)
    if k=='star_masks':
        for _ in range(2003):
            x=R(65,1534);y=R(61,1581)
            if y>1151 and R()<.6:continue
            w=.75+R()**5*3.2
            oval(x,y,w,w*R(.82,1.15),R(158,255),1,.13,9)
        for _ in range(1044):
            x=R(64,1531);y=659-x*.35+G(126)
            if 62<y<1131:
                w=R(.61,1.84);oval(x,y,w,w,R(111,250),1,.11,8)
    if k=='expose':
        rect(-5,2521,1620,45,255)
        for i in range(69):
            x=R(33,1567)
            line(x,2472+G(10),x+4,2532,R(3,35),247,.89,1.4)
        for i in range(88):
            u=R(72,1526);v=R(114,2409)
            line(u,v,u+G(2),v+R(34,151),R(2,13),14,.04,.9)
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

