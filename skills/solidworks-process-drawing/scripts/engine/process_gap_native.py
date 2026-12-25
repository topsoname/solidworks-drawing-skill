"""Collect a nominal gap audit in the caller's read-only SOLIDWORKS session.

No open, close, activation, editing or saving is performed here. Both the rigid
transform and the Boolean intersection act on disposable IBody2 copies.
"""
from hashlib import sha256
from itertools import product
from math import dist, isclose, pi
from pathlib import Path
from types import SimpleNamespace

from process_chain import fields, require
from process_surface_gap import _check_transform, _vector, face_stamp, mapped


def _identity(model,config,digest):
    from runner import call
    path=Path(call(model.GetPathName)).resolve(strict=True)
    require(path.suffix.lower()=='.sldprt' and call(model.IsOpenedReadOnly) and
            call(call(call(model.ConfigurationManager).ActiveConfiguration).Name)==config and
            sha256(path.read_bytes()).hexdigest()==digest,'实测零件、配置或只读状态有变化')
    solids=model.GetBodies2(0,False) or ()
    require(len(solids)==1,'需要单实体零件')
    return solids[0]


def _mass(solid):
    value=solid.GetMassProperties(1.)
    require(value and len(value)>4 and value[3]>0 and value[4]>0,'体积或面积未就绪')
    return (value[3]*1.e9,value[4]*1.e6)


def _copy(solid):
    from runner import call
    temp=call(solid.Copy)
    require(temp is not None and call(temp.IsTemporaryBody),'不能取得独立临时体')
    return temp


def _align(solid,sw,tr):
    from runner import call,vec
    utility=call(sw.GetMathUtility)
    utility._FlagAsMethod('CreateTransform')
    transform=utility.CreateTransform(vec([float(z) for z in tr+[1,0,0,0]]))
    result=_copy(solid)
    result._FlagAsMethod('ApplyTransform')
    require(transform is not None and result.ApplyTransform(transform),'粗车临时体对位失败')
    require(all(isclose(a,b,rel_tol=1.e-9,abs_tol=.00001)
                for a,b in zip(_mass(solid),_mass(result))),'刚体变换改变了面积或体积')
    return result


def _intersection(source,aligned,tr):
    # Operations2 consumes its two arguments. Never give it the live body
    # or the aligned copy used by the distance measurements.
    from runner import v
    a,b=_copy(source),_copy(aligned)
    error=v()
    a._FlagAsMethod('Operations2')
    parts=a.Operations2(15901,b,error)  # SWBODYINTERSECT
    require(not error.value,'临时实体求交失败')
    volume=_mass(source)[0]
    common=sum(_mass(body)[0] for body in parts or ())
    return dict(finished=volume,common=common,delta=volume-common,components=len(parts or ()),
                transform=tr,contained=len(parts or ())==1 and
                isclose(volume,common,rel_tol=1.e-9,abs_tol=.0001))


def _limits(face,axis):
    from runner import call, v, c, vector
    sheet=call(face.CreateSheetBody)
    require(sheet is not None,'缺少实面片体')
    sheet._FlagAsMethod('GetExtremePoint')
    points=[]
    for sign in (-1,1):
        xyz=[v(c.VT_R8,0.) for _ in range(3)]
        require(sheet.GetExtremePoint(*(sign*j for j in axis),*xyz),'取不到实面轴向极点')
        pt=[k.value for k in xyz]
        miss=dist(face.GetClosestPointOn(*pt)[:3],pt)*1000
        require(miss<.0002,'极点未落在对应实面上')
        points.append(dict(point=vector(pt,8),residual=round(miss,9)))
    return points


def _circles(face,*,all_edges,topology=None):
    from runner import call,vector
    rings=[]
    for edge in call(face.GetEdges) or ():
        curve=call(edge.GetCurve)
        if not curve or call(curve.Identity)!=3002:
            require(not all_edges,'粗车体有非回转轮廓边')
            continue
        p=call(curve.CircleParams)
        t=call(edge.GetCurveParams3)
        sweep=abs(call(t.UMaxValue)-call(t.UMinValue))*180/pi
        require(not all_edges or abs(sweep-360)<.000001,'粗车体需要完整圆边')
        rings.append(dict(center=vector(p[:3],8),normal=list(p[3:6]),
                          radius=round(p[-1]*1000,8),sweep=round(sweep,7)))
        if topology is not None:
            rings[-1]['faces']=sorted(topology.adj(edge))
    require(not all_edges or bool(rings),'粗车体实面没有圆边')
    return rings


def _read(body,*,rough):
    from runner import call,vector
    from turret_scan import _face_data, _Topology
    rows,entities=_face_data(SimpleNamespace(GetBodies2=lambda *_:[body]),call,vector)
    # Preserve both sides of each finished circular edge. Shoulder roots,
    # interrupted cylinders and groove bottoms are distinct physical faces.
    topology=None if rough else _Topology(rows,entities,call,vector)
    for record,face in zip(rows,entities):
        kind=record['code'][0]
        surface=call(face.GetSurface)
        if kind in (4002,4003,4005):
            attr={4002:'CylinderParams',4003:'ConeParams',4005:'TorusParams'}[kind]
            p=call(getattr(surface,attr))
            record['exact']=[x*1000 for x in p]
            if kind in (4002,4003):
                record['extrema']=_limits(face,p[3:6])
        if kind==4001:
            p=call(surface.PlaneParams)
            record['plane']=[*p[:3],*(x*1000 for x in p[3:6])]
        record['rims']=_circles(face,all_edges=rough,topology=topology)
    return rows,entities


def _same(before,after,tr):
    """Use transformed, actual circular edges and surface area, never box order."""
    if (before['code'][0]!=after['code'][0] or
            abs(before['code'][1]-after['code'][1])>.0001 or
            len(before['rims'])!=len(after['rims']) or not before['rims']):
        return False
    remaining=after['rims'][:]
    for ring in before['rims']:
        a=mapped(ring['center'],tr)
        u=mapped(ring['normal'],tr,direction=True)
        matches=[r for r in remaining if dist(r['center'],a)<.00001 and
                 abs(r['radius']-ring['radius'])<.00001 and
                 abs(r['sweep']-ring['sweep'])<.000001 and
                 min(dist(u,r['normal']),dist(u,[-x for x in r['normal']]))<1.e-8]
        if len(matches)!=1:
            return False
        remaining.remove(matches[0])
    return not remaining


def _map_faces(before,after,tr):
    pairs={}
    for row in before:
        ids=[item['j'] for item in after if _same(row,item,tr)]
        require(len(ids)==1,'按实面圆边及面积无法唯一找回对位前的粗车面')
        pairs[row['j']]=ids[0]
    require(len(before)==len(after)==len(pairs)==len(set(pairs.values())),'临时体与原模型面数不符')
    return pairs


def _measure(model,src,temp):
    from runner import v,c,vector
    a,b=v(c.VT_VARIANT,None),v(c.VT_VARIANT,None)
    length=model.ClosestDistance(src,temp,a,b)
    if length<0 or not a.value or not b.value:
        return dict(ok=False,reason='no_points')
    pre,post=list(a.value[:3]),list(b.value[:3])
    residual=[dist(f.GetClosestPointOn(*pt)[:3],pt)*1000 for f,pt in ((src,pre),(temp,post))]
    return dict(ok=abs(dist(pre,post)-length)<2.e-7 and max(residual)<.0002,
                model=vector(pre,8),rough=vector(post,8),d=round(length*1000,7),
                checks=[round(x,9) for x in residual])


def capture_gap(rough,finished,sw,registration):
    """Return a serializable rough-gap job. Call with two open, read-only parts."""
    keys=('stage_digest','finished_digest','stage_config','finished_config')
    fields(registration,(*keys,'stage','units','minimum_mm','transform'))
    require(registration['stage']=='rough_turning' and registration['units']=='mm' and
            _vector([registration['minimum_mm']],1)[0]>=0,'需指定粗车单边余量，单位 mm')
    tr=registration['transform']
    _check_transform(tr)
    identity={key:registration[key] for key in keys}

    def bodies():
        return tuple(_identity(m,identity[prefix+'_config'],identity[prefix+'_digest'])
                     for m,prefix in ((rough,'stage'),(finished,'finished')))

    stage,source=bodies()
    mass=[_mass(s) for s in (stage,source)]
    aligned=_align(stage,sw,list(tr))
    coverage=_intersection(source,aligned,tr)
    require(coverage['contained'],'当前对位下的粗车实体未包住成品')
    original,_=_read(stage,rough=True)
    moved,targets=_read(aligned,rough=True)
    mapping=_map_faces(original,moved,tr)
    faces,entities=_read(source,rough=False)
    results=[]
    finished._FlagAsMethod('ClosestDistance')
    for i,j in product(range(len(entities)),sorted(mapping)):
        row=_measure(finished,entities[i],targets[mapping[j]])
        results.append(dict(f=i,r=j,**row))
    live=bodies()
    end=[_mass(s) for s in live]
    require(all(isclose(x,y,rel_tol=2.e-13,abs_tol=1.e-8)
                for left,right in zip(mass,end) for x,y in zip(left,right)),
            f'测前测后体积或面积不一致 {mass!r} {end!r}')
    # Re-scan actual surface types, orientations, areas and analytic parameters.
    # The approximate face boxes and enumeration order are not used.
    def signatures(rows):
        return sorted((r['code'][0],r['code'][1],r.get('rev'),tuple(r['props'] or ()))
                      for r in rows)
    for body,rows,is_stage in zip(live,(original,faces),(True,False)):
        fresh,_=_read(body,rough=is_stage)
        require(signatures(fresh)==signatures(rows),'测前测后模型实面不一致')
    coverage.update(before=mass,after=end,stage_faces=len(original),finished_faces=len(faces),
                    stage_stamp=face_stamp(original),finished_stamp=face_stamp(faces))
    observations=dict(**identity,transform=tr,finished=faces,stage=original,results=results)
    return dict(**registration,coverage=dict(**coverage,**identity),observed=observations)
