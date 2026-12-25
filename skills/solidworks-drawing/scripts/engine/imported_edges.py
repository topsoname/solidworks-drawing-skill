"""Preserve real topology of imported analytic cylinders with surface curves.

SW can expose a closed circular rim as a parameter-space curve (3006).
Such an edge can identify a wall, but in SW 2021 it is not necessarily a
diameter target. Measure its two actual generators in a longitudinal cut.
"""
from math import atan2, dist, hypot, isfinite, pi, tau


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def _cross(a,b):
    return [a[j-2]*b[j-1]-a[j-1]*b[j-2] for j in range(3)]


def _normal(f):
    p=f['props']
    length=hypot(*p[3:6])
    if not isfinite(length) or not length>0:return
    return [x/length for x in p[3:6]]


def _seam(i,face,e,match,call,get):
    """Discard a seam only when both coedges return to this exact cylinder."""
    peers=get(e,'GetCoEdges',call)
    if not peers or len(peers)!=2:return False
    for co in peers:
        loop=get(co,'GetLoop',call)
        if loop is None or match(get(loop,'GetFace',call))!=i:return False
    cp=get(e,'GetCurveParams3',call)
    cr=get(e,'GetCurve',call)
    if not cp or not cr:return False
    n=_normal(face)
    if not n:return False
    a,b=call(cp.StartPoint),call(cp.EndPoint)
    if not a or not b or dist(a,b)<1.e-6:return False
    u=[x*1000-y for x,y in zip(a,face['props'][:3])]
    v=[x-y for x,y in zip(a,b)]
    if (hypot(*_cross(v,n))>1.e-8 or
            abs(hypot(*_cross(u,n))-face['props'][6])>.0002):return False
    from turret_scan import straight_section
    return int(call(cr.Identity))==3001 or straight_section(cr,cp,call)


def _ring(cr,cp,f,call):
    """Verify a complete turn around the *known* cylinder, never fit a guessed circle."""
    n=_normal(f)
    if not n:return
    a,b=call(cp.StartPoint),call(cp.EndPoint)
    if not a or not b or dist(a,b)>1.e-8:return
    radius=f['props'][6]/1000.
    if not radius>1.e-6:return
    origin=[v/1000. for v in f['props'][:3]]
    off=_dot([x-y for x,y in zip(a,origin)],n)
    center=[x+t*off for x,t in zip(origin,n)]
    lo,hi=call(cp.UMinValue),call(cp.UMaxValue)
    prev=None
    total=0.
    if not isfinite(hi-lo) or not hi>lo:return
    for j in range(17):
        point=cr.Evaluate2(lo+j*(hi-lo)/16.,0)
        if not point or len(point)<3 or not all(map(isfinite,point[:3])):return
        arm=[x-y for x,y in zip(point[:3],center)]
        if abs(hypot(*arm)-radius)>2.e-7 or abs(_dot(arm,n))>2.e-7:return
        if j in (0,16) and dist(a,point[:3])>2.e-7:return
        if prev is not None:
            angle=atan2(_dot(_cross(prev,arm),n),_dot(prev,arm))
            if not .001<abs(angle)<pi/2 or angle*total<0:return
            total+=angle
        prev=arm
    if abs(abs(total)-tau)<1.e-5:return center,n,radius


def evidence(index,cr,cp,pair,faces,project,call,vector):
    """Read-only outline on a view without any usable analytic edge."""
    if not cp or not cr or int(call(cr.Identity))!=3006:return
    cylinders=[faces[j] for j in pair if j>=0 and faces[j]['code'][0]==4002]
    if len(cylinders)!=1:return
    r=_ring(cr,cp,cylinders[0],call)
    if not r:return
    center,n,radius=r
    a,b=project(call(cp.StartPoint)),project(call(cp.EndPoint))
    x,y,z=project(center)
    return [index,'c',x,y,round(2000*radius,5),360.,z,a,b,vector(center),'section_only']


def classify(i,faces,ends,pairs,match,call,get):
    """Return original edge proxies paired with model neighbours, except proven seams."""
    face=faces[i]
    good=[]
    for e,pair in zip(ends,pairs):
        if (i in pair and len(pair)==2 and all(j in (-1,i) for j in pair)
                and _seam(i,face,e,match,call,get)):
            continue
        good.append((e,pair))
    if len(good)==2:
        rims=[]
        for e,pair in good:
            if len(pair)!=2 or i not in pair:break
            other=next((j for j in pair if j>=0 and j!=i),None)
            if other is None or faces[other]['code'][0]!=4001:break
            cr=get(e,'GetCurve',call)
            if not cr or get(cr,'Identity',call)!=3006:break
            cp=get(e,'GetCurveParams3',call)
            ring=_ring(cr,cp,face,call) if cp else None
            if not ring:break
            plane=faces[other]
            if abs(_dot(ring[1],plane['props']))<.9999999:break
            # Compare the actual rim point, not the bore centre, with the
            # support plane bounds. A centre can lie outside a trimmed face.
            box=plane['code'][2]
            point=call(cp.StartPoint)
            if not all(box[j]-.0002<=1000*x<=box[j+3]+.0002 for j,x in enumerate(point)):break
            rims.append(other)
        if len(set(rims))==2:
            face['section_diameter']=True
    return [e for e,p in good],[p for e,p in good]
