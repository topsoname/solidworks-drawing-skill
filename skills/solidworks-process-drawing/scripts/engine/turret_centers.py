"""与视图方向无关的节圆、中心线和角向定位。使用真实入口圈和孔系中心核准各成员。"""
from math import hypot,radians,degrees,cos,sin,atan2,dist
from itertools import groupby
from turret_reproject import dot,dif,unit
from collections import defaultdict

def direction(angle):
    a=radians(angle)
    return cos(a),sin(a)

def along(center,angle,length):
    x,y=direction(angle)
    return center[0]+length*x,center[1]+length*y

def ray(center,angle,lo,hi):
    return (*along(center,angle,lo),*along(center,angle,hi))

def span(a,b,before=0.,after=0.):
    v=unit(dif(b,a))
    return a[0]-v[0]*before,a[1]-v[1]*before,b[0]+v[0]*after,b[1]+v[1]*after

def pitch_circles(patterns,views):
    for p in patterns:
        candidates=[]
        for k,q in views.items():
            if q.meta['type']in (2,3):continue
            if dot(q.a[2:9:3],p['normal'])<.99999:continue
            c=q.project(p['center'])[:2];radius=p['diameter']/2.
            depth=q.project(p['center'])[2]
            hits=[]
            for member in p['members']:
                mouths=[]
                for i in q.ids([member]):
                    g=q.edges[i]
                    if g[1]!='c' or g[5]<359.95:continue
                    local=q.local([g[2],g[3],g[6]])
                    if abs(local[2]-depth)>.01 or abs(dist(local[:2],c)-radius)>.003:continue
                    mouths.append((i,local[:2],g[4]))
                if len(mouths)!=1:break
                j,xy,diam=mouths[0]
                hits.append(dict(face=member,edge=j,center=xy,diam=diam,
                                 angle=round(degrees(atan2(xy[1]-c[1],xy[0]-c[0]))%360,4)%360))
            if len(hits)==len(p['members']):
                candidates.append(dict(k=k,center=c,radius=radius,holes=sorted(hits,key=lambda e:e['angle'])))
        if len(candidates)!=1:raise ValueError(('节圆没有唯一的入口视图',p['center'],p['members']))
        yield candidates[0]

def aligned_holes(centers,gap=8.,minimum=2,axis=0):
    """同排同列共用点画线，gap 为视图局部坐标中的实体延伸量。"""
    groups=defaultdict(list)
    for p in centers:groups[round(p[1-axis],3)].append(p)
    for c,group in groups.items():
        if len(group)<minimum:continue
        group.sort(key=lambda p:p[axis])
        if dist(group[0],group[-1])<.001:continue
        yield span(group[0],group[-1],gap,gap),group
