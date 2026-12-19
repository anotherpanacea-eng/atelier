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
city='Dorothea'
W,H=2400,1350
medium='block'
steps=['key_block','sky','canals','banners','desert']
black='293b40';paper='f5e9cf';sand='dba85e';sea='308e79';sienna='b64227'
def plan():
    global canals,towers,gates,flags,districts
    canals=[('north',1.05),('north',2.22),('east',1.05),('east',2.22)]
    towers=[(.57,.11),(2.72,.22),(.442,2.52),(2.988,2.59)]
    gates=[.16,.55,.89,1.66,2.06,2.48,3.0]
    districts=[(1.17*i,1.17*j) for j in range(3) for i in range(3)]
    flags=[(100,633,190,1),(642,726,139,0),(858,916,142,1),(1738,775,106,1),(1912,645,183,0),(2264,797,142,1),(1244,748,79,1)]
    assert len(canals)==len(towers)==4 and len(gates)==7 and len(districts)==9
def xy(a,b):
    return 1201+(a-1.67)*(391+93*b),346+b*171
def patch(a,b,w,d,c,alpha=1):
    p([xy(a,b),xy(a+w,b),xy(a+w,b+d),xy(a,b+d)],c,alpha)
def house(x,y,d):
    w=7.8+d*2.1
    h=R(9,20)+d*2
    rect(x-w,y-h,2*w,h,one(['efdcb4','e6cf9d','fff3d7']))
    rect(x+w*.31,y-h,w*.71,h,'a2947a')
    p([(x-w-2,y-h),(x-2,y-h-w*.63),(x+w+2,y-h)],one(['724837','685349',black,'997051']))
    rect(x-w*.57,y-h*.66,w*.31,h*.59,black)
    if R()<.42:line(x-w,y-h,x-w,y,1.1,black)
def spire(x,y,h,w):
    p([(x-w,y),(x-w*.68,y-h),(x+w*.66,y-h),(x+w,y)],paper)
    p([(x-.05*w,y),(x+.14*w,y-h),(x+w*.66,y-h),(x+w,y)],'869799')
    p([(x+.51*w,y),(x+.46*w,y-h),(x+w*.66,y-h),(x+w,y)],'495c62')
    path([(x-w,y),(x-w*.68,y-h),(x+w*.66,y-h),(x+w,y),(x-w,y)],4,black)
    for f in [.18,.36,.53,.71,.88,.93]:
        v=y-h*f;q=w*(1-.32*f)
        line(x-q,v,x+q,v,3.1,black)
        line(x-q,v+4,x+q,v+4,3,paper)
    for f in [-.55,-.21,.24]:
        line(x+w*f,y,x+.70*w*f,y-h,2.6,'fefbe5')
    v=y-h
    rect(x-.9*w,v-28,1.8*w,32,black)
    for j in range(6):rect(x-.79*w+j*.27*w,v-26,w*.115,21,'fff4cd')
    p([(x-w,v-30),(x,v-55),(x+w,v-30)],'546971')
    line(x,v-51,x,v-91,3,black)
    oval(x,v-91,5,5,sand)
def gate(x,y):
    rect(x-69,y-97,138,104,'b9905e')
    rect(x-63,y-97,111,101,'e3bf83')
    for a in range(-69,69,23):rect(x+a,y-111,14,19,black)
    rect(x-73,y-99,145,11,black)
    oval(x,y-36,35,39,black)
    rect(x-35,y-34,70,47,black)
    arc(x,y-36,42,47,pi,2*pi,4,black)
    p([(x-31,y),(x+32,y),(x+54,y+85),(x-50,y+85)],'a26839')
    for i in range(10):
        line(x-32-i*2,y+i*9,x+32+i*2,y+i*9,2,black)
    for a,b in [(-48,-52),(48,54)]:
        line(x+a,y-73,x+b,y+85,3,black)
        line(x+a,y-75,x+a,y-9,5,black)
        oval(x+a,y-71,7,7,black)
def wheel(x,y,d):
    for rad in [d,d*.86,d*.14]:arc(x,y,rad,rad,0,2*pi,5,black,1,.34,58)
    for i in range(14):
        t=i*pi/7
        line(x,y,x+d*cos(t),y+d*sin(t),3.8,black)
def paint(k):
    if k=='key_block':
        rect(-5,-6,W+10,H+13,paper)
        for x in range(-130,2600,154):
            p([(x-173,401),(x+R(-42,85),R(258,351)),(x+264,404)],'ccb58a',.85)
        patch(0,0,3.34,3.34,'bda577')
        count=0
        for a,b in districts:
            patch(a,b,1,1,paper)
            for j in range(15):
                for i in range(20):
                    x,y=xy(a+.025+.0496*i,b+.067+j*.0655)
                    house(x+G(.9),y,b+j*.068);count+=1
        assert count==2700
        for direction,v in canals:
            for t in (v-.047,v+.118):
                x,y=xy(t,0) if direction=='north' else xy(0,t)
                u,b=xy(t,3.34) if direction=='north' else xy(3.34,t)
                line(x,y,u,b,5,black)
        for (a,b),ht,w in zip(towers,[208,174,423,382],[29,31,51,45]):
            spire(*xy(a,b),ht,w)
        for i in range(3):
            x,y=xy(i*1.17,3.34)
            rect(x,848,704,97,'d6b377')
            for j in range(32):
                rect(x+j*22,840,14,16,black)
                for z in range(4):line(x+j*22,862+z*20,x+j*22+20,862+z*20,2,'86674c')
            line(x,850,x+705,850,6,black)
            line(x,936,x+704,936,9,black)
        for a in gates:gate(*xy(a,3.34))
        for x,y,d in [(484,962,53),(583,970,39),(1533,955,44),(1828,931,31)]:wheel(x,y,d)
        for x,y,w,t in flags:
            line(x,y,x,995,5,black)
            oval(x,y-7,7,7,black)
    if k=='sky':
        for y in range(-4,338,3):
            rect(-5,y,W+14,3.5,'367784',.72*((340-y)/344)**1.31)
        for _ in range(42):
            x=R(-300,W);y=R(50,271)
            line(x,y,x+R(90,611),y+G(5),R(2,21),paper,.25,2,.16)
    if k=='canals':
        for direction,v in canals:
            holes=[]
            if direction=='north':patch(v-.039,.004,.164,3.51,sea,.93)
            else:
                # Reserve the metal where the higher towers cross the green block.
                first,last=xy(.008,v)[0],xy(3.337,v)[0]
                for (aa,bb),h,w in zip(towers[2:],[423,382],[51,45]):
                    xx,yy=xy(aa,bb)
                    dx=w*(1-.32*(yy-xy(0,v)[1])/h)
                    holes.append((xx-dx+1,xx+dx-1))
                for low,high in [(first,holes[0][0]),(holes[0][1],holes[1][0]),(holes[1][1],last)]:
                    if high>low:rect(low,xy(0,v-.031)[1],high-low,24.8,sea,.92)
            for _ in range(63):
                t=R(.02,3.31)
                x,y=xy(v+R(-.03,.08),t) if direction=='north' else xy(t,v+R(0,.09))
                if all(x+19<lo or x>hi for lo,hi in holes):line(x,y,x+R(2,23),y+G(.7),1.8,paper,.66)
    if k=='banners':
        for x,y,w,i in flags:
            x+=4;y+=3
            p([(x,y),(x+.31*w,y-13),(x+w*.63,y+9),(x+w,y-9),(x+w*.78,y+31),(x+w*.91,y+.31*w),
               (x+.57*w,y+.36*w),(x+.23*w,y+.26*w),(x,y+w*.34)],sienna if i else 'e99f23',.96)
            line(x+4,y+5,x+.34*w,y-6,5,paper,.77)
        for a,b in towers:
            x,y=xy(a,b)
            oval(x,y-8,3,3,black)
    if k=='desert':
        p([(-10,942),(2411,944),(2410,1390),(-10,1377)],sand,.38)
        for _ in range(562):
            x=R(-240,2460);y=R(966,1356)
            line(x,y,x+R(4,273),y+G(4),R(.6,5),one([paper,'a67341']),.32,1.05,.15)
        p([(1164,1004),(1224,1003),(1127,1092),(1141,1130),(1528,1376),(907,1366),(983,1210),(1018,1117)],'fff2d4',.93)
        for a in [0,54]:
            path([(1171+a,1014),(1033+a,1123),(1120+a*2,1236),(1160+a*4,1359)],5,'bb8148',.75,1.19)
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

