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
title='Armilla'
W,H=2048,2048
medium='watercolour'
steps=['mask','wash','dry','pipes','unmask','body_colour']
ink='284859'; teal='397c80';patina='70aba3';paper='fffef6';ochre='bd8054'
def plan():
    global pools,threads
    # x,y, half-length, head height, post position, foreground pipe diameter
    pools=[(197,935,103,660,97,15),(766,630,145,259,912,21),(1644,511,118,206,1524,19),
      (1860,1472,164,961,2016,28),(361,1678,215,1115,163,32),(1194,1205,308,493,1480,44),
      (993,1984,145,1690,847,19)]
    threads=[]
    for x,y,w,h,u,d in pools:
        sx=x+.15*w
        for _ in range(24):
            q=r(-1,1)
            a=sx+q*.18*w
            b=x+w*.15+q*.64*w+g(5)
            threads.append((a,h+8,b,y-3,r(1.0,3),q))
def porcelain(x,y,w):
    h=w*.63
    P([(x-w,y-3),(x+w,y-3),(x+.83*w,y+.54*h),(x+.65*w,y+.8*h),(x+.4*w,y+.94*h),(x-.6*w,y+.85*h),(x-.78*w,y+.71*h)],'89b5ba')
    P([(x-w,y),(x+.77*w,y),(x+.57*w,y+h*.56),(x+.19*w,y+h*.76),(x-.58*w,y+h*.73),(x-.73*w,y+h*.61)],'d3e2da')
    P([(x-w,y),(x-.46*w,y),(x-.53*w,y+.65*h),(x-.74*w,y+.55*h)],'fff9df')
    for _ in range(18):
        k=r(-.69,.68)
        brush(x+k*w,y+3,x+k*w*.83,y+h*r(.32,.79),r(2,24),'f8f7e9',r(.12,.46))
    ellipse(x,y,w*1.02,w*.12,'fbf8e5',1,.014,48)
    ellipse(x,y,w*.93,w*.077,'649c9d',1,.022,45)
    ellipse(x-.08*w,y+4,w*.77,w*.05,'b4d5c6')
    path([(x-w,y),(x-.78*w,y+.66*h),(x-.62*w,y+.85*h),(x+.4*w,y+.95*h),(x+.65*w,y+.8*h),(x+.84*w,y+.55*h),(x+w,y)],w*.014,ink,.69,1.15)
    arc(x,y,w*1.03,w*.12,0,pi,w*.024,'618f98',.72)
def pipe(x,y,u,v,d):
    path([(x,y),(u,v)],d,ink,.96,d*.025)
    nx=(v-y)/max(1,hypot(u-x,v-y));ny=(x-u)/max(1,hypot(u-x,v-y))
    for k,c,w in [(-.07,teal,.72),(-.19,patina,.43),(-.32,'e6d6a4',.117)]:
        brush(x+d*nx*k,y+d*ny*k,u+d*nx*k,v+d*ny*k,d*w,c,.82,.045)
    if abs(y-v)>d*3:
        for z in np.arange(min(y,v)+d,max(y,v),d*10):
            for a,b in [(0,ink),(3,ochre),(.46*d,ink),(.54*d,patina)]:
                L(x-.7*d,z+a,x+.68*d,z+a,.22*d,b,.92)
def paint(k):
    if k=='mask':
        box(-8,-8,W+16,H+16,paper)
        for a,h,b,y,d,q in threads:L(a,h,b,y,d,'d0ccb4',.33)
        for x,y,w,*_ in pools:arc(x,y,w,w*.1,0,pi,6,'ddd7be')
    if k=='wash':
        box(-5,-5,W+10,H+10,'a8d2df')
        for _ in range(620):
            x=r(-200,2250);y=r(-180,2160)
            c=pick(['2672a7','387ead','75b8cb','4b92bc']) if y<780+x*.35+g(160) else pick(['f9d4ab','fff6d9','f1ede0','caddd9'])
            L(x,y,x+r(137,788),y-r(24,189),r(73,324),c,r(.07,.24),9,.21)
        for x,y,w in [(310,541,520),(517,1255,840),(1523,1585,900),(1685,837,359)]:
            for _ in range(60):
                a=x+g(w*.33);b=y+g(w*.114)-.19*(a-x)
                ellipse(a,b,r(45,203),r(15,85),'fffbea',r(.04,.15),.113)
    if k=='dry':
        for _ in range(980):
            x=r(0,W);y=r(0,H)
            L(x,y,x+r(13,160),y-r(3,34),r(2,32),pick(['f3e4c8','417da1']),.056,2,.18)
    if k=='pipes':
        for x in [268,443,578,1043,1117,1322,1728,1925]:
            top=r(409,1760)
            L(x,2115,x,top,r(4,13),'487a89',.57)
            for i in range(4):
                v=r(top,2010);u=x+r(-200,180)
                path([(x,v),(u,v+g(7)),(u,v-66)],6,'527d85',.64)
                if i%2==0:porcelain(u,v-85,43)
        for x,y,w,h,u,d in pools:
            sx=x+w*.15
            pipe(u,2105,u,h-2*d,d)
            pipe(u,h-2*d,sx,h-2*d,d*.63)
            pipe(sx,h-2*d,sx,h,d*.51)
            ellipse(u,h-2*d,d*.57,d*.57,teal)
            pipe(x,y+w*.48,x,y+w*.91,d*.55)
            pipe(x,y+w*.91,u,y+w*.91,d*.57)
            P([(sx-d*.36,h-d),(sx+d*.36,h-d),(sx+.23*w,h),(sx-.23*w,h)],teal)
            ellipse(sx,h,w*.232,d*.23,ink)
            L(sx-.21*w,h-4,sx+w*.22,h-5,d*.11,ochre)
            porcelain(x,y,w)
            # Short taps and porcelain stopcocks.
            ax=x-.71*w;v=y-.22*w
            path([(ax,y),(ax,v),(ax+w*.18,v),(ax+w*.18,v+13)],d*.39,ink)
            ellipse(ax,v-8,d*.44,d*.18,ochre)
        pipe(912,966,827,966,12)
        ellipse(783,956,58,92,ink)
        ellipse(783,956,51,85,ochre)
        ellipse(783,956,46,80,'a8d1d2')
        brush(756,993,798,909,17,'fff6e3')
        L(770,1007,810,926,4,'f9f7ee')
    if k=='unmask':
        for x,y,w,*_ in pools:
            arc(x,y,w,w*.114,.24,2.9,w*.03,paper)
            L(x-w*.82,y+w*.15,x-w*.68,y+w*.31,5,paper)
        for a,h,b,y,d,q in threads:
            for i in range(5):
                t=i/5;f=t+r(.08,.2)
                L(a+(b-a)*t,h+(y-h)*t,a+(b-a)*f,h+(y-h)*f,d,paper,r(.69,1),.31,.4)
            for _ in range(7):
                t=r()
                ellipse(a+t*(b-a)+g(4),h+t*(y-h),r(.8,2.6),r(1,5),paper)
    if k=='body_colour':
        for x,y,w,*_ in pools:
            if x in [1194,766,361]:
                u=x-w*.24 if x!=766 else x+w*.35
                ellipse(u,y-.095*w,w*.071,w*.098,'bd7454')
                ellipse(u-w*.022,y-.154*w,w*.081,w*.073,'51372c')
                if x==766:
                    brush(u,y-w*.16,u+w*.18,y-.011*w,.104*w,'663d26')
                elif x==361:
                    brush(u-w*.02,y-.15*w,u-w*.13,y+.01*w,w*.1,'311e1d')
                else:
                    ellipse(u-w*.078,y-.212*w,w*.04,w*.045,'53382d')
                    path([(u+.05*w,y-.05*w),(u+.2*w,y-.17*w),(u+.16*w,y-.23*w)],.041*w,'d38a5a')
                brush(u-w*.08,y-w*.041,u+w*.17,y-.026*w,w*.067,'e79c68')
            for _ in range(55):
                ellipse(x+g(.32*w),y+g(.031*w),r(1.4,6.3),r(1,5),paper,r(.57,1))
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

