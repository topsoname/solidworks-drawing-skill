"""Find complete uniform hole circles from solid profiles, without a Hole Wizard.

No three-point search. A real cylinder must carry the centre. A circle
alone cannot determine which holes share a process or a fit.
"""
from collections import defaultdict
from math import atan2, dist, hypot, isfinite, pi, tau
from math import fsum
from association_guard import require, AssociationError

EPS=.001
_KINDS={'through','flat_blind','point_blind','stepped_through',
        'stepped_flat_blind','stepped_point_blind'}


def _geometry(h,*,oblique_row=False):
    if (h.get('kind') not in _KINDS or h.get('section_diameter') or 'intersection' in h or 'intersections' in h
            or not h.get('stages') or h['entry'].get('mode')!='open'):
        return
    e=h['entry']
    n=e['normal']
    axis=max(range(3),key=lambda j:abs(n[j]))
    if not all(isfinite(x) for x in (*e['center'],*n)) or abs(hypot(*n)-1.)>1.e-6:return
    if abs(abs(n[axis])-1.)>1.e-7 and not (oblique_row and abs(n[2])<1.e-6):
        return
    # A final through length is material thickness. It is not a depth.
    shape=tuple((round(s['diameter'],5),s['end'],
                 None if s['end']=='open' else round(s['to_mm'],5)) for s in h['stages'])
    return (h['kind'],e['plane'],tuple(n),shape)


def _axis(face):
    k,area,bounds=face['code']
    p=face.get('props') or ()
    if (k!=4002 or len(p)!=7 or p[6]<=EPS or len(bounds)!=6 or
            not all(map(isfinite,[area,*p,*bounds]))):return
    a=max(range(3),key=lambda i:abs(p[i+3]))
    if not hypot(*p[3:6]) or abs(p[a+3])/hypot(*p[3:6])<1.-1.e-12:return
    for j in range(3):
        if j!=a and max(abs(bounds[j+i]-p[j]-v*p[6]) for i,v in ((0,-1),(3,1)))>EPS:return
    length=bounds[a+3]-bounds[a]
    if length<=EPS or abs(area/(tau*p[6]*length)-1.)>.0001:return
    return a,[v for j,v in enumerate(p[:3]) if a!=j],p[6],bounds[a],bounds[a+3]


def _points(group):
    n=group[0]['entry']['normal']
    a=max(range(3),key=lambda i:abs(n[i]))
    pts=[h['entry']['center'] for h in group]
    require(max(p[a] for p in pts)-min(p[a] for p in pts)<EPS,
            '分布孔的各个入口不在同一深度')
    return a,pts[0][a],[[x for j,x in enumerate(p) if j!=a] for p in pts]


def validate(group,profiles,diameter=None):
    """Prove radius, angular spacing and coverage of the entire operation."""
    from turret_coverage import _fit
    require(len(group)>=3,'三孔以下需另核实实际孔轴和约束')
    key=_geometry(group[0])
    require(key and all(_geometry(h)==key for h in group),'分布孔的加工层次、孔径或起算面不同')
    a,z,pts=_points(group)
    independent=_fit(sorted(pts))
    require(independent,'分布圆不能由共线孔心确定')
    # Equal angular increments put the centroid on the axis. Use every
    # sample to reduce error from rounded vertices, and verify independently.
    c=[fsum(col)/len(pts) for col in zip(*pts)]
    require(dist(c,independent)<EPS,'实测圆心和整组孔的中心不同')
    rs=[dist(p,c) for p in pts]
    r=fsum(rs)/len(rs)
    d=round(r*2.,5)
    require(max(rs)-min(rs)<EPS and r>EPS,'同组孔心不共圆')
    if diameter is not None:
        require(type(diameter) in (int,float) and abs(diameter-d)<.00025,
                '分布圆直径与实孔不符，勿用相邻两孔中心距替代')
    theta=sorted(atan2(y-c[1],x-c[0])%tau for x,y in pts)
    require(all(abs(q-p-tau/len(pts))<min(.00005,EPS/r)
                for p,q in zip(theta,theta[1:]+[tau+theta[0]])),
            '孔系缺位或分度不均，需核对实际工序和角向定位')
    from math import sin
    require(d*sin(pi/len(pts))>group[0]['entry']['diameter']+EPS,
            '相邻孔口相交或相切')
    members={h['entry']['face'] for h in group}
    require(len(members)==len(group),'重复的分布圆成员')
    for h in profiles:
        if _geometry(h)!=key or h['entry']['face'] in members:continue
        p=h['entry']['center']
        if abs(p[a]-z)>EPS:continue
        require(abs(dist(c,[x for j,x in enumerate(p) if a!=j])-r)>EPS,
                '同一圆周还有加工层次相同的孔，需先核对工序和数量')
    center=list(c)
    center.insert(a,z)
    return dict(center=center,diameter=d,normal=list(key[2]),carrier=key[1])


def verify_anchor(ring,f):
    info=_axis(f)
    require(info,'分布圆起算轴缺少完整圆柱支承')
    j,c,r,lo,hi=info
    p=ring['center']
    require(abs(ring['normal'][j])>.9999999 and lo-EPS<=p[j]<=hi+EPS and
            dist(c,[v for k,v in enumerate(p) if k!=j])<EPS,
            '孔系中心与本件指定的圆柱轴线或轴向范围不一致')


def suggestions(profiles,faces,keys):
    """Real coaxial model supports first. Group by radius only within one cut signature."""
    centers=defaultdict(list)
    for i,f in faces.items():
        v=_axis(f)
        if v:centers[v[0]].append((i,*v[1:]))
    buckets=defaultdict(list)
    for h in profiles:
        key=_geometry(h)
        if key:buckets[key].append(h)
    result={}
    for rows in buckets.values():
        if len(rows)<3:continue
        try:a,z,points=_points(rows)
        except AssociationError:continue
        dia=rows[0]['entry']['diameter']
        for anchor,c,r,lo,hi in centers[a]:
            if not lo-EPS<=z<=hi+EPS or r*2.<=dia+EPS:continue
            values=sorted((dist(p,c),i) for i,p in enumerate(points))
            start=0
            for stop in range(1,len(values)+1):
                if stop<len(values) and values[stop][0]-values[start][0]<EPS:continue
                take=values[start:stop]
                start=stop
                if len(take)<3:continue
                group=[rows[i] for _,i in take]
                try:
                    ring=validate(group,rows)
                    verify_anchor(ring,faces[anchor])
                except AssociationError:continue
                members=tuple(sorted(keys[h['entry']['face']] for h in group))
                if len(set(members))!=len(group):continue
                if members not in result:
                    result[members]=dict(candidate_only=True,faces=list(members),count=len(group),
                        kind=group[0]['kind'],carrier=keys[group[0]['entry']['plane']],diameter=dia,
                        pitch_diameter=ring['diameter'],center=ring['center'],axis_faces=[])
                result[members]['axis_faces'].append(keys[anchor])
    return list(result.values())
