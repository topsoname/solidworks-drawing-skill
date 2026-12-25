"""Geometry shared by read-only STEP stations and native shaft sizing."""
from math import hypot, isfinite

EPS=.002

def _near(x,y):
    return abs(x-y)<EPS

def _range(f,i):
    b=f['code'][2]
    return b[i],b[i+3]

def _normal(f):
    kind=f['code'][0]
    if kind not in (4001,4002):return None
    n=f.get('props',())
    n=n[:3] if kind==4001 else n[3:6]
    if len(n)==3:
        for i in range(3):
            if abs(n[i])>.99999 and all(abs(v)<.000001 for j,v in enumerate(n) if j!=i):
                return i

def _interval(f,j,a,b):
    lo,hi=_range(f,j)
    return _near(lo,min(a,b)) and _near(hi,max(a,b))

def _plane(f,j):
    return f['code'][0]==4001 and _normal(f)==j

def _is_view(m,i):
    return abs(m[3*i+2])>.999999 and all(abs(m[3*j+2])<1.e-6 for j in range(3) if j!=i)

def _wall(f):
    p=f.get('props') or []
    if (f['code'][0]!=4002 or type(f.get('rev')) is not bool or len(p)<7 or
            not all(map(isfinite,p)) or p[6]<=.002):return
    L=hypot(*p[3:6])
    if L<1.e-9:return
    a=max(range(3),key=lambda i:abs(p[3+i]))
    if any(abs(p[i+3])>1.e-8*L for i in range(3) if i!=a):return
    z=f['code'][2]
    if z[a+3]-z[a]<.01:return
    c=list(p[:3])
    c[a]=(z[a]+z[a+3])/2
    return (f['rev'],a,tuple(c),p[6],z[a],z[a+3])
