"""Resolve front-facing prismatic recesses from two registered projections.

The nearest depth of a polygonal cell is constant in this family. Work
section by section before building any solids. A deeper step may lie
under material or above it. Its station alone does not say which cell
is cut. All surviving candidates have to agree with *all* the strokes.
"""
from itertools import permutations, product
from math import fsum, prod

from projection_frame import AXES
from view_envelope import _area, _extrude, _single, check, outline


def _frame(view, axis):
    """Read a coordinate in the signed direction axis."""
    a,b=AXES[view][:2]
    if abs(axis)==abs(a):return lambda p:p[0] if axis==a else -p[0]
    if abs(axis)==abs(b):return lambda p:p[1] if axis==b else -p[1]
    raise ValueError('该坐标在此方向上不可见')


def _groups(values,eps):
    groups=[]
    for x in sorted(set(values)):
        if not groups or x-groups[-1][0]>eps:groups.append([x])
        else:groups[-1].append(x)
    return [(g[0]+g[-1])/2 for g in groups]


def _top(loop,x):
    # x lies strictly inside a sampling interval, never on a vertex.
    return max((a+(b-a)*(x-p)/(q-p) for (p,a),(q,b) in zip(loop,loop[1:]+loop[:1])
                if min(p,q)<x<max(p,q)),default=None)


def _specs(profile,side,rows,eps):
    face,flank=rows[profile]['lines'],rows[side]['lines']
    if face['hidden'] or abs(AXES[profile][2])==abs(AXES[side][2]):return
    sloped=lambda a,b:min(abs(x-y) for x,y in zip(a,b))>eps
    if not any(sloped(*s) for s in face['visible']):return
    if any(sloped(*s) for strokes in flank.values() for s in strokes):return
    cells=outline(face['visible'],eps,interior=True)
    if not 2<=len(cells)<=9:return
    area=abs(_area(rows[profile]['outline']))
    if abs(fsum(abs(_area(c)) for c in cells)-area)>eps**2:return
    eye=AXES[profile][2]
    other=AXES[side][2]
    common=6-abs(eye)-abs(other)
    u,h=_frame(profile,common),_frame(profile,other)
    v,d=_frame(side,common),_frame(side,-eye)
    contours=[[(u(p),h(p)) for p in loop] for loop in cells]
    strokes=[(min(v(p),v(q)),max(v(p),v(q)),(d(p)+d(q))/2,kind=='visible')
             for kind,edges in flank.items() for p,q in edges if abs(d(p)-d(q))<=eps]
    levels=_groups([z for _,_,z,_ in strokes],eps)
    if not 3<=len(levels)<=len(cells)+1:return
    if any(q-p<=2*eps for p,q in zip(levels,levels[1:])):return
    far=levels.pop()
    spans=[(p,q,min(levels+[far],key=lambda t:abs(t-z)),vis) for p,q,z,vis in strokes]
    xs=_groups([x for loop in contours for x,_ in loop]+[x for p,q,_,_ in spans for x in (p,q)],eps)
    options=[set(levels) for _ in cells]
    slices=[]
    for p,q in zip(xs,xs[1:]):
        if q-p<=2*eps:continue
        x=(p+q)/2
        lines={}
        for a,b,z,front in spans:
            if a<x<b:lines[z]=front or lines.get(z,False)
        if not lines.pop(far,False) or not lines:return
        tops={i:y for i,loop in enumerate(contours) if (y:=_top(loop,x)) is not None}
        if len(lines)>len(tops):return
        for i in tops:options[i].intersection_update(lines)
        # The highest cell seen from the side must have a visible lip.
        highest=max(tops,key=tops.get)
        options[highest].intersection_update(z for z,front in lines.items() if front)
        slices.append((tops,lines))
    if not slices or prod(map(len,options))>30000:return
    def matches(depths,tops,lines):
        horizon={}
        for i,y in tops.items():
            z=depths[i]
            horizon[z]=max(y,horizon.get(z,y))
        if horizon.keys()!=lines.keys():return False
        peak=-float('inf')
        for z in sorted(horizon):
            if (horizon[z]>peak)!=lines[z]:return False
            peak=max(peak,horizon[z])
        return True
    sign=1 if eye<0 else -1
    for depths in product(*map(sorted,options)):
        if len(set(depths))!=len(levels):continue
        if all(matches(depths,*part) for part in slices):
            yield [(loop,tuple(sorted((sign*z,sign*far)))) for loop,z in zip(cells,depths)]


def _build(view,parts,box):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
    prisms=[_extrude(view,loop,box,limits=limits) for loop,limits in parts]
    solid=prisms[0]
    for following in prisms[1:]:
        join=BRepAlgoAPI_Fuse(solid,following)
        if not join.IsDone():raise ValueError('分层棱柱未能连接')
        join.SimplifyResult()
        solid=join.Shape()
    return _single(solid)


def find(rows,eps,cap=8):
    """Enumerate a bounded family, without implying uniqueness."""
    from projection_shadow import independent
    from step_sight import _encode_edges
    if not 2<=len(rows)<=3 or any('hidden' not in r['lines'] or
            sum(map(len,r['lines'].values()))>32 for r in rows.values()):return
    box=[]
    for axis in (1,2,3):
        name=next(v for v in rows if abs(AXES[v][2])!=axis)
        coord=_frame(name,axis)
        values=list(map(coord,rows[name]['outline']))
        box.append((min(values),max(values)))
    seen=set()
    builds=0
    for profile,side in permutations(rows,2):
        try:
            for parts in _specs(profile,side,rows,eps):
                if builds>=36:return
                builds+=1
                try:
                    shape=_build(profile,parts,box)
                    body=_encode_edges(shape)
                    checks=check(body,rows,eps)
                    if any(t['length'] for t in checks.values()):continue
                    proof=independent(shape,rows,eps)
                except (ValueError,RuntimeError,OverflowError):
                    continue
                key=tuple(proof['boundary'])
                if key in seen:continue
                seen.add(key)
                layers=dict(profile=profile,depth_view=side,
                            axis='XYZ'[abs(AXES[profile][2])-1],
                            regions=[dict(loop=loop,span=span) for loop,span in parts])
                yield dict(shape=shape,body=body,proof=proof,checks=checks,
                           discrepancy_mm=0.,layers=layers)
                if len(seen)>=cap:return
        except (ValueError,RuntimeError,OverflowError):
            continue
