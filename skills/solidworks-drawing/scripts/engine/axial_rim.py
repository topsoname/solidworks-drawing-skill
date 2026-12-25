"""Axial end stations survive a chamfer or a flat across the rim.

Only a pair of actual planes can control an axial length. A surviving arc
establishes its plane, never the diameter of the uncut cylinder.
"""
from math import dist,isfinite,radians,sin,tan,pi
from turret_patterns import _axis,_coaxial
from feature_views import _matches


def model_ends(m,g):
    """Map each projected XYZ endpoint (including its depth) back into the model."""
    def lift(pt):
        q=[(pt[i]-m[i+9]*1000)/m[12] for i in range(3)]
        return [sum(m[i*3+j]*q[j] for j in range(3)) for i in range(3)]
    return [lift(pt) for pt in g[7:9]]


def station(g,m,adjacent):
    if (len(g)<10 or g[1]!='c' or g[10:11]==['section_only'] or
        not g[9] or not .05<g[5]<=360.0001 or g[4]<=.001 or len(adjacent)!=2):return
    if not all(p and len(p)==3 for p in g[7:10]):return
    if not all(isfinite(x)for x in (*g[2:7],*g[7],*g[8],*g[9])):return
    planes=[f for f in adjacent if f['code'][0]==4001]
    walls=[f for f in adjacent if f['code'][0] in (4002,4003) and f.get('rev') is False]
    if len(planes)!=1 or len(walls)!=1:return
    plane=planes[0]
    f=walls[0]
    p=f.get('props')
    cone=f['code'][0]==4003
    if not p or len(p)<(8 if cone else 7) or not plane.get('props'):return
    n=_axis(f)
    if not n or len(n)!=3:return
    a=max(range(3),key=lambda i:abs(n[i]))
    if abs(n[a])<.999999999 or abs(plane['props'][a])<.999999999:return
    d=[j for j in range(2) if abs(m[a*3+j])>.999999999]
    if len(d)!=1:return
    d=d[0]
    c=g[9]
    if not _coaxial(f,c) or not _matches(m,c,[g[2],g[3],g[6]]):return
    if any(abs(c[a]-plane['code'][2][j])>.0006 for j in (a,a+3)):return
    if min(abs(c[a]-f['code'][2][j]) for j in (a,a+3))>.0006:return
    r=p[6]
    if cone:
        if not .00001<abs(p[7])*.001<pi/2-.00001:return
        r-=(c[a]-p[a])*n[a]*tan(abs(p[7])*.001)
    if r<=.0005 or abs(2*r-g[4])>.0008:return
    ends=model_ends(m,g)
    if any(abs(v[a]-c[a])>.0006 or abs(dist(v,c)-r)>.0006 for v in ends):return
    if abs(dist(*ends)-g[4]*sin(radians(g[5])/2))>.0012+g[4]*.000005:return
    if any(not plane['code'][2][i]-.001<=v[i]<=plane['code'][2][i+3]+.001
           for v in ends for i in range(3)):return
    # Use an actual witness interval for placement, even if truncated.
    width=sorted(pt[1-d] for pt in g[7:9])
    if g[5]>359.9995:width=[g[3-d]+s*r*m[12] for s in (-1,1)]
    o=list(c)
    o[a]=0.
    return dict(dim=d,scale=m[12],pos=g[2+d],cx=g[3-d],center=c,sid=plane['j'],
                wall=f['j'],shape=dict(axis=a,origin=o,diameter=g[4]),width=width)

def both_tangents(g,m,d):
    """Prove the two opposing diameter witnesses survive a cut in a major arc.

    A circle arc with extent strictly over a half turn has an unambiguous
    missing minor arc. Its two endpoint unit vectors bound a circular cap.
    The extremum in either across-journal direction must lie outside the cap.
    """
    from math import hypot
    if not 180.01<g[5]<359.9995 or g[4]<=.001:return False
    if not all(p and len(p)==3 for p in g[7:9]):return False
    o=[g[2],g[3],g[6]]
    r=m[12]*g[4]/2
    eps=.0005*m[12]+.000003
    if not all(abs(p[d]-o[d])<eps and abs(dist(p,o)-r)<eps for p in g[7:9]):return False
    if abs(dist(*g[7:9])-2*r*sin(radians(g[5])/2))>2*eps+.00001*r:return False
    v=[(a+b)/2-c for a,b,c in zip(g[7],g[8],o)]
    gap=hypot(*v)
    if gap<=4*eps:return False
    # Express the separation in mm on paper, not in angular samples.
    return r*abs(v[1-d])/gap+2*eps<gap
