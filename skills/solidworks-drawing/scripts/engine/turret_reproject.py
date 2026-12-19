"""把工程意图还原为模型平面坐标，并在新建视图中按真实投影、截面深度及邻面选取。
CAD 对象只在本轮有效。不给未找到的几何创建覆盖尺寸或静态尺寸文本。
"""
from math import dist,hypot,cos,sin,radians,degrees,atan2,pi,isfinite
from collections import defaultdict,Counter
from itertools import product

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def dif(a,b):
    return tuple(x-y for x,y in zip(a,b))

def unit(p):
    d=hypot(*p)
    if not d:raise ValueError('零长度')
    return tuple(x/d for x in p)

def normal(p):
    return -p[1],p[0]

def intkeys(m):
    return {int(k):v for k,v in m.items()}

def _same(a,b,t=.001):
    return a is not None and b is not None and len(a)==len(b) and dist(a,b)<t

def _trimmed(q):
    return sorted(x for x in q if x>=0)

def _endpoints(v):
    return [tuple(v[2:4]),tuple(v[4:6])] if v[1]=='l' else [tuple(v[j][:2]) for j in (7,8)]

def _side(v):
    return [tuple(v[8]),tuple(v[9])] if v[1]=='l' else [tuple(v[9])]

class Projection:
    def __init__(self,meta,geos,adj):
        self.meta=meta
        self.a=meta['mat']
        self.scale=self.a[12]
        self.uv=tuple(t*1000 for t in self.a[9:12])
        self.edges=intkeys(geos)
        self.adj=intkeys(adj)
        self.elements={}
        for i,g in self.edges.items():
            u,v=map(self.local,_endpoints(g))
            axis=unit(dif(v,u)) if g[1]=='l' and dist(u,v)>.0005 else None
            c=self.local(g[2:4]) if g[1]=='c' else None
            self.elements[i]=(c,u,v,axis)

    def local(self,p):
        return tuple(round((p[j]-self.uv[j])/self.scale,6) for j in range(min(len(p),3)))

    def paper(self,p):
        return tuple(round(p[j]*self.scale+self.uv[j],6) for j in range(min(len(p),3)))

    def project(self,p):
        return tuple(round(dot(self.a[j:9:3],p),6) for j in range(3))

    def ids(self,faces):
        active=set(faces)
        return [i for i,t in self.adj.items() if active.intersection(t) and i in self.elements]

    def signature(self,i):
        g=self.edges[i]
        c,u,v,axis=self.elements[i]
        z=[g[6]] if c is not None else [g[6],g[7]]
        depths=sorted(round((h-self.uv[2])/self.scale,3) for h in z)
        return dict(t=g[1],ends=sorted([u,v]),circle=(c,g[4],g[5]) if c else None,
                    depth=depths,xyz=sorted(_side(g)),adj=_trimmed(self.adj[i]))

    def locate(self,sig,*,only3d=False,atol=.006):
        """匹配完整边。截断边还需单独判断轮廓含义。"""
        found=[]
        for i,e in self.edges.items():
            if sig['t']!=e[1]:continue
            q=self.elements[i]
            if sig['circle']:
                if dist(sig['circle'][0],q[0])>atol or abs(sig['circle'][1]-e[4])>atol:continue
                if abs(sig['circle'][2]-e[5])>.03:continue
            elif not all(_same(a,b,atol)for a,b in zip(sig['ends'],sorted(q[1:3]))):continue
            other=self.signature(i)
            if not _same(sig['depth'],other['depth'],atol*3):continue
            if not all(_same(a,b,atol) for a,b in zip(sig['xyz'],other['xyz'])):
                if only3d or sig['t']=='c' or sig['adj'] or other['adj']:continue
            if sig['adj']and other['adj']!=sig['adj']:continue
            found.append(i)
        return found

    def terminal(self,tangent,station,anchor,*,mode='any',target=None,required=(),tol=.002):
        """优先用真实孔中心与法向轮廓，顶点只表示真正的端点。"""
        arr=[]
        required=set(required)
        for i,(c,u,v,axis) in self.elements.items():
            adj=_trimmed(self.adj[i])
            if required and not required.intersection(adj):continue
            entry=self.edges[i]
            def accept(pt,tag,order,penalty=0.):
                if abs(dot(pt,tangent)-station)>tol:return
                if mode=='hole' and c is None:return
                if mode=='line' and tag!='line':return
                if mode=='point'and tag!='point':return
                gap=dist(pt,anchor)
                score=(0 if i==target else 1,order+penalty+min(gap,250)*.16,gap,i)
                arr.append((score,dict(edge=i,p=pt,type=tag,faces=adj,gap=round(gap,3))))
            if c:
                du=dif(u,c);dv=dif(v,c)
                if dist(u,v)>.001 and abs(dot(normal(du),dv))<.003 and abs(dot(unit(dif(v,u)),tangent))<.00003:
                    a=unit(dif(v,u))
                    along=max(0.,min(dist(u,v),dot(dif(anchor,u),a)))
                    near=(u[0]+along*a[0],u[1]+along*a[1])
                    accept(near,'line',1.)
                else:accept(c,'circle',0,0 if entry[5]>=359.95 else 10)
            elif axis and abs(dot(axis,tangent))<.00003:
                length=dist(u,v)
                along=max(0.,min(length,dot(dif(anchor,u),axis)))
                near=(u[0]+along*axis[0],u[1]+along*axis[1])
                accept(near,'line',1.4)
            if (not c or entry[5]<359.95) and (not axis or abs(dot(axis,tangent))>.00003):
                for j,p in enumerate((u,v)):
                    last=len(arr)
                    accept(p,'point',9)
                    if len(arr)>last:arr[-1][1]['end']=j
        return [item for score,item in sorted(arr,key=lambda q:q[0])]

    def line_at(self,point,direction,*,tol=.003):
        return [i for i,(c,u,v,ax) in self.elements.items()
                if ax and abs(dot(normal(direction),ax))<.00002 and
                 abs(dot(normal(direction),dif(point,u)))<tol]

    def center_at(self,point,diam=None,*,tol=.004):
        return [i for i,(c,u,v,ax) in self.elements.items()
                if c and dist(point,c)<tol and (diam is None or abs(diam-self.edges[i][4])<tol)]

def old_anchor(row,source,angle=None):
    """从界线反解测量方向及真实起算点，旧图的注解位置只用于限定区域。
    候选点必须来自实物，标称值和实际投影必须闭合。
    """
    if row['type']!=2 or not row['line']:return
    if angle is None:
        trial=row['text'][0][-1]
        hits=[r for a in dict.fromkeys([trial,0.,pi/2.]) if (r:=old_anchor(row,source,a))]
        return min(hits,key=lambda el:el[2])if hits else None
    normaldir=unit((round(cos(angle),7),round(sin(angle),7)))
    lines=[(source.local(q[:2]),source.local(q[2:]))for q in row['line']]
    val=row['value']
    station=[]
    for j,(a,b)in enumerate(lines):
        d=dif(b,a)
        if hypot(*d)<1.e-5:continue
        if abs(dot(d,normaldir))<.002:
            station.append((0,j,dot(a,normaldir),a))
        if abs(dot(d,normal(normaldir)))<.002:
            for p in (a,b):station.append((1,j,dot(p,normaldir),p))
    for rank in [0,1]:
        for j,t in enumerate(station):
            for s in station[j+1:]:
                if max(t[0],s[0])!=rank or abs(abs(t[2]-s[2])-val)>.004:continue
                return normaldir,[t[3],s[3]],rank

def realedge(value):
    return type(value)==int

def resolve_pair(row,old,new,targets):
    axis=old_anchor(row,old)
    if not axis:return None
    d,points,rank=axis
    wanted=[]
    for t in targets:
        if realedge(t) and t in old.edges:
            ids=new.locate(old.signature(t))
            wanted.append(ids[0]if len(ids)==1 else None)
        else:wanted.append(None)
    options=[]
    for j,pt in enumerate(points):
        exact=wanted[j]if j<len(wanted)else None
        choices=new.terminal(d,dot(pt,d),pt,target=exact)
        options.append(choices[:6])
    if not all(options):return dict(d=d,points=points,options=options,wanted=wanted,rank=rank)
    a,b=(q[0]for q in options)
    if d[0]*d[0]>.999999:kind='h'
    elif d[1]*d[1]>.999999:kind='v'
    else:kind='a'
    err=abs(abs(dot(dif(a['p'],b['p']),d))-row['value'])
    if a['type']!='line'and b['type']!='line'and kind=='a':
        err=abs(dist(a['p'],b['p'])-row['value'])
    result=dict(d=d,points=points,options=options,wanted=wanted,rank=rank,err=round(err,6))
    if err<.0015 and a['edge']!=b['edge']:
        result.update(kind=kind,targets=[a,b])
    return result

def corresponds(a,b,atol=.00002):
    return abs(a.scale)>0 and abs(b.scale)>0 and all(abs(x-y)<atol for x,y in zip(a.a[:9],b.a[:9]))

def key_for(curve):
    return (curve['edge'],curve.get('end')) if curve['type']=='point' else curve['edge']
