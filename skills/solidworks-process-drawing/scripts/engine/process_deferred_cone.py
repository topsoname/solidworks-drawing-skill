"""Check only a process-specified deferred taper against the registered blank.

The full conical envelope also covers any material removed by a keyway. A
supported clearance is a nominal model result. It says nothing about setup
or size tolerances. Never copy the cone onto a rough drawing.
"""
from math import dist, hypot, isclose, tan

from process_chain import fields, number, require
from process_gap_native import _map_faces
from process_meridian import Edge
from process_rough_contour import signed_separation, trace
from process_rough_layout import stock_diameter
from process_surface_gap import (_dot, _sub, _valid, _vector, extreme_points,
                                 inverse_point, mapped, surface_gap)


def _basis(spec,profile):
    fields(spec,('side','diameter_ratio','diameter_mm','span_mm'),('start_mm','end_chamfers'))
    a,b=_vector(spec['diameter_ratio'],2)
    diameter,span=_vector([spec['diameter_mm'],spec['span_mm']],2)
    side=spec['side']
    require(min(a,b,diameter,span)>0 and side in ('inner','outer'),'锥度、直径、起止跨度或内外壁无效')
    start=_vector([spec['start_mm']],1)[0] if 'start_mm' in spec else None
    matches=[x for x in profile['segments'] if x['side']==side and
             abs(x.get('diameter',0)-diameter)<.00001 and abs(x['span']-span)<.00001 and
             (start is None or abs(x['ends'][0]-start)<.00001)]
    require(len(matches)==1,'粗车直径、内外壁和端面跨度未能唯一对应到工序模型')
    return a/b,matches[0]


def _axis(profile,tr):
    k=profile['axis']
    point=profile['origin']
    unit=[float(i==k) for i in range(3)]
    return k,point,mapped(unit,tr,direction=True)


def _cone(obs,profile,side,ratio,segment):
    tr=obs['transform']
    k,center,direction=_axis(profile,tr)
    lo,hi=segment['ends']
    matches=[]
    for face in obs['finished']:
        if face['code'][0]!=4003 or face.get('rev') is not (side=='inner'):
            continue
        p=face['exact']
        if not isclose(2*abs(tan(p[7]/1000)),ratio,abs_tol=1.e-8,rel_tol=1.e-8):
            continue
        axis=[v/1000 for v in p[3:6]]
        if min(dist(direction,axis),dist(direction,[-v for v in axis]))>1.e-8:
            continue
        foot=inverse_point(p[:3],tr)
        foot[k]=0.
        if dist(foot,center)>.00001:
            continue
        points=extreme_points(face)
        x=sorted(inverse_point(t,tr)[k] for t in points)
        if min(hi,x[1])-max(lo,x[0])<.00001:
            continue
        # A partial rim or a hole can interrupt the surface. The independent
        # face extrema locate the limits. No bounding box is used as a length.
        ends=[]
        for station in x:
            at=center[:]
            at[k]=station
            t=_dot(_sub(mapped(at,tr),p[:3]),axis)
            r=p[6]-t*tan(p[7]/1000)
            require(r>0,'锥面端部半径不大于零')
            for ring in face.get('rims',[]):
                q=inverse_point(_vector(ring['center'],3),tr)
                if abs(q[k]-station)>.00001:
                    continue
                normal=_vector(ring['normal'],3)
                if abs(abs(_dot(normal,axis))-1)<1.e-8 and dist(q,at)<.00001:
                    require(abs(r-ring['radius'])<.00001,'圆边与锥面极点的半径不一致')
            ends.append((number(round(station,8)),number(round(r,8))))
        require(ends[0][0]<ends[1][0] and ends[0][1]!=ends[1][1],'缺少可量取的锥段')
        matches.append((face,Edge(face['j'],*ends)))
    require(len(matches)==1,'按指定直径锥度、轴线和工序台阶未能唯一找到推迟加工的锥面')
    return matches[0]


def _wall(v):
    a,b=sorted(tuple(map(number,v[key])) for key in ('start','stop'))
    center=tuple(map(number,v['center'])) if v['center'] else None
    return Edge(v['face'],a,b,center)


def _stock(profile,segment,cone,side,*,end_chamfers=None):
    # Include adjacent shoulders in the same radial meridian. A registered
    # product cone need not start or finish on a rough shoulder.
    lo,hi=cone.a[0],cone.b[0]
    chain=sorted((_wall(v) for v in profile['profile'] if v['side']==side),
                 key=lambda q:q.a)
    physical={v['face']:v for v in profile['profile']}
    on_segment=[physical[key] for key in segment['members']]
    require(any(v['kind']==4002 for v in on_segment),'工序模型没有对应直柱段')
    # An unrelated slope is still a taper. Exempt only an explicit 45 degree
    # end break with both leg lengths confirmed on the correct end.
    allowed={} if end_chamfers is None else dict(end_chamfers)
    fields(allowed,(),('start','stop'))
    for wall in on_segment:
        if wall['kind']!=4003:
            continue
        (a,r),(b,s)=sorted((wall['start'],wall['stop']))
        begin,end=segment['ends']
        key='start' if a==begin else 'stop' if b==end else None
        require(key in allowed,'工序台阶仍有未经指定的锥面或倒角')
        size=_vector([allowed.pop(key)],1)[0]
        inner=side=='inner'
        correct=((r<s)==(key=='start'))!=inner
        require(correct and size>0 and abs(size-(b-a))<.00001 and
                abs(size-abs(r-s))<.00001,'工序倒角方向或两边尺寸不一致')
    require(not allowed,'工序台阶缺少指定倒角')
    trials=[]
    cursor=lo
    for e in chain:
        left,right=max(lo,e.a[0]),min(hi,e.b[0])
        if left>=right:
            continue
        require(left==cursor,'锥段内缺少可连续核对的粗车壁面')
        cursor=right
        if side=='outer':
            gap,x=signed_separation([cone],[e])
        else:
            gap,x=signed_separation([e],[cone])
        trials.append(dict(face=e.face,kind=physical[e.face]['kind'],
                           station_mm=x,radial_mm=gap,overlap_mm=[float(left),float(right)]))
    require(cursor==hi and trials,'锥段超出实际粗车壁面覆盖范围')
    limiting=min(trials,key=lambda v:v['radial_mm'])
    return trials,limiting


def _relink(profile,obs):
    # The report and distance measurement may be from different SW sessions.
    # Match via actual circular end edges and face type, not via scan positions.
    rows=[]
    k=profile['axis']
    unit=[float(i==k) for i in range(3)]
    for v in profile['profile']:
        rings=[]
        for station,radius in (v['start'],v['stop']):
            if radius==0:
                continue
            p=profile['origin'][:]
            p[k]=station
            rings.append(dict(center=p,normal=unit,radius=radius,sweep=360.))
        rows.append(dict(j=v['face'],code=[v['kind'],v['area']],rims=rings))
    identity=[1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.]
    ids=_map_faces(rows,obs['stage'],identity)
    table={v['j']:v for v in obs['stage']}
    return {key:table[j] for key,j in ids.items()}


def _native(obs,cone,rough,limit,side,index):
    row,=[w for w in obs['results'] if w['f']==cone.face and w['r']==rough['j']]
    src,=[v for v in obs['finished'] if v['j']==cone.face]
    require(_valid(row,src,rough,obs['transform']),'锥段最薄处缺少原生最近点复测')
    slope=float((cone.b[1]-cone.a[1])/(cone.b[0]-cone.a[0]))
    gap,x=limit['radial_mm'],limit['station_mm']
    foot=x+(1 if side=='outer' else -1)*gap*slope/(1+slope*slope)
    out=dict(distance_mm=row['d'],rough_station_mm=inverse_point(row['rough'],obs['transform'])[index],
             product_station_mm=inverse_point(row['model'],obs['transform'])[index])
    if gap>0 and float(cone.a[0])<=foot<=float(cone.b[0]):
        # The tangent projection is only an independent check on the real
        # trimmed faces if both nearest points occur at these stations.
        estimate=gap/hypot(1.,slope)
        matched=(abs(estimate-row['d'])<.00001 and
                 abs(out['rough_station_mm']-x)<.0001 and abs(out['product_station_mm']-foot)<.0001)
        out.update(projected_mm=estimate,projection_confirmed=matched)
    return out


def deferred_cone(data):
    """Use the specified feature, not all surfaces whose API type is cone."""
    fields(data,('gap','profile','deferred'))
    job,report,spec=data['gap'],data['profile'],data['deferred']
    summary=surface_gap(job)
    require(report['model_digest']==job['stage_digest'] and report['config']==job['stage_config'],
            '轮廓报告与对位量测的工序模型或配置不一致')
    obs=job['observed']
    profile=trace(report)
    areas={f['j']:f['code'][1] for f in report['faces']}
    for item in profile['profile']:
        item['area']=areas[item['face']]
    linked=_relink(profile,obs)
    ratio,segment=_basis(spec,profile)
    face,cone=_cone(obs,profile,spec['side'],ratio,segment)
    trials,limit=_stock(profile,segment,cone,spec['side'],end_chamfers=spec.get('end_chamfers'))
    rough=linked[limit['face']]
    witness=_native(obs,cone,rough,limit,spec['side'],profile['axis'])
    ends=[float(2*v[1]) for v in (cone.a,cone.b)]
    planned=stock_diameter(ends,job['minimum_mm'],internal=spec['side']=='inner')
    problems=summary['checkpoints'][:]
    if limit['radial_mm']+1.e-9<job['minimum_mm']:
        problems.append(dict(kind='insufficient_radial_envelope',station=limit['station_mm'],
                             short_by_mm=job['minimum_mm']-limit['radial_mm']))
    return dict(status='hold' if problems else 'review_only',released=False,approved=False,
                nominal_only=True,checkpoints=problems,body_minimum_mm=summary['minimum_gap_mm'],
                cone_count=sum(f['code'][0]==4003 for f in obs['finished']),
                diameter_ratio=spec['diameter_ratio'],side=spec['side'],cone_diameters_mm=ends,
                product_interval_mm=[float(cone.a[0]),float(cone.b[0])],
                full_length_cylinder_limit_mm=planned['limit'],stage_diameter_mm=segment['diameter'],
                station_interval_mm=segment['ends'],station_span_mm=segment['span'],
                straight_interval_mm=segment['straight'],straight_length_mm=segment['straight_length'],
                radial_minimum_mm=limit['radial_mm'],station_mm=limit['station_mm'],
                limiting_kind=limit['kind'],samples=trials,nearest_on_limiting_face=witness)
