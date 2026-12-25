"""Optional, local STEP sight-line review. No native bindings or drawing edits."""
from math import atan2, dist, isfinite, tau
from projection_intervals import compare, xy

from projection_frame import AXES, _basis, basis, register
_EPS=1.e-6


def _straight_projection(c,a,b):
    """An edge-on arc can arrive as a spline. Prove the entire control hull.

    With positive weights and continuous endpoints on the segment, every
    point stays inside the hull and every station between the ends is hit.
    Testing endpoints and a sample of the middle would miss curved returns.
    """
    from OCP.GeomAbs import GeomAbs_BSplineCurve,GeomAbs_BezierCurve
    if c.GetType()==GeomAbs_BSplineCurve:curve=c.BSpline()
    elif c.GetType()==GeomAbs_BezierCurve:curve=c.Bezier()
    else:return False
    length=dist(a,b)
    if length<=_EPS or not curve.NbPoles():return False
    ndim=len(a)
    if ndim not in (2,3) or not isfinite(length):return False
    direction=tuple((v-u)/length for u,v in zip(a,b))
    last=0.
    for j in range(1,curve.NbPoles()+1):
        pole=curve.Pole(j).Coord()[:ndim]
        delta=tuple(u-v for u,v in zip(pole,a))
        t=sum(i*k for i,k in zip(delta,direction))
        weight=curve.Weight(j)
        if (not isfinite(weight) or not weight>0 or not -_EPS<=t<=length+_EPS
                or not dist(delta,tuple(t*q for q in direction))<=_EPS):return False
        # In a section a return along the same chord would double the contour.
        if ndim==3 and t<last-_EPS:return False
        last=t
    return True


def _without_internal_wires(solid):
    """Omit only isolated, face-internal wires from a projection copy.

    A tangential union may leave an INTERNAL edge embedded in a flat face.
    HLR can draw it as a sharp line even though there is no boundary or
    change in slope. Never remove an edge serving any face as a boundary.
    """
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_FACE,TopAbs_WIRE,TopAbs_INTERNAL
    from OCP.TopExp import TopExp_Explorer
    def each(shape,kind):
        it=TopExp_Explorer(shape,kind)
        while it.More():
            yield it.Current()
            it.Next()
    if not any(e.Orientation()==TopAbs_INTERNAL for e in each(solid,TopAbs_EDGE)):
        return solid
    from OCP.BRepTools import BRepTools_ReShape
    from OCP.BRepCheck import BRepCheck_Analyzer
    keep=[]
    possible=[]
    for f in each(solid,TopAbs_FACE):
        if f.Orientation()==TopAbs_INTERNAL:return solid
        for w in each(f,TopAbs_WIRE):
            edges=list(each(w,TopAbs_EDGE))
            if edges and all(e.Orientation()==TopAbs_INTERNAL for e in edges):
                possible.append((w,edges))
            else:
                keep.extend(edges)
    tool=BRepTools_ReShape()
    changed=False
    for wire,edges in possible:
        if not any(e.IsSame(k) for e in edges for k in keep):
            tool.Remove(wire)
            changed=True
    if not changed:return solid
    result=tool.Apply(solid)
    if result.IsNull() or not BRepCheck_Analyzer(result).IsValid():
        raise ValueError('面内残边无法安全剔除，请核实原始边界')
    return result


def _encode_edges(solid):
    """Classify sharp vs smooth joins on a topology copy, once per shape.

    Boolean operations can leave even an exact tangent unclassified. Reuse
    geometry, but do not write regularity data back to source topology.
    Preserve silhouettes through HLR's separate outline output.
    """
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Copy
    from OCP.BRepLib import BRepLib
    local=BRepBuilderAPI_Copy(solid,False,False).Shape()
    local=_without_internal_wires(local)
    BRepLib.EncodeRegularity_s(local)
    return local


def _project(solid,view,*,prepared=False,paper=None):
    from OCP.HLRBRep import HLRBRep_Algo,HLRBRep_HLRToShape
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.BRepLib import BRepLib
    from OCP.gp import gp_Ax2,gp_Dir,gp_Pnt
    from OCP.GeomAbs import GeomAbs_Line,GeomAbs_Circle,GeomAbs_Ellipse
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    right,up,eye=basis(view)
    algo=HLRBRep_Algo()
    prepared_solid=solid if prepared else _encode_edges(solid)
    cylinder_cache={}
    algo.Add(prepared_solid)
    axis=gp_Ax2(gp_Pnt(),gp_Dir(*eye),gp_Dir(*right))
    algo.Projector(HLRAlgo_Projector(axis))
    algo.Update()
    algo.Hide()
    projected=HLRBRep_HLRToShape(algo)
    segments=[]
    other=0
    for vis,types in ((True,('VCompound','OutLineVCompound')),
                      (False,('HCompound','OutLineHCompound'))):
        for name in types:
            shape=getattr(projected,name)()
            if shape.IsNull():continue
            BRepLib.BuildCurves3d_s(shape)
            unknown=[]
            it=TopExp_Explorer(shape,TopAbs_EDGE)
            while it.More():
                c=BRepAdaptor_Curve(TopoDS.Edge(it.Current()))
                it.Next()
                lo,hi=c.FirstParameter(),c.LastParameter()
                a,b=[xy(c.Value(t).Coord()[:2]) for t in (lo,hi)]
                if c.GetType()==GeomAbs_Line or _straight_projection(c,a,b):
                    if dist(a,b)>_EPS:segments.append(dict(visible=vis,a=a,b=b))
                elif c.GetType()==GeomAbs_Ellipse:
                    from projected_ellipse import conic
                    edge=conic(c,lo,hi,vis)
                    if edge:segments.append(edge)
                    else:other+=1
                elif c.GetType()==GeomAbs_Circle:
                    circle=c.Circle()
                    r=circle.Radius()
                    if not isfinite(r) or not 0<hi-lo<=tau+_EPS:
                        other+=1
                        continue
                    center=xy(circle.Location().Coord()[:2])
                    first=a if circle.Axis().Direction().Z()>0 else b
                    start=atan2(first[1]-center[1],first[0]-center[0])%tau
                    segments.append(dict(visible=vis,center=center,radius=r,start_rad=start,
                                         sweep_rad=min(hi-lo,tau)))
                else:unknown.append(c)
            if unknown:
                from projection_conics import recover
                extra=recover(projected,name,vis,unknown,right,up,ink_only=paper is not None)
                if len(extra)<len(unknown):
                    from projection_cylinders import recover as cylinders
                    extra.extend(cylinders(prepared_solid,projected,name,vis,unknown,
                                           right,up,cylinder_cache,paper=paper))
                segments.extend(extra)
                other+=len(unknown)-len(extra)
    from projection_round_end import recover as round_end
    segments.extend(round_end(solid,projected,(right,up,eye),segments))
    return segments,other


class _Rays:
    def __init__(self,solid):
        from OCP.Bnd import Bnd_Box
        from OCP.BRepBndLib import BRepBndLib
        from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
        from OCP.BRepClass3d import BRepClass3d_SolidClassifier
        self.hits=IntCurvesFace_ShapeIntersector()
        self.hits.Load(solid,_EPS)
        self.where=BRepClass3d_SolidClassifier(solid)
        bounds=Bnd_Box()
        BRepBndLib.AddOptimal_s(solid,bounds,False,False)
        low,high=bounds.CornerMin().Coord(),bounds.CornerMax().Coord()
        self.limit=1.+dist((0.,0.,0.),[max(abs(a),abs(b)) for a,b in zip(low,high)])
        if not isfinite(self.limit):raise ValueError('实体范围无效')

    def probe(self,view,pt):
        from OCP.gp import gp_Pnt,gp_Dir,gp_Lin
        from OCP.TopAbs import TopAbs_IN,TopAbs_OUT
        x,y=xy(pt)
        right,up,eye=basis(view)
        origin=[x*u+y*v for u,v in zip(right,up)]
        line=gp_Lin(gp_Pnt(*origin),gp_Dir(*eye))
        hits=self.hits
        hits.Perform(line,-self.limit,self.limit)
        record=dict(at=[x,y],state='uncertain',material=[])
        if not hits.IsDone():return record
        # Boundary rays (including a seam) are not unambiguous evidence.
        if any(hits.State(i)!=TopAbs_IN for i in range(1,hits.NbPnt()+1)):return record
        values=sorted(hits.WParameter(i) for i in range(1,hits.NbPnt()+1))
        if len(values)%2 or not all(map(isfinite,values)):return record
        intervals=[]
        for i,(a,b) in enumerate(zip(values,values[1:])):
            if b-a<=2*_EPS:return record
            mid=gp_Pnt(*(v+(a+b)*.5*k for v,k in zip(origin,eye)))
            self.where.Perform(mid,_EPS)
            if self.where.State()!=(TopAbs_OUT if i%2 else TopAbs_IN):return record
            if not i%2:intervals.append([b,a])
        intervals.reverse()
        state='separated' if len(intervals)>1 else 'solid' if intervals else 'clear'
        return dict(at=[x,y],state=state,material=intervals)


def _midpoints(coords):
    previous=None
    for x in sorted(set(coords)):
        if previous is None or x-previous>4*_EPS:
            if previous is not None:yield (previous+x)/2
            previous=x


def _sample(values,n):
    if len(values)<=n:return values
    return [values[int((i+.5)*len(values)/n)]for i in range(n)]


def _stations(segments,limit=128):
    """Probe inside projected strips. A negative scan never proves absence."""
    xx=[]
    for item in segments:
        if 'a' in item:xx.extend((item['a'][0],item['b'][0]))
        elif 'semi_major' in item:
            from projected_ellipse import range_x
            xx.extend(range_x(item))
        else:
            x=item['center'][0];r=item['radius']
            xx.extend((x-r,x,x+r))
    strips=[]
    for x in _sample(list(_midpoints(xx)),32):
        yy=[]
        for item in segments:
            if 'a' in item:
                u,v=item['a'];p,q=item['b']
                if min(u,p)<x<max(u,p):yy.append(v+(x-u)/(p-u)*(q-v))
            elif 'semi_major' in item:
                from projected_ellipse import ordinates
                yy.extend(ordinates(item,x))
            else:
                u,v=item['center'];r=item['radius']
                if abs(x-u)>=r:continue
                rise=((r-(x-u))*(r+(x-u)))**.5
                for y in (v-rise,v+rise):
                    if (atan2(y-v,x-u)-item['start_rad'])%tau<=item['sweep_rad']+1.e-10:yy.append(y)
        strips.extend((x,y) for y in _midpoints(yy))
    return _sample(strips,limit)


def review(solid,plan,*,bores=(),ports=()):
    """Project once per requested view and reuse one solid for all sample rays."""
    if not isinstance(plan,dict) or not plan:raise ValueError('未指定投影视图')
    cameras={v:register(v,spec) for v,spec in plan.items()}
    rays=_Rays(solid)
    local=_encode_edges(solid)
    center_model=None
    out={}
    for view,opts in plan.items():
        if not isinstance(opts,dict) or set(opts)-{'checks','probes','scan','sections','layers','facets','frame','centers','draft','true_face','machining','breakout'} or type(opts.get('scan',True))!=bool:
            raise ValueError('视图核对参数有误')
        probes=opts.get('probes',[])
        if not isinstance(probes,list):raise ValueError('投影位置须为坐标列表')
        camera,info=cameras[view]
        axes=camera if info is not None else AXES[view]
        paper=[] if 'draft' in opts else None
        segments,other=_project(local,camera,prepared=True,paper=paper)
        if bores:
            from oblique_bores import resolve_contacts
            corrections=resolve_contacts(bores,axes,segments)
        checks=compare(opts.get('checks',[]),segments,other_curves=other)
        direct=[rays.probe(camera,p) for p in probes]
        samples=[rays.probe(camera,p) for p in _stations(segments)] if opts.get('scan',True) else []
        separated=[q for q in samples if q['state']=='separated']
        separated.sort(key=lambda q:-len(q['material']))
        out[view]=dict(checks=checks,probes=direct,auto_count=len(samples),other_curves=other,
                       auto_uncertain=sum(q['state']=='uncertain' for q in samples),
                       auto_separated=len(separated),examples=separated[:4],
                       split_detected=bool(separated or any(q['state']=='separated' for q in direct)),
                       issues=sum(q['status']!='agrees' for q in checks)+sum(q['state']=='uncertain' for q in direct))
        if 'breakout' in opts:
            from section_break import trace
            edge=trace(solid,view,opts['breakout'],original=(segments,other))
            out[view]['breakout']=edge
            out[view]['issues']+=int(edge['status']=='review')
        if 'machining' in opts:
            from machining_scope import inspect as machining
            counts=machining(solid,opts['machining'])
            out[view]['machining']=counts
            out[view]['issues']+=counts['issues']
        if 'true_face' in opts:
            from surface_view import inspect as face_profile
            result=face_profile(local,camera,opts['true_face'],source=(segments,other),
                                rotation_ok=not info or info.get('status')!='disagrees')
            out[view]['true_face']=result
            out[view]['issues']+=int(result['status'] not in ('projected','agrees'))
        if 'draft' in opts:
            from projection_saddles import audit as redraw
            if info and info.get('status')=='disagrees':
                draft=dict(status='review',reason='unconfirmed_view_frame')
            else:draft=redraw(segments,opts['draft'],paper,other)
            out[view]['draft']=draft
            out[view]['issues']+=int(draft['status']!='agrees')
        if info is not None:
            out[view]['frame']=info
            out[view]['issues']+=int(info.get('status')=='disagrees')
        if bores:
            from oblique_bores import inspect
            oblique=list(inspect(bores,axes,segments))
            if oblique:
                for item in oblique:
                    if item['wall'] in corrections:item['contact_adjustment']=corrections[item['wall']]
                out[view]['oblique_bores']=oblique
                out[view]['issues']+=sum(q['status']=='review' for q in oblique)
        if ports:
            from inclined_mouths import inspect as trace_mouths
            mouths=list(trace_mouths(ports,camera,segments,other))
            out[view]['inclined_mouths']=mouths
            out[view]['issues']+=sum(q['status']=='review' for q in mouths)
        if 'centers' in opts:
            import projection_centers
            if info is not None:raise ValueError('斜视图的轴线须按实际投影方向核对')
            if center_model is None:center_model=projection_centers.inventory(solid)
            traces=projection_centers.plan(center_model,view,segments,opts['centers'],other=other)
            out[view]['centers']=traces
            out[view]['issues']+=int(traces['status']=='review')
        if 'facets' in opts:
            from prism_faces import facets
            row=facets(solid,view,opts['facets'])
            out[view]['facets']=row
            out[view]['issues']+=sum(r['status']!='agrees' for r in row)
        if 'layers' in opts:
            from projection_volume import layers
            cells=layers(solid,view,opts['layers'])
            out[view]['layers']=cells
            out[view]['issues']+=sum(r['status']!='agrees' for r in cells)
        if 'sections' in opts:
            from section_planes import sections
            result=sections(solid,view,opts['sections'])
            out[view]['sections']=result
            out[view]['issues']+=sum(r['status'] in ('review','uncertain') for r in result)
    return out


def export(views,details):
    summary={}
    issues=[]
    for name,row in views.items():
        summary[name]={k:row[k] for k in ('auto_count','auto_uncertain','auto_separated',
                                         'split_detected','other_curves','issues')}
        summary[name]['checked']=len(row['checks'])
        summary[name]['probed']=len(row['probes'])
        if row.get('breakout'):
            line=row['breakout']
            summary[name]['break_segments']=len(line['draw'])
            if 'linework' in line:
                strokes=line['linework']
                summary[name]['break_beyond']=len(strokes['beyond'])
                if line['status']=='review':
                    issues.append(['投影复算',name,dict(kind='break_edges',**{
                        k:v for k,v in strokes.items() if k not in ('visible','beyond','revised')})])
            elif line['status']=='review':
                issues.append(['投影复算',name,dict(kind='break_wave',reason=line['reason'])])
        if row.get('machining'):
            scope=row['machining']
            summary[name]['machining_faces']=scope['total']
            for group in scope['groups']:
                if group['status']=='review':
                    issues.append(['加工面范围',name,group])
            for overlap in scope['overlaps']:
                issues.append(['加工面范围',name,dict(reason='overlapping_scopes',**overlap)])
        if row.get('true_face'):
            face=row['true_face']
            summary[name]['true_face']=face['status']
            if face['status'] not in ('projected','agrees'):
                issues.append(['投影复算',name,dict(kind='true_face',**{
                    k:v for k,v in face.items() if k not in ('visible','draft')})])
        if row.get('draft'):
            draft=row['draft']
            summary[name]['draft']=draft['status']
            if draft['status']!='agrees':
                issues.append(['投影复算',name,dict(kind='draft_ink',**{k:v for k,v in draft.items() if k!='revised'})])
        if row.get('frame'):
            summary[name]['frame']=row['frame']
            if row['frame'].get('status')=='disagrees':
                issues.append(['投影复算',name,dict(kind='auxiliary_rotation',**row['frame'])])
        if row.get('oblique_bores'):
            summary[name]['oblique_bores']=len(row['oblique_bores'])
            for q in row['oblique_bores']:
                if q['status']=='review':issues.append(['投影复算',name,q])
        if row.get('inclined_mouths'):
            summary[name]['inclined_mouths']=len(row['inclined_mouths'])
            for q in row['inclined_mouths']:
                if q['status']=='review':issues.append(['投影复算',name,q])
        if row.get('centers'):
            marks=row['centers']
            summary[name]['center_traces']=len(marks['traces'])
            if marks['status']=='review':
                issues.append(['投影复算',name,{k:v for k,v in marks.items() if k!='traces'}])
        if row.get('facets'):
            summary[name]['facets']=len(row['facets'])
            for item in row['facets']:
                if item['status']!='agrees':issues.append(['投影复算',name,item])
        if row.get('layers'):
            summary[name]['layers']=len(row['layers'])
            for cell in row['layers']:
                if cell['status']!='agrees':issues.append(['投影复算',name,cell])
        if row.get('sections'):
            summary[name]['sections']=len(row['sections'])
            for q in row['sections']:
                if q['status'] in ('review','uncertain'):
                    compact={k:v for k,v in q.items() if k!='regions'}
                    if 'linework' in compact:
                        compact['linework']={k:v for k,v in compact['linework'].items()
                                             if k not in ('visible','beyond','checks','revised','intersections','beyond_intersections')}
                    issues.append(['投影复算',name,compact])
        for q in row['checks']:
            if q['status']!='agrees':issues.append(['投影复算',name,q])
        for q in row['probes']:
            if q['state']=='uncertain':issues.append(['投影复算',name,q])
    result=dict(views=summary)
    if details:
        result['projection']=views
        from drawing_triage import build
        result['projection_review']=build(({},{}),{'issues':issues},stage='projection')
    return result
