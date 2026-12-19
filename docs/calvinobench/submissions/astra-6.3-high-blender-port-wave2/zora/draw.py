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
city='Zora'
W,H=2400,1350
medium='cut'
steps=['key_block','tone_block','print']
K='1b1b19';paper='f9f2db';tone='988552'
def plan():
    global vx,vy,jets
    vx,vy=1512,668
    # Each jet has its own reach and flight.
    jets=[(748,923,650),(816,927,619),(864,959,583),(926,945,556),(1038,971,526),
          (1088,956,542),(1148,933,582),(1215,944,604),(1286,917,667)]
def cut(x,y,u,v,w=4,c=K):line(x,y,u,v,w,c,1,min(.97,.16*w),.52)
def row(points,w=5,c=K):path(points,w,c,1,.59,.89)
def storefront(x,X,y,Y,top,high,bays):
    # Wall in oblique perspective. The window heads climb along the eave.
    p([(x,y),(x,top),(X,high),(X,Y)],paper)
    row([(x,y),(x,top),(X,high),(X,Y),(x,y)],9)
    for t in [.02,.084,.115,.38,.42,.938]:
        cut(x,top+t*(y-top),X,high+t*(Y-high),9 if t in [.02,.42,.938] else 4)
    for i in range(bays):
        t1=(i+.12)/bays;t2=(i+.77)/bays
        a=x+t1*(X-x);b=x+t2*(X-x)
        for f,g in [(.15,.35),(.51,.914)]:
            if x in [713,1100] and (f>.4 or i>1):continue
            j=top+f*(y-top);l=high+f*(Y-high)
            u=top+g*(y-top);v=high+g*(Y-high)
            A=j+t1*(l-j);B=j+t2*(l-j)
            C=u+t1*(v-u);D=u+t2*(v-u)
            p([(a,A),(b,B),(b,D),(a,C)],K)
            cut(a,A-9,b,B-9,7)
            cut(a,C+7,b,D+7,7)
            cut(a+(b-a)*.32,A+(B-A)*.32,a+(b-a)*.32,C+(D-C)*.32,6,paper)
            if g>.5:
                for m in range(6):
                    t=.08+m*.077
                    cut(a,A+t*(C-A),b,B+t*(D-B),3,paper)
def clock():
    x,y=875,362
    row([(564,164),(593,129),(919,158),(963,197)],18)
    row([(589,265),(770,149),(852,158)],10)
    for a in [836,911]:cut(a,165,a,235,12)
    for j in range(3):
        path([(715+cos(t)*t*3,203+sin(t)*t*3+j*3) for t in np.arange(.2,12,.37)],3,K)
    oval(x-11,y+3,173,173,K,1,.005,104)
    oval(x,y,153,155,paper,1,.003,108)
    for rad,w in [(142,5),(118,3),(110,1.7)]:
        arc(x,y,rad,rad,0,2*pi,w,K,1,.33,89)
    for i in range(60):
        t=i*pi/30
        d=118 if i%5==0 else 129
        line(x+cos(t)*d,y+sin(t)*d,x+cos(t)*138,y+sin(t)*138,7 if i%5==0 else 2.2,K)
    row([(790,325),(875,362),(921,259)],11)
    oval(x,y,14,14,K)
    oval(x,y,4,4,paper)
    for i in range(17):
        t=pi*.8+i*.067
        cut(x+159*cos(t),y+159*sin(t),x+171*cos(t),y+171*sin(t),3,paper)
def awning():
    # Broad black shop interior with a deep striped valance.
    p([(-30,409),(560,443),(543,1043),(-22,1303)],K)
    for a in range(32,552,61):
        cut(a,599,a,1244-.39*a,6,paper)
    for j in range(8):
        cut(0,796+j*44,528,758+j*27,3.1,paper)
    for u in [64,319]:
        for i in range(23):cut(u,733+14*i,u+161,727+12*i,3.4,paper)
    for a in [0,275,495]:
        p([(a,596),(a+41,593),(a+41,1285-.41*a),(a,1300-.41*a)],K)
        for t in [7,13,30]:cut(a+t,622,a+t,1256-.41*a,4,paper)
    p([(-26,83),(548,270),(717,510),(-30,641)],paper)
    for i in range(14):
        x=-40+42*i;y=87+i*13
        u=-80+56*i;v=641-9.5*i
        if i%2==0:p([(x,y),(x+42,y+13),(u+57,v-10),(u,v)],K)
        cut(x,y,u,v,3.5)
        p([(u,v),(u+56,v-9),(u+56,v+38),(u+44,v+58),(u+17,v+62),(u,v+46)],K)
        cut(u+2,v+39,u+55,v+29,3,paper)
        arc(u+29,v+27,24,25,.14,3.01,4,paper,1,.29,14)
        if i%2==0:
            for j in range(4):cut(x+4+9*j,y+22,u+10+10*j,v-17,2,paper)
    row([(-50,76),(554,260),(714,509),(-32,646)],10)
    row([(528,842),(700,525),(506,594)],12)
    for m in range(11):cut(562+m*7,722-m*12,578+m*8,674-m*11,3)
def fountain():
    oval(997,1081,361,89,K,1,.012,96)
    p([(627,938),(1357,938),(1299,1070),(1082,1133),(878,1126),(694,1073)],K)
    for i in range(61):
        t=.16+2.8*i/60
        cut(995+353*cos(t),943+93*sin(t),995+319*cos(t),1042+78*sin(t),one([2.7,6,9]),paper)
    for radius,b in [(359,951),(371,930),(335,937)]:
        oval(994,b,radius,88,K,1,.006,91)
        oval(994,b-4,radius-7,77,paper,1,.007,91)
    oval(994,929,332,62,K,1,.005,88)
    for i in range(97):
        a=R(716,1222);v=928+G(19)
        cut(a,v,a+R(3,68),v+G(3),R(1.5,5),paper)
    p([(922,940),(969,813),(969,723),(943,684),(1065,684),(1038,728),(1036,813),(1084,940)],K)
    for x in [978,986,1001,1023]:cut(x,701,x-3,921,4,paper)
    oval(1002,680,67,31,K)
    oval(1002,642,33,33,K)
    for a,b,h in jets:
        pts=[]
        for i in range(34):
            t=i/33
            pts.append((1001+(a-1001)*t+(35*sin(t*pi) if a==1038 else 0),684+(b-684)*t-4*(813-h)*t*(1-t)))
        path(pts,11,paper,1,.28,1)
        path(pts,5.4,K,1,.26,1)
        for i in range(6):
            x=a+G(9);v=b+G(6)
            cut(x,v,x+G(9),v-R(4,21),3,paper)
def distance():
    # After the water only a few structural lines survive.
    for pts in [[(1286,781),(1417,716),(1448,713)],[(1577,716),(1701,755),(1921,863)],
        [(1601,702),(1600,626),(1661,607),(1672,673)],[(1341,729),(1341,582),(1386,611)],
        [(1387,687),(1387,571),(1411,592)],[(1412,702),(1412,656),(1423,660)],[(1640,664),(1640,564),(1728,528)]]:
        row(pts,3.6)
    # Observatory and its faceted lantern.
    p([(1149,819),(1167,402),(1288,402),(1301,776)],paper)
    row([(1149,819),(1167,402),(1288,402),(1301,776)],6)
    row([(1140,411),(1224,421),(1315,411),(1317,393),(1136,393),(1140,411)],6)
    row([(1160,391),(1160,307),(1191,264),(1227,244),(1269,268),(1297,307),(1297,392)],6)
    for u in [1171,1197,1221,1256,1284]:
        row([(u,393),(u,305),(1227,245)],3)
    for v in [306,325,385,498,507]:cut(1156,v,1298,v,4)
    cut(1227,247,1227,209,5)
    for i in range(4):
        cut(1174+i*29,531,1174+i*29,597,9)
    for i in range(20):
        cut(1263,424+i*13,1295,412+i*13,3)
    # Kiosk with cut melons and open counter.
    p([(1666,741),(1675,610),(1762,555),(1871,609),(1882,795)],paper)
    row([(1650,619),(1762,555),(1894,619),(1650,619)],6)
    for x in [1680,1812,1869]:cut(x,618,x,771,6)
    row([(1665,706),(1851,720),(1873,780),(1663,748),(1665,706)],5)
    for i in range(6):
        x=1683+28*i
        arc(x,703+i*2,14,17,pi,2*pi,4,K,1,.1,11)
        cut(x-3,688+i*2,x+1,702+i*2,3)
    # The last pedestal.
    row([(1353,747),(1353,708),(1404,707),(1405,736)],4)
    row([(1358,706),(1365,679),(1363,663),(1369,654),(1367,644),(1375,638),(1382,645),(1380,655),(1386,666),(1389,700)],4)
    row([(1385,683),(1390,673),(1398,671),(1406,677),(1405,686),(1414,693),(1414,704),(1394,701)],3)
def paint(k):
    if k=='key_block':
        rect(-8,-8,W+16,H+16,paper)
        # Paving courses stop well before the harbour.
        for u in range(-1130,3150,272):
            t=R(.22,.45)
            cut(u,1393,u+(vx-u)*(1-t),vy+(1393-vy)*t,R(2,6))
        for b in [827,873,930,1005,1116,1259]:
            for i in range(4):
                a=R(-129,2220)
                cut(a,b,a+R(51,495),b+G(8),R(2,6))
        p([(2400,1043),(2395,1372),(555,1372),(868,1217),(1473,1078),(1369,1030),(1815,913)],K)
        for j in range(139):
            u=R(1213,2514);v=R(1132,1357)
            cut(u,v,u-R(6,189),v+G(6),R(1,5),paper)
        storefront(1100,1193,872,778,422,521,2)
        storefront(713,1114,990,866,234,408,4)
        storefront(-42,731,1306,982,-311,204,5)
        storefront(1904,1713,868,756,379,568,3)
        storefront(2125,1889,1023,856,82,372,3)
        storefront(2518,2120,1301,1018,-456,63,2)
        # The black corner post and return of the eave.
        p([(2398,5),(2174,132),(2173,993),(2411,1249)],K)
        for x in range(2189,2413,13):
            cut(x,140,x,984+(x-2180)*.94,R(1.7,6),paper)
        for y in range(172,934,43):cut(2170,y,2410,y-44,11)
        row([(2485,1191),(2111,997),(1883,845),(1827,821)],13)
        row([(2485,1251),(2111,1044),(1883,864),(1827,836)],6)
        distance()
        # The central wall is a light reserve against which to count the jets.
        p([(826,532),(1150,540),(1155,831),(815,934)],paper)
        for i in range(12):
            cut(831+i*2,560,827+i*2,774-i*4,2.8)
        for u in [673,689,724]:
            cut(u,478,u,942,9)
        # A wedge of roof shadow, planks and detail at the right hand corner.
        p([(2020,178),(2257,-5),(2410,-6),(2421,78),(2173,209),(2068,233)],K)
        for i in range(17):
            cut(2041+i*13,171-i*9,2091+i*14,225-i*6,4,paper)
        for i in range(15):
            cut(1917,416+i*21,2090,251+i*26,2.7)
        for a,b in [(1914,836),(2119,982)]:
            row([(a-11,b-25),(a+14,b-12),(a+14,b+9),(a-12,b)],5)
        awning();clock();fountain()
        for i in range(3):
            cut(990+6*i,707,982+i*7,889,3,paper)
        arc(1002,683,64,21,0,pi,4,paper)
        for v in [731,746,849,868]:
            oval(1004,v,49,8,K)
            cut(963,v,1041,v-1,3,paper)
        for j in range(17):
            u=1350+j*12
            cut(u,1155-j*4,u+146,1106-j*4,3,paper)
        for a,b,u,v in [(1452,985,1551,990),(1594,906,1832,907),(1498,856,1669,859),(1371,769,1446,771),(1590,795,1777,802),(1615,957,1681,1023),(1433,819,1424,863),(1474,786,1464,825)]:
            cut(a,b,u,v,3.5)
    if k=='tone_block':
        for q in [[(-9,-20),(604,-10),(704,307),(237,969),(-3,1100)],[(2460,-60),(2015,293),(1966,852),(2421,1160)],
            [(720,577),(795,604),(770,893),(416,1116)],[(126,1349),(698,1005),(1139,1106),(859,1247),(741,1354)],
            [(1154,418),(1216,419),(1203,708),(1154,718)]]:
            p(q,tone,.43)
    if k=='print':
        for i in range(352):
            x=R(-8,543);y=R(741,1037)
            cut(x,y,x+G(3),y+R(1,25),R(.7,2.3),paper)
        for i in range(167):
            x=R(2190,2412);y=R(186,979)
            cut(x,y,x+G(2),y+R(2,26),R(.51,2),paper)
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

