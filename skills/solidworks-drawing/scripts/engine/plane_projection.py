"""Recover an edge from its acute angle with a plane, or trace a ray.

Folded points share a single registered axis. The angular condition is
undirected. No half-space or first-quadrant convention is implied.
"""
from math import acos,atan2,cos,degrees,dist,hypot,pi,radians,remainder,sin,tan
from projector_marks import registered
from projection_intervals import number,xy
from folded_projection import _allowed,_frame,_point,_face,_unit,_dot,_delta,_cross,_REGIONS
from auxiliary_transfer import _ring


def _raw(job,xyz):
    a,b=map(xy,job.get('axis',[[0.,0.],[1.,0.]]))
    x=_unit(_delta(a,b))
    y=(x[1],-x[0]) if job.get('y_down') else (-x[1],x[0])
    def pair(d):
        return [w+(u*xyz[0]+v*xyz[d])/job.get('mm_per_unit',1.)for w,u,v in zip(a,x,y)]
    return dict(front=pair(2),plan=pair(1))


def _direction(d,normal,j,deg):
    """d has known projected components and d[j] == 0.

    Use its pitch in (-pi/2,pi/2) to keep the observed carrier directed.
    sin(angle) = |a cos(pitch) + b sin(pitch)|. Exclude vertical limiting
    directions: they cannot project to a *nonzero* observed carrier.
    """
    a,b=_dot(_unit(d),normal),normal[j]
    extent=hypot(a,b)
    target=sin(radians(deg))
    if extent<1.e-13:
        return [],'unrestricted' if target<1.e-13 else 'infeasible'
    if target>extent+1.e-12:return [],'infeasible'
    phase=atan2(b,a)
    angles=[]
    # Modulo pi absorbs the other sign of the normal projection.
    ratio=min(1.,target/extent)
    step=0. if ratio==1. or deg==90. else acos(ratio)
    for tilt in (phase+step,phase-step):
        t=remainder(tilt,pi)
        if abs(cos(t))<1.e-12:continue
        if not any(abs(t-s)<1.e-10 for s in angles):angles.append(t)
    return sorted(angles),'' if angles else 'infeasible'


def _angle(out,job,read,n,eps):
    spec=job['angle']
    _allowed(spec,('start','missing','front','plan','degrees','quadrant'))
    pts=out['points_mm']
    p=spec.get('start')
    q=spec.get('missing')
    if (not isinstance(p,str) or p not in pts or type(q)!=str or not q or q!=q.strip() or q in pts
            or ('front'in spec)==('plan'in spec)):
        raise ValueError('给已有起点、待求点名称和待求点的一个投影')
    deg=number(spec.get('degrees'))
    region=spec.get('quadrant')
    if not 0<=deg<=90 or 'quadrant' in spec and region not in _REGIONS.values():
        raise ValueError('须给线面锐角或极限角，指定象限仅在条件明确时使用')
    start=pts[p]
    front='front' in spec
    j=1 if front else 2
    x,h=read(spec['front' if front else 'plan'])
    base=[x-start[0],0.,0.]
    base[3-j]=h-start[3-j]
    length=hypot(*base)
    out.update(candidates=[],accepted=[],missing=q,known_view='front'if front else 'plan')
    if length<=eps:
        out['issues'].append('end_on_projection')
        return
    angles,why=_direction(base,n,j,deg)
    if why:
        out['issues'].append(why)
        return
    for tilt in angles:
        d=base.copy()
        d[j]=length*tan(tilt)
        xyz=[number(a+b)for a,b in zip(start,d)]
        slope=degrees(atan2(abs(_dot(d,n)),hypot(*_cross(d,n))))
        if abs(slope-deg)>1.e-6:
            out['issues'].append('unstable_angle')
            continue
        def sign(v):return (v>eps)-(v<-eps)
        code=_REGIONS[sign(xyz[1]),sign(xyz[2])]
        if region and any(1.e-10<abs(y)<=eps for y in xyz[1:]):
            out['issues'].append('near_quadrant_boundary')
        line=dict(xyz_mm=xyz,projectors=_raw(job,xyz),region=code,
                  length_mm=number(hypot(*d)),delta_mm=d[j],angle_deg=slope,
                  along_plane_mm=hypot(*_cross(d,n)),normal_mm=abs(_dot(d,n)))
        out['candidates'].append(line)
        if not region or code==region:out['accepted'].append(len(out['candidates'])-1)
    if len(out['accepted'])>1:out['issues'].append('ambiguous_side')
    if not out['accepted'] and not out['issues']:out['issues'].append('region_conflict')


def _domain(p,points,n,eps):
    # Winding parity on the actual finite polygon, including concavities.
    a=points[0]
    u=_unit(_delta(a,points[1]))
    v=_cross(n,u)
    def local(q):return _dot(_delta(p,q),u),_dot(_delta(p,q),v)
    loop=list(map(local,points))
    inside=False
    for (x,y),(h,k) in zip(loop,loop[1:]+loop[:1]):
        dx,dy=h-x,k-y
        t=min(1.,max(0.,-(x*dx+y*dy)/(dx*dx+dy*dy)))
        if hypot(x+t*dx,y+t*dy)<=eps:return 'boundary'
        if (y>0)!=(k>0) and x-y*dx/dy>0:inside=not inside
    return 'inside' if inside else 'outside'


def _step(p,u,t):
    return [number(a+b*t) for a,b in zip(p,u)]


def _ray(out,job,plane,n,eps):
    spec=job['ray']
    _allowed(spec,('origin','through','target','match_mm','at_target'))
    if 'at_target' in spec and ('target' not in spec or spec['at_target'] not in ('x','depth','height')):
        raise ValueError('以目标点的横坐标、深度或高度作实际截面')
    pts=out['points_mm']
    names=[spec.get(k)for k in ('origin','through')]
    if 'target' in spec:names.append(spec['target'])
    if (any(type(p)!=str or p not in pts for p in names)
        or len(names)!=len(set(names)) or ('match_mm'in spec and len(names)==2)):
        raise ValueError('请按射线传播方向给出两点，要验证目标时再给实际目标点')
    p,q=[pts[k]for k in names[:2]]
    if dist(p,q)<=eps:raise ValueError('射线方向不明')
    target_tol=number(spec.get('match_mm',eps))
    if target_tol<0:raise ValueError('目标误差须为非负数')
    d=_unit(_delta(p,q))
    h=_dot(d,n)
    offset=_dot(_delta(p,plane[0]),n)
    if abs(h)*dist(p,q)<=eps:
        out['issues'].append('ray_grazing')
        return
    t=offset/h
    if t<=eps:
        out['issues'].append('intersection_behind_or_at_source')
        return
    hit=_step(p,d,t)
    domain=_domain(hit,plane,n,eps)
    out.update(hit_mm=hit,hit_projection=_raw(job,hit),domain=domain)
    if domain!='inside':
        out['issues'].append('ray_'+domain)
        return
    reflected=_step(d,n,-2*h)
    image=_step(p,n,2*offset)
    out.update(direction=reflected,source_image_mm=image,incidence_deg=degrees(acos(min(1.,abs(h)))))
    if len(names)<3:return
    m=pts[names[-1]]
    along=_dot(_delta(hit,m),reflected)
    closest=_step(hit,reflected,max(0.,along))
    gap=dist(m,closest)
    out.update(closest_mm=closest,miss_mm=gap,travel_mm=max(0.,along))
    out['target_reached']=along>0 and gap<=target_tol
    if 'at_target' in spec:
        j=('x','depth','height').index(spec['at_target'])
        if abs(reflected[j])<1.e-10:
            out['issues'].append('parallel_to_target_section')
            return
        t=(m[j]-hit[j])/reflected[j]
        if t<0:
            out['issues'].append('section_behind_hit')
            return
        crossing=_step(hit,reflected,t)
        out.update(section_point_mm=crossing,section_projection=_raw(job,crossing),
                   section_gap_mm=dist(crossing,m),section_travel_mm=t)



@registered
def evaluate(job):
    _allowed(job,('kind','id','axis','y_down','mm_per_unit','resolution_mm','points','plane','angle','ray','descent'))
    if sum(k in job for k in ('angle','ray','descent'))!=1:
        raise ValueError('指定线面夹角、一次反射或点沿斜面下落其中一项')
    eps=number(job.get('resolution_mm',1.e-6))
    if eps<=0:raise ValueError('投影分辨率须为正数')
    read=_frame(job,eps)
    points=job.get('points')
    tags=job.get('plane')
    if (not isinstance(points,dict) or not 3<=len(points)<=104 or
        not isinstance(tags,list) or not 3<=len(tags)<=100 or
        any(type(t)!=str or not t or t!=t.strip()for t in points) or
        any(type(t)!=str or t not in points for t in tags) or len(set(tags))!=len(tags)):
        raise ValueError('按同名点登记有限平面的有序边界，不重复首点')
    pos={}
    out=dict(points_mm=pos,issues=[])
    if 'descent'in job:out['task']='descent'
    for tag,v in points.items():
        _allowed(v,('front','plan'))
        r,why=_point(v,read,eps)
        if why=='misaligned':out['issues'].append(tag+':misaligned')
        else:pos[tag]=r['xyz_mm']
    if out['issues']:return out
    plane=[pos[t]for t in tags]
    info,why=_face(plane,eps)
    if why:
        out['issues'].append(why)
        return out
    _ring(info['uv_mm'],eps)
    n=info['normal_unsigned']
    out['normal_unsigned']=n
    if 'angle' in job:_angle(out,job,read,n,eps)
    elif 'descent' in job:
        from plane_descent import solve
        solve(out,job,plane,n,eps)
    else:_ray(out,job,plane,n,eps)
    return out


def diagram(job,row):
    """Show all admitted roots with their own inclination triangles."""
    from projector_sheet import drawing
    if 'points_mm' not in row:return
    tags=job['plane']
    edges=[(a,b,'source')for a,b in zip(tags,tags[1:]+tags[:1])]
    extra=[]
    def name(s):
        while s in row['points_mm']:s+="'"
        return s
    if 'descent' in job:
        if row['issues'] or 'end_mm' not in row:return
        from plane_descent import summary
        src=job['descent']['origin']
        hit,end=name(src+'1'),name(src+'2')
        extra=[(hit,row['hit_mm']),(end,row['end_mm'])]
        edges.extend(((src,hit,'result'),(hit,end,'result')))
        if row.get('level_mm'):
            a,b=name('I'),name('J')
            extra.extend(zip((a,b),row['level_mm']))
            edges.append((a,b,'guide'))
        carriers={end:tuple(row['exit_edge'])} if row['end_domain']=='boundary' else {}
        return drawing(row,edges,extra,carriers=carriers,summary=summary)
    if 'angle'in job:
        if set(row['issues'])-{'ambiguous_side'}:return
        spec=job['angle']
        for k in row['accepted']:
            c=row['candidates'][k]
            tag=spec['missing']+(str(k+1)if len(row['accepted'])>1 else '')
            tag=name(tag)
            extra.append((tag,c['xyz_mm']))
            edges.append((spec['start'],tag,'result'))
    else:
        if row['issues'] or 'direction' not in row:return
        spec=job['ray']
        k=name('K')
        p=name('P')
        source=name('S*')
        extra.extend(((k,row['hit_mm']),(source,row['source_image_mm'])))
        dest=row.get('section_point_mm')
        if dest is None:
            dest=_step(row['hit_mm'],row['direction'],row.get('travel_mm')or
                       dist(row['points_mm'][spec['origin']],row['hit_mm']))
        extra.append((p,dest))
        edges.extend(((source,spec['origin'],'guide'),(source,k,'extension'),
                      (spec['origin'],k,'source'),(k,p,'result')))
        if 'target'in spec:edges.append((p,spec['target'],'guide'))
    return drawing(row,edges,extra,summary=_summary)


def _summary(row,line,label,mark):
    accent='stroke="#be421c" stroke-width=".55"'
    if 'candidates' in row:
        for i,k in enumerate(row['accepted']):
            y=22+102*i if len(row['accepted'])>1 else 72
            r=row['candidates'][k]
            t=62/r['length_mm']
            run,rise=r['along_plane_mm']*t,r['normal_mm']*t
            txt=row['missing']+(str(k+1)if len(row['accepted'])>1 else '')
            label((193,y-8),f"{txt}    {r['region']}     /     {r['angle_deg']:.6g}°")
            a,b=193-run/2,y+32+rise/2
            line((a,b),(a+run,b))
            line((a+run,b),(a+run,b-rise))
            if min(run,rise)>8:
                line((a+run-3,b-3),(a+run,b-3))
                line((a+run-3,b-3),(a+run-3,b))
            line((a,b),(a+run,b-rise),accent)
            label((193,y+72),f"{r['length_mm']:.7g} mm")
    else:
        label((193,75),f"i = r = {row['incidence_deg']:.6g}°")
        if 'miss_mm'in row:
            label((193,90),'HIT'if row['target_reached'] else 'MISS')
            label((193,104),f"MIN   {row['miss_mm']:.7g} mm")
        if 'section_gap_mm'in row:
            label((193,119),f"SECTION   {row['section_gap_mm']:.7g} mm")
