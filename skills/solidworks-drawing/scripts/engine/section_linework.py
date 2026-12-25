"""Visible geometry beyond a straight, half or parallel offset cutting plane.

One exact hidden-line projection is made for each distinct retained half-solid.
Clip each to its real station. The risers in a stepped cut are NOT model edges.
No manufacturing decision or native selection follows from this evidence.
"""
from math import atan2,acos,asin,cos,sin,dist,tau,degrees,radians
import projected_ellipse as ellipse
from projection_intervals import _trace_line,_trace_arc,compare
from section_planes import AXES,_SIDE,Unclear,_objects,_bounds,_uv
from step_sight import _project

_E=1.e-5


def _retain(solid,view,at,bounds):
    from OCP.gp import gp_Pnt
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    eye=AXES[view][2]
    low=[x-1. for x in bounds[0]]
    high=[x+1. for x in bounds[1]]
    (high if eye>0 else low)[abs(eye)-1]=at
    mask=BRepPrimAPI_MakeBox(gp_Pnt(*low),gp_Pnt(*high)).Shape()
    cut=BRepAlgoAPI_Common(solid,mask)
    if not cut.IsDone() or cut.Shape().IsNull() or not BRepCheck_Analyzer(cut.Shape()).IsValid():
        raise Unclear('剖后保留体无效')
    bodies=list(_objects(cut.Shape(),TopAbs_SOLID))
    if not bodies:raise Unclear('未得到剖后保留体')
    if len(bodies)==1:return TopoDS.Solid(bodies[0])
    builder=BRep_Builder()
    out=TopoDS_Compound()
    builder.MakeCompound(out)
    for m in bodies:builder.Add(out,m)
    return out


def _clip(edge,band):
    if not band:
        yield edge
        return
    i,lo,hi=band
    if 'a' in edge:
        p,q=edge['a'],edge['b']
        delta=q[i]-p[i]
        if abs(delta)<1.e-9:
            if lo-_E<=p[i]<=hi+_E:yield edge
            return
        f,g=sorted(((lo-p[i])/delta,(hi-p[i])/delta))
        a,b=max(0.,f),min(1.,g)
        def point(t):return [x+t*(y-x) for x,y in zip(p,q)]
        if (b-a)*dist(p,q)>_E:yield dict(edge,a=point(a),b=point(b))
        return
    if 'semi_major' in edge:
        yield from ellipse.clip(edge,band,_E)
        return
    a,w=edge['start_rad'],edge['sweep_rad']
    r,c=edge['radius'],edge['center']
    cuts=[0.,w]
    for v in (lo,hi):
        d=(v-c[i])/r
        if -1.<d<1.:
            angles=(asin(d),tau/2-asin(d)) if i else (acos(d),-acos(d))
            cuts.extend(x for t in angles if 0.<(x:=(t-a)%tau)<w)
    cuts.sort()
    for u,v in zip(cuts,cuts[1:]):
        value=c[i]+r*(sin if i else cos)(a+(u+v)/2)
        if r*(v-u)>_E and lo-_E<=value<=hi+_E:
            yield dict(edge,start_rad=(a+u)%tau,sweep_rad=v-u)


def _rims(regions):
    for reg in regions:
        for ring in [reg['outer'],*reg['openings']]:
            if 'radius' in ring:
                yield dict(ring,start_rad=0.,sweep_rad=tau,visible=True)
                continue
            for e in ring['edges']:
                if e.get('join') or e.get('divider'):continue
                if 'semi_major' in e:
                    arc={k:v for k,v in e.items() if k not in ('a','b')}
                    width=e['sweep_rad']
                    yield dict(arc,start_rad=(e['start_rad']+min(width,0))%tau,
                               sweep_rad=abs(width),visible=True)
                    continue
                if 'radius' not in e:
                    yield dict(a=e['a'],b=e['b'],visible=True)
                    continue
                c=e['center']
                x,y=e['a'] if e['sweep_rad']>0 else e['b']
                yield dict(center=c,radius=e['radius'],start_rad=atan2(y-c[1],x-c[0])%tau,
                           sweep_rad=abs(e['sweep_rad']),visible=True)


def _record(e):
    if 'a' in e:return dict(a=e['a'],b=e['b'])
    if 'semi_major' in e:return ellipse.record(e)
    return dict(center=e['center'],radius=e['radius'],start_deg=degrees(e['start_rad']),
                sweep_deg=min(360.,degrees(e['sweep_rad'])))


def _minus(source,covers,eps):
    """Subtract covered intervals; do not equate similar midpoint samples."""
    out=[]
    for s in source:
        if 'a' in s:
            if dist(s['a'],s['b'])<=2*eps:continue
            for rec in _trace_line(s,covers,eps):
                if rec['state']=='missing' and dist(rec['a'],rec['b'])>2*eps:
                    out.append(dict(a=rec['a'],b=rec['b'],visible=True))
        elif 'semi_major' in s:
            a=s['semi_major']
            if s['sweep_rad']*a<=2*eps:continue
            for rec in ellipse.trace(ellipse.record(s),covers,eps):
                w=radians(rec['sweep_deg'])
                if rec['state']=='missing' and w*a>2*eps:
                    out.append(dict(s,start_rad=radians(rec['start_deg']),sweep_rad=w,visible=True))
        else:
            if s['radius']<=eps or s['sweep_rad']*s['radius']<=2*eps:continue
            for rec in _trace_arc(_record(s),covers,eps):
                if rec['state']=='missing' and radians(rec['sweep_deg'])*s['radius']>2*eps:
                    out.append(dict(center=s['center'],radius=s['radius'],start_rad=radians(rec['start_deg']),
                                    sweep_rad=radians(rec['sweep_deg']),visible=True))
    return out


def _unique(shapes):
    seen=set()
    out=[]
    for s in shapes:
        if 'a' in s:key=('l',*sorted(tuple(round(x,7) for x in s[k]) for k in ('a','b')))
        elif 'semi_major' in s:
            key=('e',*map(lambda x:round(x,10),[*s['center'],s['semi_major'],s['semi_minor'],
                       s['rotation_rad'],s['start_rad']%tau,s['sweep_rad']]))
        else:key=('c',*map(lambda x:round(x,7),[*s['center'],s['radius'],s['start_rad']%tau,s['sweep_rad']]))
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


def _visible(solid,view,zones,bounds):
    import projection_saddles as saddles
    cache={}
    other=0
    segments=[]
    exposed=[]
    beyond=[]
    for at,band in zones:
        if at not in cache:
            body=solid if at is None else _retain(solid,view,at,bounds)
            parts=[]
            edges,n=_project(body,view,paper=parts)
            other+=n-len(parts)
            cache[at]=([e for e in edges if e['visible']],
                       [e for e in saddles.merge(parts) if e['visible']])
        edges,branches=cache[at]
        for edge in edges:segments.extend(_clip(edge,band))
        # Intersections of two round walls are distinct from the straight
        # or circular rims in the cutting plane. Only keep the cut side
        # in the beyond report, even if its projection spans the divider.
        for r in branches:
            pieces=list(saddles.clip(r,band,_E))
            exposed.extend(pieces)
            if at is not None:beyond.extend(pieces)
    return _unique(segments),other,list(saddles.merge(exposed)),list(saddles.merge(beyond))


def _input(spec,*,sections=False):
    allowed={'drawn','complete'}
    if sections:allowed.add('intersections')
    if not isinstance(spec,dict) or set(spec)-allowed or type(spec.get('complete',False))!=bool:
        raise ValueError('请提供剖视图实线和是否完整')
    if 'intersections' in spec:
        from projection_saddles import section_strokes
        section_strokes(spec)
    if spec.get('complete') and 'drawn' not in spec:raise ValueError('全图核对须提供已画明细')
    drawn=spec.get('drawn',[])
    if not isinstance(drawn,list) or any(not isinstance(r,dict) or 'expect' in r for r in drawn):
        raise ValueError('只提供实际画出的轮廓实线')
    for edge in drawn:
        if 'id' not in edge:raise ValueError('每条已画轮廓须有唯一编号')
        if 'semi_major' in edge:
            ellipse.parse(edge)
        elif not ({'center','radius'} if 'center' in edge else {'a','b'})<=set(edge):
            raise ValueError('轮廓实线缺少端点或圆心半径')
    return drawn


def _form(rows):
    for row in rows:
        if 'a' in row:
            yield dict(visible=True,a=row['a'],b=row['b'])
        elif 'semi_major' in row:yield ellipse.parse(row)
        else:
            yield dict(visible=True,center=row['center'],radius=row['radius'],
                       start_rad=radians(row.get('start_deg',0))%tau,
                       sweep_rad=radians(row.get('sweep_deg',360)))


def _bundle(cut,shown,extras,unresolved,*,sections=False):
    drawn=_input(shown,sections=sections)
    checks=compare(drawn,cut,epsilon=_E,other_curves=unresolved)
    marked=list(_form(drawn))
    out=dict(visible=list(map(_record,cut)),beyond=list(map(_record,extras)),
             unsupported_curves=unresolved)
    if 'drawn' in shown:
        drop=_minus(marked,cut,_E)
        out.update(checks=checks,review=list(map(_record,drop)) if unresolved else [],
                   remove=[] if unresolved else list(map(_record,drop)))
        if shown.get('complete'):
            missing=_minus(cut,marked,_E)
            if unresolved:out['review'].extend(map(_record,missing))
            out['add']=[] if unresolved else list(map(_record,missing))
            out['missing_beyond']=[] if unresolved else list(map(_record,_minus(extras,marked,_E)))
    return out


def _axis_holes(solid,view,stations,*,details=False):
    """Rotational holes crossed through their axes need section-view treatment."""
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Cone
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopoDS import TopoDS
    k=abs(AXES[view][2])-1
    locations=[]
    for f in _objects(solid,TopAbs_FACE):
        adaptor=BRepAdaptor_Surface(TopoDS.Face(f))
        if adaptor.GetType()==GeomAbs_Cylinder:obj=adaptor.Cylinder()
        elif adaptor.GetType()==GeomAbs_Cone:obj=adaptor.Cone()
        else:continue
        if (f.Orientation()==TopAbs_REVERSED)!=obj.Position().Direct():continue
        if abs(obj.Axis().Direction().Coord()[k])>1.e-8:continue
        if adaptor.LastUParameter()-adaptor.FirstUParameter()<tau-1.e-6:continue
        origin=obj.Location().Coord()
        axis=obj.Axis().Direction().Coord()
        scale=cos(obj.SemiAngle()) if adaptor.GetType()==GeomAbs_Cone else 1.
        # Locate the centreline on the actual, trimmed depth rather than the
        # unbounded surface origin. A concave fillet is not an axial opening.
        ends=[_uv([x+d*t*scale for x,d in zip(origin,axis)],view)
              for t in (adaptor.FirstVParameter(),adaptor.LastVParameter())]
        for at,band in stations:
            if at is None or abs(origin[k]-at)>_E:continue
            for seg in _clip(dict(a=ends[0],b=ends[1]),band):
                p=[(a+b)/2 for a,b in zip(seg['a'],seg['b'])]
                rec=dict(at=at,axis_point=p)
                if details:
                    rec['span']=[seg['a'],seg['b']]
                    if adaptor.GetType()==GeomAbs_Cone:
                        from section_cone import taper
                        refs=[]
                        for pt in rec['span']:
                            v=list(origin)
                            for j,value in zip(AXES[view][:2],pt):
                                v[abs(j)-1]=value if j>0 else -value
                            refs.append(v)
                        rec['radii']=taper(adaptor,axis,refs)
                        rec['radius']=max(rec['radii'])
                    else:
                        rec['radius']=obj.Radius()
                locations.append(rec)
    return locations


def attach(solid,view,spec,bounds,row):
    if 'linework' not in spec:return
    if 'shaft_axis' in spec:raise ValueError('装配局部剖须另查未剖零件的遮挡')
    kind=spec['kind']
    if kind=='offset':
        zones=[(q['at'],q['band']) for q in row['stations']]
    elif kind=='half':
        i,sgn=_SIDE[spec['side']]
        v=spec['divider']
        left=(i,float('-inf'),v)
        right=(i,v,float('inf'))
        zones=[(spec['at'],right if sgn>0 else left),(None,left if sgn>0 else right)]
        for region in row['regions']:
            for e in region['outer'].get('edges',[]):
                if 'radius' not in e and all(abs(e[j][i]-v)<_E for j in ('a','b')):
                    e['divider']=True
    else:zones=[(spec['at'],None)]
    removed=kind=='removed'
    holes=_axis_holes(solid,view,zones,details=removed)
    rims=list(_rims(row.get('material_regions',row['regions'])))
    if removed:
        from section_removed import project
        visible,extra,other,branches=project(solid,view,zones,bounds,row,holes,rims)
        rear=branches
    else:
        visible,other,branches,rear=_visible(solid,view,zones,bounds)
        if row.get('rib_interfaces'):
            # A rib is still visible. Add only its missing conventional root lines.
            seams=[dict(line,visible=True) for line in row['rib_interfaces']]
            visible.extend(_minus(seams,visible,_E))
        # Only edges on the cut side can be "behind" a half section.
        oncut=visible if kind!='half' else [s for e in visible for s in _clip(e,zones[0][1])]
        # A thin break across a solid extension is not a new contour edge.
        extra=_minus(oncut,rims,_E)
    from projection_saddles import section_diff
    shown=spec['linework']
    report=_bundle(visible,shown,extra,other,sections=True)
    section_diff(report,shown,branches,rear,_E)
    curve_changes=report.get('add_intersections') or report.get('remove_intersections')
    if not other and shown.get('complete') and (report['add'] or report['remove'] or curve_changes):
        draft=dict(complete=True,drawn=[dict(e,id='outline-'+str(i))
                                       for i,e in enumerate(report['visible'],1)])
        if branches:draft['intersections']=branches
        reread=_bundle(visible,draft,extra,0,sections=True)
        section_diff(reread,draft,branches,rear,_E)
        if (any(reread.get(k) for k in ('add','remove','missing_beyond','add_intersections',
                                        'remove_intersections','missing_beyond_intersections'))
                or any(q['status']!='agrees' for q in reread['checks'])):
            report['reason']='剖后轮廓未能完整复原，保留原图'
        else:report['revised']=draft
    report['axial_openings']=holes
    row['linework']=report
    if (other or report.get('add') or report.get('remove') or curve_changes
            or any(t['status']!='agrees' for t in report.get('checks',()))):
        row['status']='review'
    elif (report.get('checks') or 'intersections' in shown) and row['status']=='planned':
        row['status']='agrees'
