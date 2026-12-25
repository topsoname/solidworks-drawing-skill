"""Identify an actual circular trim in 3D, independent of curve parameter origin.

The API's ICurve and IEdge can use different seam locations. IEdge, not
the infinite supporting curve, is the source of truth about membership.
"""
from math import cos, dist, hypot, isfinite, pi, sin


def _dot(u,v):
    return sum(x*y for x,y in zip(u,v))


def _cross(u,v):
    return tuple(u[i-2]*v[i-1]-u[i-1]*v[i-2] for i in range(3))


def _diff(a,b):
    return tuple(x-y for x,y in zip(a,b))


def middle(edge,params,a,b,sweep):
    """Return a checked midpoint in API metres, or None on ambiguous evidence."""
    if not params or len(params)!=7 or len(a)!=3 or len(b)!=3:return
    if not all(map(isfinite,(*params,*a,*b,sweep))):return
    o,n,r=params[:3],params[3:6],params[6]
    if not 1.e-7<sweep<2*pi-1.e-7 or r<=1.e-6 or abs(hypot(*n)-1.)>1.e-6:return
    if any(abs(dist(x,o)-r)>1.e-7 or abs(_dot(n,_diff(x,o)))>1.e-7 for x in (a,b)):return
    u=_diff(a,o)
    v=_cross(n,u)
    candidates=[]
    for t in (sweep,-sweep):
        def position(d):
            return tuple(x+y*cos(d)+z*sin(d) for x,y,z in zip(o,u,v))
        if dist(position(t),b)>1.e-7:continue
        pt=position(.5*t)
        if min(dist(a,pt),dist(b,pt))<2.e-7:return
        try:
            hit=edge.GetClosestPointOn(*pt)
        except Exception:
            return
        if not hit or len(hit)<3 or not all(map(isfinite,hit[:3])):return
        if dist(pt,hit[:3])<1.e-7:candidates.append(pt)
    if len(candidates)==1:return candidates[0]


def positive(center,axis,first,mid):
    """Whether a half turn from first through mid follows the canonical axis."""
    return _dot(_cross(axis,_diff(first,center)),_diff(mid,center))>0


def from_proof(shape):
    """Reconstruct the half-rim mid in proof mm from canonically ordered ends."""
    if len(shape)!=7 or shape[0]!='circle' or abs(shape[4]-pi)>1.e-5:return
    v=_cross(shape[2],_diff(shape[5],shape[1]))
    return [x+y for x,y in zip(shape[1],v)]
