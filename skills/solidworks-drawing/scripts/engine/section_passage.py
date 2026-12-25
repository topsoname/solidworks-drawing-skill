"""Read the termination of a straight opening from actual cut material.

Use one complete axial cut, not visible contours behind the cut. All
coordinates are in the same two-dimensional frame. No drawing distance
is returned as a manufacturing dimension.
"""
from math import isfinite
from projection_intervals import number,xy


def _z(p):
    return complex(*xy(p))


def _cross(a,b):
    return (a.conjugate()*b).imag


def _distance(p,a,b):
    t=(p-a)/(b-a)
    return abs(p-(a+max(0.,min(t.real,1.))*(b-a)))


def _near(a,b,c,d,e):
    if (_cross(b-a,c-a)*_cross(b-a,d-a)<0 and
            _cross(d-c,a-c)*_cross(d-c,b-c)<0):return True
    return min(_distance(a,c,d),_distance(b,c,d),_distance(c,a,b),_distance(d,a,b))<=e


def _valid(loops,e):
    seen=[]
    for i,pts in enumerate(loops):
        if len(pts)<3 or any(abs(p-pts[j-1])<=2*e for j,p in enumerate(pts)):return False
        for j,b in enumerate(pts):
            a=pts[j-1]
            c=pts[(j+1)%len(pts)]
            if min(_distance(c,a,b),_distance(a,b,c))<=e:return False
            for h,k,s,t in seen:
                if h==i and (j-k)%len(pts) in (1,len(pts)-1):continue
                if _near(a,b,s,t,e):return False
            seen.append((i,j,a,b))
    return True


def _inside(p,loops):
    parity=False
    for ring in loops:
        for j,a in enumerate(ring):
            b=ring[j-1]
            if (a.imag>p.imag)!=(b.imag>p.imag):
                x=a.real+(b.real-a.real)*(p.imag-a.imag)/(b.imag-a.imag)
                if x>p.real:parity=not parity
    return parity


def _wall(loops,sign,r,e,level=0):
    pt=sign*r+1j*level
    hits=[(ring,j) for ring in loops for j,p in enumerate(ring) if abs(p-pt)<=e]
    if len(hits)!=1:return
    ring,j=hits[0]
    for step in (-1,1):
        run=[ring[(j+k*step)%len(ring)] for k in range(len(ring))]
        # A real entrance must extend away from the opening, with a
        # continuous generator inward. Do not bridge chamfers or shoulders.
        if abs(run[-1].imag-level)>e or sign*run[-1].real<r+2*e:continue
        i=0
        while (i+1<len(run) and abs(run[i+1].real-pt.real)<=e
               and run[i+1].imag>run[i].imag+e):i+=1
        if i==0:continue
        return run[i:]+run[:1]


def _flat(pts,sign,r,h,e):
    for a,b in zip(pts,pts[1:]):
        if abs(b.imag-h)>e or sign*(b-a).real>-e:return False
        if abs(b.real+sign*r)<=e:return True
        if abs(b.real)>r+e:return False
    return False


def _penetrates(a,b,constraints):
    """Open interval of the segment inside every half-plane n.p < c."""
    lo,hi=0.,1.
    for n,c in constraints:
        s=(n.conjugate()*a).real
        d=(n.conjugate()*(b-a)).real
        if d>0:hi=min(hi,(c-s)/d)
        elif d<0:lo=max(lo,(c-s)/d)
        elif s>=c:return False
        if lo>=hi:return False
    return True


def _trace(loops,r,h,back,walls,e):
    if h>back+e:return 'rear_conflict'
    if abs(h-back)<=e:
        if all(abs(q[1].imag-back)<=e and s*q[1].real>r+2*e
               for s,q in zip((-1,1),walls)):return 'through'
        return 'exit_not_open'
    if h>=back-2*e:return 'unresolved_ligament'
    if all(_flat(q,s,r,h,e) for s,q in zip((-1,1),walls)):
        return 'flat_blind'
    a,b=(q[1] for q in walls)
    if abs(a-b)>e or abs(a.real)>e or not h+2*e<a.imag<back-2*e:return 'transition_or_channel'
    return 'point_blind'


def inspect(data):
    """Entry contains the actual two lip corners. Back is on the exterior
    opposite plane, normal to the axis. A step or cross-channel is unresolved.
    """
    if not isinstance(data,dict) or set(data)!={'entry','back','loops','epsilon','complete'}:
        raise ValueError('轴剖须给入口两角、对向外表面点、完整材料边界及读数误差')
    if type(data['complete'])!=bool:raise ValueError('请明确是否有完整轴剖材料轮廓')
    if not data['complete']:return dict(status='incomplete_section')
    eps=number(data['epsilon'])
    if eps<=0:raise ValueError('剖面坐标误差须为正')
    pair=data['entry']
    if not isinstance(pair,(list,tuple)) or len(pair)!=2:raise ValueError('入口需要两个棱角')
    a,b=map(_z,pair)
    r=abs(a-b)/2
    if not isfinite(r) or r<=4*eps:return dict(status='unresolved_lips')
    origin=(a+b)*.5
    u=(b-a)/(2*r)
    d=((_z(data['back'])-origin)/u).imag
    if abs(d)<=4*eps:return dict(status='unresolved_wall')
    y=1 if d>0 else -1
    back=abs(d)
    def local(p):
        z=(_z(p)-origin)/u
        return complex(z.real,y*z.imag)
    if not isinstance(data['loops'],list):raise ValueError('材料边界须为封闭轮廓列表')
    loops=[]
    for src in data['loops']:
        if not isinstance(src,list):raise ValueError('请逐圈依次给材料边界点')
        row=list(map(local,src))
        if row and row[0]==row[-1]:row.pop()
        loops.append(row)
    if not loops or not _valid(loops,eps):return dict(status='non_simple_cut')
    level=0.
    spans=[]
    while True:
        walls=[_wall(loops,s,r,eps,level) for s in (-1,1)]
        if not all(walls):return dict(status='missing_wall')
        l,h=[row[0].imag for row in walls]
        if abs(l-h)>eps:return dict(status='unequal_walls')
        h=(l+h)*.5
        if h-level<=4*eps:return dict(status='unresolved_wall')
        spans.append((level,h))
        state=_trace(loops,r,h,back,walls,eps)
        if state!='transition_or_channel':break
        # Another pair of cheeks can interrupt the straight walls. Follow
        # both independently, requiring a real outward exit before a restart.
        if not all(abs(q[1].imag-h)<=eps and s*q[1].real>r+2*eps
                   for s,q in zip((-1,1),walls)):break
        stations=[p.imag for ring in loops for p in ring
                  if abs(abs(p.real)-r)<=eps and h+2*eps<p.imag<back-2*eps]
        if not stations:break
        level=min(stations)
    if state not in ('through','flat_blind','point_blind'):return dict(status=state)
    if len(spans)>1 and state!='through':return dict(status='interrupted_floor')
    bound=h
    constraints=[(1,r-eps),(-1,r-eps),(-1j,-eps)]
    if state=='point_blind':
        bound=walls[0][1].imag
        gradient=(bound-h)/r
        for s in (-1,1):
            n=complex(s*gradient,1)
            constraints.append((n,bound-2*eps*abs(n)))
    else:constraints.append((1j,h-eps))
    beyond=False
    for ring in loops:
        for j,a in enumerate(ring):
            if _penetrates(a,ring[j-1],constraints):return dict(status='obstructed_cut')
            if state=='through' and _penetrates(a,ring[j-1],constraints[:2]+[(-1j,-back-eps)]):
                beyond=True
    if _inside(1j*h/2,loops):return dict(status='solid_at_axis')
    # Material must lie just behind the floor, not in a second gap.
    if state!='through' and not _inside(1j*(bound+1.1*eps),loops):
        return dict(status='unproven_floor')
    def world(x):
        z=origin+u*(1j*y*x)
        return [z.real,z.imag]
    if beyond:return dict(status='material_beyond_exit',wall_end=world(h),local_exit=True)
    out=dict(status=state,through=state=='through',wall_end=world(h))
    if len(spans)>1:
        out.update(status='interrupted_through',wall_spans=[[world(lo),world(hi)] for lo,hi in spans])
    if state=='point_blind':out['tip']=world(bound)
    return out


def from_regions(regions,entry,back,epsilon=1.e-6):
    """Adapter for an untrimmed full cut from section_planes. No arc guessing."""
    loops=[]
    for reg in regions:
        for rim in (reg['outer'],*reg['openings']):
            rows=rim.get('edges',())
            if not rows or any('radius' in row for row in rows):return dict(status='curved_boundary')
            loops.append([row['a'] for row in rows])
    return inspect(dict(entry=entry,back=back,loops=loops,complete=True,epsilon=epsilon))


def probes(spec):
    if not isinstance(spec,list) or not spec:raise ValueError('轴剖孔口应逐项指定')
    seen=set()
    for row in spec:
        if not isinstance(row,dict) or set(row)!={'id','entry','back'}:
            raise ValueError('每个孔口须给名称、入口两角和对向外表面点')
        name=row['id']
        if not isinstance(name,str) or not name.strip() or name in seen:raise ValueError('剖面孔口编号无效')
        seen.add(name)
        entry=row['entry']
        if not isinstance(entry,list) or len(entry)!=2:raise ValueError('入口需要两角')
        for p in (*entry,row['back']):xy(p)
    return spec
