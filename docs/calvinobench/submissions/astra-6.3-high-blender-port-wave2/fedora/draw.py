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
city='Fedora'
W,H=2400,1350
medium='oil'
steps=['tone_ground','underpainting','dry','glaze','accents']
def grey(n):return (n+3,n+1,n-3)
def plan():
    global cases
    cases=[(974,653,45,0),(811,636,60,2),(1124,604,86,1),(609,608,108,3),(1362,569,143,2),(234,635,199,1),(1885,530,359,0)]
def base(x,y,s):
    foot=y+2.51*s
    oval(x+s*.83,foot,s*1.56,s*.14,grey(37),.76)
    for t,w,d,c in [(2.4,.64,.14,38),(2.32,.54,.09,64),(1.18,.354,1.15,48),(1.09,.507,.127,97),(.98,.58,.105,49)]:
        rect(x-w*s,y+s*t,2*w*s,d*s,grey(c))
        rect(x-w*s,y+s*t,w*s*.52,d*s,grey(c+68))
        line(x-w*s,y+s*t,x+w*s,y+s*t,s*.021,grey(191))
    for a in [-.27,-.17,.17,.29]:
        line(x+a*s,y+s*1.2,x+a*s,y+2.3*s,s*.021,grey(137 if a<0 else 31))
    oval(x,y+.987*s,.58*s,.08*s,grey(38))
def capital(x,y,s,style):
    oval(x,y,s,s,grey(154),.54,.001,128)
    oval(x,y,.957*s,.963*s,grey(203),.25,.001,112)
    oval(x,y+.492*s,.792*s,.142*s,grey(44))
    oval(x,y+.447*s,.792*s,.123*s,grey(174))
    # Miniature structures rise from separate islands of reflected stone.
    for i in range(19):
        k=R(-.71,.72);a=x+k*s;z=y+s*(.405+G(.04))
        d=s*R(.052,.138);h=R(.16,.67)*s*(1-abs(k)*.75)
        if style==1 and i%3==0:h*=1.82
        rect(a-d*.5,z-h,d,h,grey(R(113,205)))
        rect(a+d*.1,z-h,.42*d,h,grey(76))
        p([(a-d*.6,z-h),(a-d*.17,z-h-d*.52),(a+d*.58,z-h)],grey(83))
        for j in range(3):
            rect(a-d*.3,z-h*.8+j*h*.26,.15*d,h*.13,grey(43))
    if style in [0,3]:
        oval(x,y-.16*s,.273*s,.316*s,grey(98))
        for i in range(6):
            arc(x,y-.16*s,s*(.04+i*.039),.318*s,pi,2*pi,.009*s,grey(190),.87,.21,13)
        rect(x-.027*s,y-.53*s,.054*s,s*.09,grey(82))
        line(x,y-.635*s,x,y-.48*s,s*.012,grey(63))
        rect(x-.32*s,y-.15*s,.64*s,.58*s,grey(216))
        for i in range(7):
            u=x+s*(-.268+i*.09)
            rect(u,y-.044*s,.05*s,.45*s,grey(53))
            oval(u+.025*s,y-.04*s,.025*s,.034*s,grey(49))
        for b in [-.15,.026,.28,.41]:
            line(x-.34*s,y+b*s,x+.34*s,y+b*s,s*.033,grey(245))
    elif style==2:
        for i in range(5):
            u=x+s*(i*.159-.324);v=y-(.38-.057*i)*s
            rect(u,v,.086*s,y-v+.35*s,grey(62))
            oval(u+.045*s,v,.125*s,.09*s,grey(209))
    for j in range(3):
        arc(x,y+.48*s,.783*s,(.076+j*.056)*s,.05,3.07,s*.013,grey(219))
def paint(k):
    if k=='tone_ground':rect(-4,-4,W+10,H+10,grey(122))
    if k=='underpainting':
        p([(0,0),(2400,0),(1355,396),(635,388)],grey(64))
        p([(0,0),(654,355),(654,825),(0,1124)],grey(99))
        p([(1336,361),(2400,-49),(2400,1189),(1336,835)],grey(83))
        rect(635,353,719,479,grey(156))
        for x,y,w,h,c in [(718,379,503,465,83),(745,388,450,455,198),(780,398,378,429,40),(836,448,282,343,152),(892,468,182,304,69),(926,508,110,251,189)]:
            rect(x,y,w,h,grey(c))
            line(x,y,x,y+h,10,grey(c+31))
        for v in [367,388,396,410]:
            line(-21,(v-338)*4,640,v,16,grey(186))
            line(1342,v,2400,(v-403)*6+117,19,grey(47))
        # Tall north window with distant grey rooftops.
        for x,w,t,b in [(7,296,23,923),(343,150,144,865),(527,75,256,791)]:
            rect(x,t,w,b-t,grey(227))
            for i in range(15):
                u=R(x,x+.87*w);v=b-R(.18,.46)*(b-t)
                rect(u,v,.14*w,b-v,grey(R(131,194)))
                p([(u,v),(u+.07*w,v-36),(u+.14*w,v)],grey(91))
            for u in (x,x+w,x+w*.57):line(u,t,u,b,14,grey(53))
            for v in [t+(b-t)*f for f in [.32,.69,1]]:
                line(x,v,x+w,v,11,grey(75))
        for i in range(367):
            x=R(1380,2410);y=R(0,971)
            line(x,y,x+G(6),y+R(28,315),R(3,52),grey(R(36,137)),.29,2)
        for x in [1397,1553,1781,2156,2324]:
            v=334-(x-1397)*.349
            for d,c,w in [(0,49,72),(-30,147,13),(29,40,9)]:
                line(x+d,v,x+d,1204,w,grey(c),.9,1)
        p([(-50,1135),(763,766),(1175,766),(2470,1136),(2470,1450),(-42,1428)],grey(149))
        for i in range(17):
            line(963,742,-3368+i*575,1392,4,grey(62),.8)
        for y in [807,845,908,1004,1148,1342]:line(0,y,W,y,6,grey(61),.83)
        for x,y in [(0,1119),(393,947),(663,822)]:
            p([(x,y),(x+166,y-84),(x+1318,y+171),(x+957,y+214)],grey(227),.58)
        for _ in range(129):
            x=R(0,W);y=R(1033,1354)
            brush(x,y,x+R(34,398),y+G(9),R(3,29),grey(one([82,213])),.147)
        for x,y,s,t in cases:
            base(x,y,s);capital(x,y,s,t)
    if k=='dry':
        for _ in range(1434):
            x=R(0,W);y=R(0,H)
            line(x,y,x+R(3,77),y+G(4),R(1,14),grey(one([28,225])),.053,1)
    if k=='glaze':
        for x,y,s,t in cases:
            for i in range(6):
                arc(x,y,(.97-i*.035)*s,(.97-i*.035)*s,4.91,7.31,s*.068,'092663',.22-i*.022,.29,55)
            oval(x,y,s*.978,s*.978,'052f8c',.438,.0009,135)
            oval(x-.043*s,y+.019*s,.919*s,.914*s,'2f89e1',.20,.001,124)
            arc(x,y,s*.953,s*.953,.22,2.61,.05*s,'09285d',.66,.3,61)
    if k=='accents':
        for x,y,s,t in cases:
            for rad,a,b,w,c in [(1,0,6.29,.012,50),(.976,3.31,5.56,.014,255),(.924,.73,2.96,.019,226),(.865,4.15,5.3,.007,246)]:
                arc(x,y,rad*s,rad*s,a,b,s*w,grey(min(252,c)),.83,.14,80)
            arc(x,y,.71*s,.71*s,3.08,4.59,.124*s,grey(238),.118,.43,34)
            if t==0:
                for i in range(6):
                    u=x+s*(-.194+i*.09)
                    line(u,y-.074*s,u,y+.412*s,.013*s,grey(246),.65,.38)
            for i in range(3):
                a=x+s*(-.773+.131*i)
                v=y-s*(.468+.09*i)
                p([(a,v),(a+.106*s,v-.094*s),(a+.045*s,v+.157*s),(a-.049*s,v+.23*s)],grey(251),.79)
            arc(x,y,.835*s,.842*s,.03,.73,.032*s,grey(236),.81,.21,24)
            oval(x-.73*s,y-.426*s,.022*s,.045*s,grey(250))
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

