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
city='Hypatia'
W,H=1600,2560
medium='oil'
steps=['ground','wet_white','dry','glaze','accents']
green='124339';lichen='a3ac42';shadeLeaf='132e2b';rose='b74e64';blush='fad7c5';cream='fffae1';gold='f4bb43'
def plan():
    global blooms,echo,branches
    # A branch above the viewer, then its own smaller foreshortened image.
    blooms=[(31,322,153),(229,229,123),(354,414,99),(545,164,168),
        (656,362,109),(823,328,73),(1024,133,105),(1094,391,91),
        (1330,274,67),(164,673,108),(413,807,117),(572,642,74),
        (809,720,61),(1472,595,92),(1554,397,78),(81,956,73)]
    echo=[(39,1681,118),(215,1826,96),(367,1658,94),(529,1894,126),
        (666,1700,86),(847,1745,67),(988,1947,79),(1100,1689,70),
        (1290,1804,53),(137,1416,75),(423,1304,98),(583,1440,56),
        (796,1367,49),(1451,1502,70),(1547,1669,61),(68,1175,55)]
    branches=[([(-43,5),(163,271),(436,429),(770,414),(1020,321),(1348,302)],74),
        ([(-63,246),(133,516),(215,703),(438,833),(632,723),(812,746)],55),
        ([(416,426),(536,317),(583,140),(686,-51)],32),
        ([(783,407),(944,298),(1032,112)],24), ([(1704,214),(1527,388),(1436,549),(1452,664)],54)]
def leaf(x,y,a,b,w,c):
    # Draw the blade between two veins. One edge catches the sky.
    d=max(.01,hypot(a-x,b-y));u=(b-y)/d*w;v=(x-a)/d*w
    left=[];right=[]
    for i in range(11):
        t=i*.1;m=sin(pi*t)**.76
        xx=x+t*(a-x);yy=y+t*(b-y)
        left.append((xx+u*m*.47+G(.8),yy+v*m*.47))
        right.append((xx-u*m*.57,yy-v*m*.57+G(.84)))
    p(left+right[::-1],c)
    p(left+[(x,y)],shade(c,34),.62)
    line(x,y,a,b,1.6,'e5ce64',.68,.21,.22)
def flower(x,y,s,dim=False):
    # Outer recurved tepals cradle a few taller cups.
    for i,turn in enumerate([-.98,.88,-.3,.29,.06,-.68,.66,-.23,.42]):
        u=x+s*(turn+G(.081));v=y-s*(1.53-.91*abs(turn)+G(.11))*(.74 if i>4 else 1)
        w=s*R(.193,.324);tint=R(.66,.94)
        left=[];right=[]
        for j in range(14):
            t=j/13;f=sin(t*pi)**.63*t**.31
            a=x+(u-x)*(t**1.31);b=y+(v-y)*t
            dx=w*f;dy=(u-x)*f*.28
            left.append((a+dx,b+dy));right.append((a-dx,b-dy))
        mid=[((a+c)*.5,(b+d)*.5) for (a,b),(c,d) in zip(left,right)]
        col=mix(rose,cream,tint)
        if dim:col=mix(col,'347782',.28)
        p(left+right[::-1],mix(rose,col,.74))
        p(left+mid[::-1],col)
        path(left[6:],s*.034,cream,.88,.43)
        for _ in range(4):
            j=int(R(5,13));f=R(.1,.95)
            line(x,y,mid[j][0]*f+right[j][0]*(1-f),mid[j][1]*f+right[j][1]*(1-f),s*.023,rose,.34,.27,.16)
    oval(x,y,s*.115,s*.073,green)
def garden():
    rect(-5,-5,W+10,1064,'69bbc7')
    for _ in range(255):
        x=R(-476,1522);y=R(0,952)
        line(x,y,x+R(65,551),y+G(32),R(16,154),one(['fff5d3','f7f0c8','90d6e4']),R(.06,.33),3,.47)
    p([(0,723),(319,611),(655,695),(805,674),(1201,571),(1634,807),(1617,1076),(0,1057)],'79a796')
    # A single glancing tip of the citadel above the hedge.
    for x,y,w in [(938,733,220),(1113,681,98),(1222,742,212),(1143,550,63)]:
        rect(x,y,w,348,'e5c486')
        rect(x+w*.66,y,w*.34,350,'907255')
        p([(x-8,y),(x+w*.46,y-w*.31),(x+w+12,y)],'9c6943')
        for a in np.arange(x+6,x+w-4,21):rect(a,y+26,8,29,'403a36')
    p([(1137,550),(1174,429),(1211,549)],'5e695d')
    line(1175,428,1175,396,3,shadeLeaf)
    oval(1175,425,7,8,gold)
    for i in range(22):
        x=R(2,W);y=R(706,918)
        oval(x,y,28,R(106,209),one(['366044','40674a','536f38']),1,.069)
    rect(-6,894,W+12,166,green)
    for _ in range(2270):
        x=R(-12,W);y=R(812,1043)
        oval(x,y+G(20),R(5,34),R(5,23),one(['233e24','48672b','799738','a3ac42','687d2d']) if y<913 else one(['375a29',green,'163c32']),.88,.21,10)
    for i in range(45):
        a=i*37
        rect(a,1034,36,20,one(['ded18c','e3b76b','b79c60']),1,1)
def lagoon():
    rect(-4,1054,W+8,1520,'218baf')
    for _ in range(599):
        x=R(-330,W);y=R(1055,2561)
        line(x,y,x+R(56,431),y+G(6),R(4,86),one(['7ad6d4','54b4c2','174996','1a77a1','0a6379']),R(.21,.73),2,.23)
    for i in range(616):
        x=R(-245,W);y=R(1055,1242)
        line(x,y,x+R(11,161),y+G(3),R(2,24),one(['74a15b','1e4936','1d7166','275a44','7cb45f']),.74,1)
    for x,y,w in [(1132,1440,72),(1151,1543,43),(1029,1318,221)]:
        rect(x,1214,w,y-1214,'d3bc77',.61,5)
    for a in [1158,1180]:rect(a,1483,9,29,'2d5857',.84)
    for a in range(1036,1116,18):rect(a,1274,7,24,'304c48',.79)
    p([(1146,1533),(1171,1655),(1197,1536)],'43696c',.9)
    path([(-64,1933),(231,1811),(392,1672),(786,1666),(966,1719),(1291,1811)],43,'235256',.95,3)
    path([(-16,1841),(124,1561),(219,1402),(433,1280),(679,1397),(865,1378)],27,'265052',.95,2)
    for x,y,s in echo:
        for _ in range(6):
            u=x+G(55);v=y+G(26)
            leaf(u,v,u+G(104),v+G(93),R(16,41),one(['12595c','2e8067','0b4d52']))
        # A pale lower cup, separately posed and broken along the water.
        for i in [-1.04,.99,-.29,.34,-.74,.62,.1]:
            a=x+s*(i+G(.071));b=y+s*R(1.16,1.57)*(1-.5*abs(i))
            w=R(.18,.34)*s
            q=[(x,y),(x+(a-x)*.39+w,y+.51*(b-y)),(a+w*.79,b-s*.16),(a+G(4),b),
               (a-w*.67,b-s*.15),(x+(a-x)*.41-w,y+.52*(b-y))]
            p(q,one(['f4d6bc','f6e9d6','f2c6be','dda39d']),.91)
            path(q[:4],s*.03,'ffe6cb',.92,.5)
            line(x,y,a,b,3,'ca7770',.63,.52,.17)
        for j in range(8):
            a=x+G(s*.53);b=y+s*R(0,1.18)
            line(a,b,a+R(8,72),b+G(.88),R(1,7),'328498',.92)
    path([(1557,1563),(1481,1509),(1447,1531),(1527,1729),(1640,1793)],17,'164847',.78,3)
    for _ in range(1151):
        x=R(-60,W);y=R(1054,1958)
        line(x,y,x+R(2,124),y+G(1.6),R(.72,4),one(['8cdbd1','155984','f5e6b9']),.71,.47,.23)
    for _ in range(68):
        x=R(-43,1650);y=R(2060,2582)
        oval(x,y,R(13,160),R(21,83),one(['ae9259','677858','3c5142','2e624f']),.91,.15,19)
    for _ in range(69):
        x=R(0,W);y=R(1895,2430);w=R(18,77)
        path([(x+sin(i*.61)*w+4*i,2581-i*(2581-y)/24) for i in range(25)],R(4,17),one(['909d41','668b32','2d693f']),.81,1)
def paint(k):
    if k=='ground':rect(-3,-3,W+7,H+7,'fffdf3')
    if k=='wet_white':
        garden();lagoon()
        for pts,w in branches:
            for i,(a,b) in enumerate(zip(pts,pts[1:])):
                brush(*a,*b,w*(1-i/len(pts)),shadeLeaf,1)
                line(*a,*b,w*.11,'886544',.8,1.6)
        path([(1607,163),(1554,423),(1471,596)],21,shadeLeaf)
        path([(1334,271),(1188,309),(1099,386)],11,shadeLeaf)
        for x,y,s in blooms:
            line(x,y,x+G(39),y+R(29,116),9,shadeLeaf)
            for j in range(11):
                u=x+G(35);v=y+G(20)
                leaf(u,v,u+G(s*1.21),v+G(s*.99),R(24,68),one(['0e4c3b','245232','486831','204939','0b3731']))
        for x,y,s in blooms:flower(x,y,s)
    if k=='dry':
        for _ in range(680):
            x=R(0,W);y=R(1012,2294)
            line(x,y,x+R(3,47),y+G(1),R(.7,3),cream,.27)
    if k=='glaze':
        for j in range(34):
            y=1600+28*j
            p([(-10,y+G(11)),(598,y+G(32)),(1281,y+G(37)),(1610,y-23),(1612,2580),(-12,2580)],'002720',.05)
    if k=='accents':
        for x,y,s in blooms:
            for _ in range(6):
                u=x+G(.13*s);v=y-.4*s+G(6)
                line(u,v,u+G(8),v-R(4,17),3,gold)
        for _ in range(125):
            a=R(0,W);b=R(1063,1450)
            line(a,b,a+R(5,38),b+G(2),R(1,3),cream,.87)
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

