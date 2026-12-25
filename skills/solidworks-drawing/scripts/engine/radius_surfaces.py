"""Find analytic radius candidates without assigning process values or tolerances."""
from math import isfinite, hypot, pi

EPS=.001


def _basis(f):
    p=f.get('props') or ()
    t=f['code'][0]
    if (t not in (4002,4005) or len(p)!=(8 if t==4005 else 7)
            or not all(map(isfinite,p)) or p[-1]<.001):
        return
    h=hypot(*p[3:6])
    if h<1.e-8 or (t==4005 and p[6]<=p[7]):
        return
    return t,list(p[:3]),[v/h for v in p[3:6]],p[-1]


def _contains(face,point):
    b=face['code'][2]
    return all(b[j]-EPS<=x<=b[j+3]+EPS for j,x in enumerate(point))


def suggestions(faces,keys,skip=()):
    """Meridians and end arcs. Skip full cylinders and interrupted coaxial lands."""
    from collections import Counter
    ignore=set(skip)
    result=[]
    tokens={}
    def group(f,b):
        kind,c,n,r=b
        dim=max(range(3),key=lambda j:abs(n[j]))
        if kind!=4002 or abs(n[dim])<1.-1.e-12:return
        bounds=f['code'][2]
        return (dim,f.get('rev'),round(r,4),*(round(x,4) for j,x in enumerate(c) if j!=dim),
                round(bounds[dim],4),round(bounds[dim+3],4))
    geometry={i:b for i,f in faces.items() if (b:=_basis(f))}
    for i,b in geometry.items():
        tokens[i]=group(faces[i],b)
    count=Counter(tokens.values())
    for i,b in geometry.items():
        f=faces[i]
        if i in ignore or f.get('shop_stock'):continue
        kind,c,n,r=b
        if kind==4005:
            mode='axial_section'
        else:
            bounds=f['code'][2]
            if not any(abs(n[j])<1.e-10 and
                       (bounds[j]>=c[j]-EPS or bounds[j+3]<=c[j]+EPS) for j in range(3)):continue
            token=tokens[i]
            if token is not None:
                if count[token]>1:continue
                dim=token[0]
                full=pi*r*(bounds[dim+3]-bounds[dim])
                if full<=EPS or f['code'][1]>full*1.0001:continue
                mode='normal_view'
            else:
                mode='auxiliary_view'
        result.append(dict(face=keys[i],radius=r,axis=n,view_hint=mode))
    return result
