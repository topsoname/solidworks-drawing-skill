"""Link oblique through-bore projections to both true rims already found by STEP preflight.

Only a single complete cylindrical wall between two outward plane openings is
eligible. No inference about threads, chamfers, required fits or machining.
"""
from math import atan2,degrees,dist,hypot,pi,tau
from projected_ellipse import trace


def _dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def openings(faces,rims,adjacent):
    """Use existing face and edge evidence. A disk at the bottom points the wrong way."""
    for j,pair in rims.items():
        if len(pair)!=2:continue
        wall=faces[j]
        if not wall.get('rev') or wall['code'][0]!=4002:continue
        ps=wall['props']
        r=ps[6]
        axis=tuple(x*.001 for x in ps[3:6])
        if abs(hypot(*axis)-1)>1.e-7 or r<=.00005:continue
        planes={p['plane'] for p in pair}
        neighbors=adjacent.get(str(j),())
        if len(planes)!=2 or len(neighbors)!=2 or any(len(ns)!=2 or j not in ns for ns in neighbors):continue
        if {n for ns in neighbors for n in ns}!=planes|{j}:continue
        ends=sorted(pair,key=lambda p:_dot(p['center'],axis))
        a,b=[q['center'] for q in ends]
        length=dist(a,b)
        if length<=.00005 or abs(wall['code'][1]-tau*r*length)>max(.0001,.00001*r):continue
        for end,sign in zip(ends,(-1,1)):
            face=faces[end['plane']]
            if face['code'][0]!=4001 or abs(end['diameter']-2*r)>1.e-5:break
            if dist(face['props'],tuple(sign*x for x in axis))>1.e-7:break
            delta=[x-y for x,y in zip(end['center'],ps[:3])]
            t=_dot(delta,axis)
            if dist(delta,[t*x for x in axis])>3.e-6:break
        else:
            yield dict(wall=j,axis=axis,ends=ends,radius=r,length=length)


def _project(p,axes):
    if isinstance(axes[0],tuple):return [_dot(p,t) for t in axes]
    return [p[abs(i)-1]*(1 if i>0 else -1) for i in axes]


def project(bore,axes):
    """Return the geometric separation of the two ellipses, not their line types."""
    x,y,z=_project(bore['axis'],axes)
    r=bore['radius']
    minor=r*abs(z)
    if minor<=1.e-5 or r-minor<=1.e-6:return
    phi=atan2(-x,y)%pi
    ends=sorted(bore['ends'],key=lambda q:-_project(q['center'],axes)[2])
    first,last=(_project(t['center'],axes)[:2] for t in ends)
    spacing=dist(first,last)
    gap=spacing-2*minor
    from math import ulp
    eps=min(1.e-10,64*ulp(max(1.,r,*map(abs,first+last))))
    kind='tangent' if abs(gap)<=eps else 'overlap' if gap<0 else 'separate'
    return dict(wall=bore['wall'],length=bore['length'],diameter=2*r,separation=spacing,
                relation=kind,semi_major=r,semi_minor=minor,rotation_deg=degrees(phi),
                near=dict(center=first,plane=ends[0]['plane']),
                far=dict(center=last,plane=ends[1]['plane']))


def inspect(bores,axes,edges):
    """Read the real visible/hidden intervals even if a second feature obscures the mouth."""
    at={}
    pitch=.0002
    def cell(p):return tuple(round(x/pitch) for x in p)
    for e in edges:
        if 'semi_major' in e:at.setdefault(cell(e['center']),[]).append(e)
    for bore in bores:
        item=project(bore,axes)
        if item is None:continue
        review=[]
        for side in ('near','far'):
            rim=item[side]
            u,v=cell(rim['center'])
            nearby=(s for i in range(u-1,u+2) for j in range(v-1,v+2)
                    for s in at.get((i,j),()))
            runs=trace(dict(item,center=rim['center']),nearby,1.e-5)
            states={r['state'] for r in runs}
            rim.update(runs=runs,state=next(iter(states)) if len(states)==1 else 'mixed')
            if 'missing' in states:review.append(side)
        item['status']='review' if review else 'traced'
        if review:item['missing']=review
        yield item

def resolve_contacts(bores,axes,edges):
    """Suppress only a numerical sliver of the far ellipse at exact tangency.

    Both an unrounded complete cylinder and the recovered HLR pair must
    support tangency. Keep every ordinary visibility change, even tiny ones.
    All edits are local to the disposable projection. Keep an audit record.
    """
    from math import ulp
    from projected_ellipse import point
    corrections={}
    candidates=[s for s in edges if 'semi_major' in s and s['visible']
                and s['semi_major']*s['sweep_rad']<1.e-5]
    if not candidates:return corrections
    for bore in bores:
        item=project(bore,axes)
        if item is None or item['relation']!='tangent':continue
        c,d=(item[k]['center'] for k in ('near','far'))
        a,b=item['semi_major'],item['semi_minor']
        eps=min(1.e-10,64*ulp(max(1.,a,*map(abs,c+d))))
        if abs(dist(c,d)-2*b)>eps:continue
        p=[(x+y)/2 for x,y in zip(c,d)]
        matches=[s for s in candidates if s['visible'] and dist(s['center'],d)<1.e-8
                 and abs(s['semi_major']-a)+abs(s['semi_minor']-b)<1.e-8
                 and dist(point(s,s['start_rad']+.5*s['sweep_rad']),p)<1.e-8]
        if len(matches)!=1:continue
        edge,=matches
        near=trace(dict(item,center=c),edges,1.e-5)
        far=trace(dict(item,center=d),edges,1.e-5)
        if [t['state'] for t in near]!=['visible']:continue
        if [t['state'] for t in far]!=['hidden','visible','hidden']:continue
        if abs(far[1]['sweep_deg']-degrees(edge['sweep_rad']))>1.e-8:continue
        edge['visible']=False
        corrections[bore['wall']]=dict(at=p,raw_sweep_deg=far[1]['sweep_deg'],
                                      reason='double_root_at_tangency')
    return corrections
