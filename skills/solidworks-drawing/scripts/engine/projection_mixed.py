"""Assign a shuffled tray of entire visible + hidden drawings to wire models.

The supplied spatial polylines are real edges, including hidden edges.
Every sharp edge must be present in the corresponding orthographic view.
Silhouette, aspect ratio and projected intervals are checked in both
directions. A wire assignment alone does not verify individual line styles.
"""
from math import dist
from projection_intervals import number, _trace_line
from projection_frame import AXES
from section_planes import _uv
from pairing_graph import solve


def _name(tag):
    if not isinstance(tag,str) or not tag or tag!=tag.strip():raise ValueError('每组须有唯一文字编号')
    return tag


def _paths(raw,n):
    if not isinstance(raw,list) or not raw:raise ValueError('登记完整轮廓及隐藏边')
    pts=[]
    for path in raw:
        if not isinstance(path,list) or len(path)<2:raise ValueError('每段折线给出全部端点')
        poly=[]
        for p in path:
            if not isinstance(p,(list,tuple)) or len(p)!=n:raise ValueError('核对点的坐标维数')
            q=tuple(map(number,p))
            if poly and dist(poly[-1],q)<1.e-10:raise ValueError('连续端点重合')
            poly.append(q)
        pts.append(poly)
    return pts


def _outline(polys,view=None):
    seq=[[_uv(p,view) if view else p for p in path] for path in polys]
    points=[p for path in seq for p in path]
    a,b=[tuple(map(f,zip(*points))) for f in (min,max)]
    scale=max(y-x for x,y in zip(a,b))
    if min(y-x for x,y in zip(a,b))<1.e-9:raise ValueError('退化视图不能按图幅缩放')
    def at(p):return [(t-o)/scale for t,o in zip(p,a)]
    return at(b),[dict(a=at(x),b=at(y),visible=True)
                  for path in seq for x,y in zip(path,path[1:]) if dist(x,y)>scale*1.e-10]


def _covers(a,b,t):
    if dist(a[0],b[0])>2*t:return False
    for edge in a[1]:
        if dist(edge['a'],edge['b'])<=2*t:raise ValueError('有短边无法区分，核对线段或计算分辨率')
        if any(r['state']=='missing' for r in _trace_line(edge,b[1],t)):return False
    return True


def _mapped(reference,lines):
    pts=[p for group in reference for p in group]
    lo,hi=[tuple(map(f,zip(*pts))) for f in (min,max)]
    k=max(b-a for a,b in zip(lo,hi))
    def at(p):return [(t-o)/k for t,o in zip(p,lo)]
    return [[at(p) for p in row] for row in lines]


def _faces(lines,view,regions,eps):
    from auxiliary_transfer import _ring
    if regions is None:return []
    source=[[_uv(p,view) for p in row] for row in lines]
    axis=AXES[view][2]
    def depth(p):return p[abs(axis)-1]*(1 if axis>0 else -1)
    high=max(depth(p) for row in lines for p in row)
    scale=max(max(t)-min(t) for t in zip(*(p for row in source for p in row)))
    def near(p):return abs(depth(p)-high)<=eps*scale
    rim=[[_uv(a,view),_uv(b,view)] for row in lines for a,b in zip(row,row[1:]) if near(a) and near(b)]
    traces=[dict(a=a,b=b,visible=True) for a,b in _mapped(source,rim)]
    rings=[]
    for row in _paths(regions,3):
        if not all(near(p) for p in row):raise ValueError('实面须在当前视向最靠前的支承平面上')
        pts=_ring(_mapped(source,[[_uv(p,view) for p in row]])[0],eps)
        edges=[dict(a=a,b=b,visible=True) for a,b in zip(pts,pts[1:]+pts[:1])]
        if (not _covers(([1,1],edges),([1,1],traces),eps) or
                any(_enters(e,edges,eps) for e in traces)):
            raise ValueError('所选实面缺边或内部另有实体棱线')
        rings.append(edges)
    return rings


def _enters(seg,edges,eps):
    from center_pattern import _crossings
    a,b=seg['a'],seg['b']
    h=dist(a,b)
    if h<=2*eps:return False
    d=[(y-x)/h for x,y in zip(a,b)]
    def interior(x,y):
        hit=False
        for edge in edges:
            (u,v),(s,t)=edge['a'],edge['b']
            if (min(u,s)-eps<=x<=max(u,s)+eps and min(v,t)-eps<=y<=max(v,t)+eps and
                abs((s-u)*(y-v)-(t-v)*(x-u))<=eps*dist((u,v),(s,t))):return False
            if (v>y)!=(t>y) and x<u+(s-u)*(y-v)/(t-v):hit=not hit
        return hit
    cuts=sorted([0.,h]+[t for t in _crossings(a,d,edges) if 0<t<h])
    return any(interior(*(p+v*(l+r)/2 for p,v in zip(a,d)))
               for l,r in zip(cuts,cuts[1:]) if r-l>2*eps)


def evaluate(job):
    if set(job)-{'id','kind','models','views','panels','resolution','front_patches','visible_samples'}:
        raise ValueError('未知的视图配对字段')
    views=job.get('views',['F','U','L'])
    models=job.get('models')
    panels=job.get('panels')
    eps=number(job.get('resolution',1.e-6))
    if (not isinstance(views,list) or not views or any(_name(k) not in AXES for k in views)
            or len(views)!=len(set(views)) or not isinstance(models,dict) or not models
            or not isinstance(panels,dict) or not panels or not 0<eps<=.001):
        raise ValueError('指定同一组基本视向、模型棱线、候选整图和相对分辨率')
    drawings={_name(tag):_outline(_paths(p,2)) for tag,p in panels.items()}
    walls=job.get('front_patches',{})
    visible=job.get('visible_samples',{})
    if (not isinstance(walls,dict) or set(walls)-set(models) or
            any(not isinstance(v,dict) or set(v)-set(views) for v in walls.values()) or
            not isinstance(visible,dict) or set(visible)-set(panels)):
        raise ValueError('实面和实线须指明对应模型、视向及候选图')
    traces={}
    for k,raw in visible.items():
        src=_mapped(_paths(panels[k],2),_paths(raw,2))
        marks=[dict(a=a,b=b,visible=True) for row in src for a,b in zip(row,row[1:])]
        if not _covers((drawings[k][0],marks),drawings[k],eps):
            raise ValueError('实线样段不在对应候选图上')
        traces[k]=marks
    matches={}
    for tag,data in models.items():
        lines=_paths(data,3)
        for v in views:
            shape=_outline(lines,v)
            covers=_faces(lines,v,walls.get(tag,{}).get(v),eps)
            matches[_name(tag),v]=[i for i,d in drawings.items() if
                                   _covers(shape,d,eps) and _covers(d,shape,eps)
                                   and not any(_enters(e,r,eps) for r in covers for e in traces.get(i,()))]
    out=solve(matches,drawings)
    free=set(out['may_omit'])
    choices=out['possible']
    issues=[]
    if out['cardinality']!=len(matches):issues.append('incomplete_correspondence')
    if len(out['fixed'])<out['cardinality']:issues.append('ambiguous_assignment')
    if len(drawings)>out['cardinality']:issues.append('extra_drawings')
    return dict(issues=issues,scope='wire_correspondence',matched=out['cardinality'],
                rows=[dict(model=t,view=v,candidates=choices[t,v],may_omit=(t,v) in free,
                           panel=out['fixed'].get((t,v))) for t,v in matches],
                unused_candidates=out['may_remain'])
