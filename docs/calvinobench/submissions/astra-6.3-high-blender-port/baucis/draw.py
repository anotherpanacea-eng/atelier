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
title='Baucis'
W,H=1600,2560
medium='backlit oil'
steps=['tone_ground','underpainting','block_in','dry','glaze','scumble','accents']
cream='fff6d6';gold='e8ac41';fir='152f30';moss='56653c';grape='412f55';sap='949344'
def plan():
    global pillars,boughs,shafts
    pillars=[(431,1912,538,5),(986,2123,919,12),(1337,1654,1241,6)]
    boughs=[(-28,1834,183,803,44),(201,1890,283,1081,33),(329,1779,217,55,26),
        (1251,1714,1441,507,54),(1447,1845,1507,-8,47),(1559,1993,1313,765,65)]
    # Polygons of light retained between the projected joists.
    shafts=[[(943,1583),(1167,1604),(978,1703),(751,1676)],
        [(688,1717),(928,1741),(672,1888),(382,1821)],
        [(303,1863),(616,1933),(270,2123),(-55,2004)],
        [(1245,1620),(1371,1642),(1214,1743),(1079,1710)],
        [(1020,1764),(1167,1797),(952,1964),(759,1906)],
        [(690,1966),(882,2024),(513,2302),(376,2205)],
        [(1276,1828),(1531,1893),(1368,2136),(1054,1997)],
        [(998,2072),(1312,2221),(1054,2572),(658,2360)]]
def leaf(x,y,w,c,a=.93):
    h=w*r(.23,.77);v=g(.53)*w
    P([(x-w*.74,y-v*.6),(x-w*.28,y-h*.7),(x+w*.39,y+v*.29-h*.38),
       (x+w*.81,y+v*.62),(x+w*.33,y+v*.39+h*.51),(x-w*.42,y-v*.4+h*.47)],c,a)
def clump(x,y,m,s,n,palette):
    for _ in range(n):
        a=x+g(s);b=y+g(s*.69)
        leaf(a,b,m*r(.36,1.79),pick(palette),r(.55,1))
def blade(x,y,u,v,w,c):
    brush(x,y,u,v,w,c,.95,.056)
    L(x-w*.38,y,u-w*.38,v,max(1,w*.11),tint(c,51),.75,1)
def target(p):
    a,b,c,d=p
    s=r(.04,.96);t=r(.05,.95)
    return [((1-s)*a[i]+s*b[i])*(1-t)+((1-s)*d[i]+s*c[i])*t for i in range(2)]
def paint(k):
    if k=='tone_ground':
        box(-10,-10,W+24,H+22,'b47647')
    if k=='underpainting':
        box(-5,-5,W+15,1699,'f6e7be')
        for _ in range(290):
            x=r(-150,1620);y=r(-101,1576)
            c=pick(['abc7b5','f5e7b8','e1dcc4','99aca3']) if y<830 else pick(['e9c976','fdf4c8','c8c990'])
            L(x,y,x+g(140),y+r(53,401),r(16,201),c,.31,6,.47)
        for _ in range(290):
            x=r(-161,1600);y=r(1580,2700)
            L(x,y,x+r(31,414),y+g(36),r(47,171),pick([moss,sap,gold,'c87b32','c5994d','765130']),.77,5,.3)
        for _ in range(94):
            x=r(-160,1642)
            L(x,1675,x+g(130),r(665,1450),r(5,34),pick(['ad9d65','7e9474','b8b580']),.48,1.4)
        for _ in range(64):
            clump(r(-10,W),r(1006,1650),34,89,48,['d3c87c','7a8755','9c9e54','9fa472','e4d080'])
    if k=='block_in':
        for i in range(32):
            x=r(-63,1636)
            if 545<x<1021:continue
            blade(x,r(1628,1853),x+g(205),r(317,1164),r(11,25),pick(['786d45','71754a','486142']))
        for x,y,u,v,w in boughs:
            blade(x,y,u,v,w,fir)
            for j in range(6):
                t=r(.25,.97);a=x+(u-x)*t;b=y+(v-y)*t
                c=a+g(208);d=b-r(167,538)
                path([(a,b),(a+(c-a)*.68,b-126),(c,d)],w*r(.13,.49),fir,.94,1.5,.47)
                clump(c,d,36,104,46,[moss,'60723e','173d31','425335',sap])
        for _ in range(84):
            x=pick([r(-48,338),r(1281,1690)]);y=r(0,1825)
            clump(x,y,44,106,63,[fir,moss,'336044','294b36','223e34','525331'])
        for x,y in [(340,715),(369,669),(1127,915),(1318,517),(54,1377),(1509,1431),(332,1381)]:
            for _ in range(5):
                clump(x+g(76),y+g(118),27,83,63,[gold,'d5a530','c47627','f6d062','a48225'])
        for _ in range(130):
            x=r(-50,1660);y=r(1556,2680)
            clump(x,y,21+(y-1500)*.018,94,47,[fir,'405434','8c712b','ad7b30',moss,'d8a849'])
        # Three poles at different depths. One ladder extends into high vapour.
        for x,y,u,w in pillars:
            L(x,y,u,-70,w,'352931',1,.37,1)
            L(x+w*.37,y,u+w*.37,-70,2,'cd7438',.88,.39)
            ellipse(x,y,2*w,w*.93,fir)
        for x in [942,975]:
            L(x,2114,x-59,-16,4,'352a2c',.98,.29,1)
        for i in range(72):
            t=i/72
            L(940-59*t,2108-2121*t,979-59*t,2107-2121*t,3,'392f2c',.99,.25)
        for i in range(86):
            x=r(36,1571);y=r(7,661)
            L(x-171,y,x+298,y-r(12,109),r(27,122),cream,.199,6,.22)
        for _ in range(110):
            x=r(110,1485);y=r(-90,346)
            L(x-285,y,x+202,y-r(14,107),r(46,144),cream,.213,8,.31)
    if k=='dry':
        for _ in range(980):
            x=r(0,W);y=r(1405,2570)
            L(x,y,x+r(4,33),y+g(7),r(1,4),pick([cream,grape,moss]),.23,.61)
    if k=='glaze':
        P([(-36,1542),(974,1542),(1614,1603),(1624,2606),(-25,2602)],'311e47',.52)
        # Oblique bars cross the direction of the natural shadows.
        for a,b,u,v,w in [(1139,1565,-67,2207,57),(1456,1590,212,2564,106),
                           (1610,1771,1036,2633,133),(246,1811,1644,2148,72),
                           (-6,2022,1235,2661,78)]:
            L(a,b,u,v,w,'211c39',.58,2,1)
        for _ in range(420):
            leaf(r(-25,W),r(1615,2621),r(9,45),pick([fir,'352d49','594064','653d3e']),.57)
    if k=='scumble':
        for p in shafts:
            P(p,'ffcb5a',.41)
            for i in range(198):
                x,y=target(p)
                c=pick(['ffdc7b','e9a336','c68128','f7cb42','c3bd54','877326','ffe595'])
                leaf(x,y,r(7,36),c,r(.46,.92))
            for i in range(17):
                x,y=target(p)
                brush(x,y,x+r(12,43),y+g(11),r(5,18),cream,.48)
        for _ in range(544):
            x=pick([r(110,557),r(1110,1525)]);y=r(483,1591)
            leaf(x,y,r(3,16),pick([gold,cream,'ffc845']),r(.36,.83))
    if k=='accents':
        for x,y,u,w in pillars:
            t=1425
            L(x,y,x+(u-x)*(y-t)/(y+70),t,w,'3a2425',.97,.2,1)
            L(x,y,x-161,y+101,7,'261e2e',.89,.75,.61)
            ellipse(x,y,w*1.4,w,'201a26')
        for u in [942,975]:
            L(u,2114,u-19,1428,4,'37232b',.94,.28,1)
        for i in range(24):
            t=i/72
            L(940-59*t,2108-2121*t,979-59*t,2107-2121*t,3,'32232a')
        for x,y in [(143,2270),(1534,2370),(793,2471),(453,2175),(1385,2073),(188,2502)]:
            for j in range(8):
                u=x+g(129);v=y-r(67,233)
                L(x,y,u,v,4,fir,.95,.82,.31)
                for i in range(6):
                    t=r(.22,1)
                    a=x+t*(u-x);b=y+t*(v-y)
                    leaf(a,b,r(19,45),pick(['254337','485636','182e2d','627243']))
                    L(a-12,b,a+11,b-3,1.9,'e9b04d',.84)
        # Overhanging fern banks break the far edge of the projected shade.
        for x,y in [(45,1512),(227,1576),(457,1542),(1410,1602),(1554,1530)]:
            clump(x,y,38,79,97,[fir,moss,'635733','3d482c','443739'])
            for j in range(19):
                u=x+g(95);v=y-r(55,219)
                L(x,y+21,u,v,r(2,7),fir,.92,.66,.26)
                for i in range(7):
                    t=r(.18,1)
                    a=x+t*(u-x);b=y+t*(v-y)
                    leaf(a,b,r(10,29),pick([moss,'496133','253729','9a812a','996326']))
                    L(a-9,b,a+12,b-6,2,gold,.82,.3)
        for p in shafts:
            for i in range(28):
                x,y=target(p)
                L(x,y,x+r(3,23),y-r(2,9),r(3,7),cream,.96,.88,.33)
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

