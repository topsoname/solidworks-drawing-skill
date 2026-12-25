"""Recover section material, openings and cut directions from a fresh solid.

'break' is a conventional, deliberately shortened end. 'full' and 'half'
may also project the retained body. 'offset' uses parallel stations.
All values are in signed, unscaled model mm in the given orthogonal views.
"""
from math import dist, isfinite, tau
from projection_intervals import number,xy
from step_sight import AXES,_basis,_straight_projection

_EPS=1.e-6
_SIDE={'top':(1,1),'bottom':(1,-1),'left':(0,-1),'right':(0,1)}


class Unclear(ValueError):
    """Geometry or orientation needs a local decision."""


def _objects(shape,kind):
    from OCP.TopExp import TopExp_Explorer
    it=TopExp_Explorer(shape,kind)
    while it.More():
        yield it.Current()
        it.Next()


def _uv(p,view):
    return [p[abs(d)-1]*(1 if d>0 else -1) for d in AXES[view][:2]]


def _bounds(solid):
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    box=Bnd_Box()
    BRepBndLib.AddOptimal_s(solid,box,False,False)
    bounds=(box.CornerMin().Coord(),box.CornerMax().Coord())
    if not all(map(isfinite,bounds[0]+bounds[1])):raise Unclear('实体范围无效')
    return bounds


def _interval(bounds,direction):
    vals=sorted(p[abs(direction)-1] for p in bounds)
    return vals if direction>0 else [-vals[1],-vals[0]]


def half_from_path(view,parent,path,arrows=None,*,axes=AXES):
    """Resolve the quarter removed, using only an orthogonal L in the parent.

    Coordinates are in the parent's signed projected model space. Endpoints
    need not lie on a bounding box. The second point is the actual corner.
    """
    if any(not isinstance(t,str) or t not in axes for t in (view,parent)):
        raise ValueError('母视图或目标视图有误')
    if not isinstance(path,(list,tuple)) or len(path)!=3:
        raise ValueError('半剖路径按端点、拐点、另一端点给出')
    a,b,c=map(xy,path)
    front=axes[parent][:2]
    eye=axes[view][2]
    sides=[]
    for pt in (a,c):
        diff=[v-u for u,v in zip(b,pt)]
        moved=[i for i,t in enumerate(diff) if abs(t)>_EPS]
        if len(moved)!=1:raise Unclear('半剖标记须含两个正交非零直段')
        i,=moved
        sides.append(front[i] if diff[i]>0 else -front[i])
    if abs(sides[0])==abs(sides[1]):raise Unclear('两臂未形成直角半剖')
    if eye not in sides:raise Unclear('剖切路径与目标投影方向冲突，核实母视图和切去的象限')
    if arrows is not None:
        if not isinstance(arrows,(list,tuple)) or len(arrows)!=2:
            raise ValueError('须按两端的次序给出指向向量')
        for arm,vector in zip(reversed(sides),arrows):
            x,y=xy(vector)
            cross,along=(y,x) if abs(arm)==abs(front[0]) else (x,y)
            if abs(cross)>_EPS or abs(along)<=_EPS or (arm in front)==(along>0):
                raise Unclear('箭头与拐角指示的剖开半侧不符')
    i=next(i for i,d in enumerate(front) if abs(d)==abs(eye))
    across=next(d for d in sides if d!=eye)
    side=next(name for name,(j,way) in _SIDE.items() if axes[view][j]*way==across)
    j=_SIDE[side][0]
    return dict(at=b[i]*(1 if front[i]>0 else -1),side=side,
                divider=b[1-i]*(1 if axes[view][j]==front[1-i] else -1))


def _mark(spec,view,bounds):
    """Specify directions separately from sheet-space arrow length and offset."""
    kind=spec['kind']
    at=spec['at']
    parent=spec['parent']
    if not isinstance(parent,str) or parent not in AXES:raise ValueError('母视图有误')
    eye=AXES[view][2]
    front=AXES[parent][:2]
    if abs(eye) not in map(abs,front):raise ValueError('剖切面在母视图须投影为线')
    i=next(k for k,e in enumerate(front) if abs(e)==abs(eye))
    j=1-i
    sign=lambda x:1 if x>0 else -1
    u=at*sign(front[i])
    v0,v1=_interval(bounds,front[j])
    def point(a,b):return [a,b] if not i else [b,a]
    d=sign(eye)*sign(front[i])
    # 'out' walks along the trace. The sight arrow is normal to that arm.
    def arm(a,b,x,y,dx,dy):
        return dict(at=point(a,b),out=point(x,y),arrow=point(dx,dy))
    if kind in ('full','removed'):
        arms=[arm(u,v0,0,-1,-d,0),arm(u,v1,0,1,-d,0)]
        corner=None
    else:
        dim,side=_SIDE[spec['side']]
        shared=AXES[view][dim]
        if abs(shared)!=abs(front[j]):raise ValueError('半剖分界线方向与所选母视图不符')
        s=sign(shared)*sign(front[j])
        v=spec['divider']*s
        if not v0+_EPS<v<v1-_EPS:raise Unclear('半剖分界线不在视图内')
        t=side*s
        end=_interval(bounds,front[i])[int(d>0)]
        corner=point(u,v)
        arms=[arm(u,v1 if t>0 else v0,0,t,-d,0),arm(end,v,d,0,0,-t)]
    policy=spec.get('marking','explicit')
    if policy not in ('explicit','gb'):raise ValueError('剖切标记依据未识别')
    for k in ('adjacent','symmetry'):
        if k in spec and type(spec[k])!=bool:raise ValueError('剖视图位置及对称性须明确')
    mode='full'
    if policy=='gb' and spec.get('adjacent'):
        mode='optional' if kind=='full' and spec.get('symmetry') else 'arrows_optional'
    return dict(parent=parent,corner=corner,arms=arms,marking=mode)


def _loop(wire,face,view,ellipse_rims=False):
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.BRepTools import BRepTools_WireExplorer
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line,GeomAbs_Circle,GeomAbs_Ellipse
    it=BRepTools_WireExplorer(wire,face)
    edges=[]
    while it.More():
        edge=it.Current()
        c=BRepAdaptor_Curve(edge)
        a,b=c.FirstParameter(),c.LastParameter()
        if edge.Orientation()==TopAbs_REVERSED:a,b=b,a
        start,end=(_uv(c.Value(x).Coord(),view) for x in (a,b))
        if edges and dist(start,edges[-1]['b'])>4*_EPS:raise Unclear('剖切轮廓不连续')
        row=dict(a=start,b=end)
        if c.GetType()==GeomAbs_Circle:
            arc=c.Circle()
            nx=arc.Axis().Direction().Coord()
            sense=sum(i*j for i,j in zip(nx,_basis(AXES[view][2])))
            if abs(abs(sense)-1)>_EPS:raise Unclear('断口圆弧不在剖切面内')
            row.update(center=_uv(arc.Location().Coord(),view),radius=arc.Radius(),
                       sweep_rad=(b-a)*(1 if sense>0 else -1))
        elif ellipse_rims and c.GetType()==GeomAbs_Ellipse:
            from section_inclined import elliptic_rim
            row.update(elliptic_rim(c,view,a,b))
        elif c.GetType()!=GeomAbs_Line and not _straight_projection(
                c,c.Value(c.FirstParameter()).Coord(),c.Value(c.LastParameter()).Coord()):
            raise Unclear('存在非直线圆弧轮廓，需核对实际截面')
        edges.append(row)
        it.Next()
    if not edges or dist(edges[0]['a'],edges[-1]['b'])>4*_EPS:raise Unclear('截面边界未闭合')
    first=edges[0]
    if (all('radius' in e and dist(first['center'],e['center'])<_EPS
            and abs(first['radius']-e['radius'])<_EPS for e in edges)
            and abs(abs(sum(e['sweep_rad'] for e in edges))-tau)<_EPS):
        return dict(center=first['center'],radius=first['radius'])
    return dict(edges=edges)


def _internal_trace(wire):
    """A tangent contact may leave a loose seam inside a section face.

    Require the topology of every edge to mark it as internal. Empty
    wires and ordinary, incomplete trimming loops must still fail closed.
    """
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_INTERNAL
    edges=_objects(wire,TopAbs_EDGE)
    e=next(edges,None)
    return (e is not None and e.Orientation()==TopAbs_INTERNAL and
            all(t.Orientation()==TopAbs_INTERNAL for t in edges))


def _region(face,view,*,ellipse_rims=False):
    from OCP.BRepTools import BRepTools
    from OCP.TopoDS import TopoDS
    from OCP.TopAbs import TopAbs_WIRE
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    props=GProp_GProps()
    BRepGProp.SurfaceProperties_s(face,props)
    area=props.Mass()
    if not isfinite(area) or area<=_EPS**2:raise Unclear('零面积截面')
    outer=BRepTools.OuterWire_s(face)
    rim=_loop(outer,face,view,ellipse_rims)
    holes=[_loop(TopoDS.Wire(w),face,view,ellipse_rims) for w in _objects(face,TopAbs_WIRE)
           if not outer.IsSame(w) and not _internal_trace(w)]
    shape='profile'
    if 'radius' in rim:
        if not holes:shape='disk'
        elif (len(holes)==1 and 'radius' in holes[0] and
              dist(rim['center'],holes[0]['center'])<_EPS):
            shape='annulus'
    return dict(shape=shape,area_mm2=area,outer=rim,openings=holes)


def groove_centers(regions):
    """Short center crosses on a half round cut into an otherwise straight ledge.

    Only use the real cut perimeter. A planar half view divider, the boundary
    of a partial section, or a cropped circular opening cannot prove this.
    """
    from math import pi
    result=[]
    for i,region in enumerate(regions):
        edges=region['outer'].get('edges',[])
        for j,e in enumerate(edges):
            if 'radius' not in e or e['radius']<=_EPS:continue
            prev=edges[j-1]
            if 'radius' in prev or 'semi_major' in prev:continue
            r=e['radius']
            c=e['center']
            total=e['sweep_rad']
            step=1
            while step<len(edges):
                nxt=edges[(j+step)%len(edges)]
                if 'radius' not in nxt:break
                if (abs(nxt['radius']-r)>_EPS or dist(c,nxt['center'])>_EPS or
                        total*nxt['sweep_rad']<=0):break
                total+=nxt['sweep_rad']
                step+=1
            if step==len(edges) or abs(abs(total)-pi)>1.e-6:continue
            nxt=edges[(j+step)%len(edges)]
            if 'radius' in nxt or 'semi_major' in nxt:continue
            a=e['a']
            b=nxt['a']
            if abs(dist(a,b)-2*r)>4*_EPS:continue
            dx=(a[0]-c[0])/r
            dy=(a[1]-c[1])/r
            if any(abs(dx*(p[1]-c[1])-dy*(p[0]-c[0]))>4*_EPS
                   for p in (prev['a'],nxt['b'])):continue
            if any(dist(c,q['center'])<_EPS for q in result):continue
            result.append(dict(region=i,edges=[(j+k)%len(edges) for k in range(step)],
                               center=c,radius=r,ends=[a,b]))
    return result


def _solve(solid,view,spec,bounds,*,ellipse_rims=False):
    from OCP.gp import gp_Ax3,gp_Dir,gp_Pln,gp_Pnt
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common,BRepAlgoAPI_Cut
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.TopAbs import TopAbs_FACE,TopAbs_IN,TopAbs_ON
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopoDS import TopoDS
    k=abs(AXES[view][2])-1
    at=spec['at']
    if not bounds[0][k]+_EPS<at<bounds[1][k]-_EPS:
        raise Unclear('截面应穿过实体内部，普通端面不能当作断口')
    coincident=[]
    for f in _objects(solid,TopAbs_FACE):
        surface=BRepAdaptor_Surface(TopoDS.Face(f))
        if surface.GetType()!=GeomAbs_Plane:continue
        plane=surface.Plane()
        if (abs(plane.Location().Coord()[k]-at)<_EPS and
                abs(plane.Axis().Direction().Coord()[k])>1.-1.e-12):
            if spec['kind']=='break':
                raise Unclear('断开位置遇台肩，需先选定断开处的实际横截面')
            if (abs(plane.Location().Coord()[k]-at)>1.e-8 or
                    max(abs(q) for i,q in enumerate(plane.Axis().Direction().Coord()) if i!=k)>1.e-10):
                raise Unclear('剖切位置接近既有表面，核实坐标及倾斜角度')
            coincident.append(TopoDS.Face(f))
    r,u,n=map(_basis,AXES[view])
    center=[0.,0.,0.]
    center[k]=at
    plane=gp_Pln(gp_Ax3(gp_Pnt(*center),gp_Dir(*n),gp_Dir(*r)))
    span=max(abs(v) for pair in bounds for v in pair)+1.
    cuts=[-span,span,-span,span]
    result={'regions':[]}
    if spec['kind']!='break':
        result['trace']=_mark(spec,view,bounds)
    if spec['kind']=='half':
        i,d=_SIDE[spec['side']]
        cuts[2*i+int(d<0)]=spec['divider']
    if '_strip' in spec:
        i,l,h=spec['_strip']
        cuts[2*i:2*i+2]=[l,h]
    tool=BRepBuilderAPI_MakeFace(plane,*cuts).Face()
    op=BRepAlgoAPI_Common(solid,tool)
    if not op.IsDone() or op.Shape().IsNull():raise Unclear('未得到实际剖切边界')
    section=op.Shape()
    if coincident:
        # Common() also returns original ledges. Only the interior of the
        # solid newly cut by the plane can carry section lining.
        from OCP.BRepCheck import BRepCheck_Analyzer
        trim=BRepAlgoAPI_Cut()
        shape_list=type(trim.Arguments())
        args,tools=shape_list(),shape_list()
        args.Append(section)
        for face in coincident:tools.Append(face)
        trim.SetArguments(args)
        trim.SetTools(tools)
        trim.SetNonDestructive(True)
        trim.Build()
        if not trim.IsDone() or trim.Shape().IsNull() or not BRepCheck_Analyzer(trim.Shape()).IsValid():
            raise Unclear('未能区分原有表面与新切材料')
        section=trim.Shape()
        result['coincident_faces']=len(coincident)
    faces=[TopoDS.Face(f) for f in _objects(section,TopAbs_FACE)]
    if not faces:raise Unclear('该剖切位置无材料，核实起算坐标及方向')
    result['regions']=[_region(f,view,ellipse_rims=ellipse_rims) for f in faces]
    result['area_mm2']=sum(a['area_mm2'] for a in result['regions'])
    if spec['kind']=='full' and '_strip' not in spec:
        marks=groove_centers(result['regions'])
        if marks:result['groove_centers']=marks
        if 'passages' in spec:
            from section_passage import from_regions
            result['passages']=[dict(id=q['id'],**from_regions(result['regions'],q['entry'],q['back']))
                                for q in spec['passages']]
    material_faces=faces
    partial=any(name in spec for name in ('shaft_axis','ribs','solid_ends'))
    if partial:
        if 'solid_ends' in spec:
            from section_solid_ends import resolve
        elif 'ribs' in spec:
            from section_ribs import resolve
        else:
            from shaft_sections import resolve
        faces=resolve(solid,section,view,spec,result)
        result['regions']=[_region(f,view) for f in faces]
        result['area_mm2']=sum(a['area_mm2'] for a in result['regions'])
    result['status']='planned'
    if 'shown' in spec:
        checks=[]
        for p in spec['shown']:
            x,y=p['xy']
            point=gp_Pnt(*(a+x*b+y*c for a,b,c in zip(center,r,u)))
            values=[BRepClass_FaceClassifier(f,point,_EPS).State() for f in faces]
            wanted=None if TopAbs_ON in values else TopAbs_IN in values
            action=('review_boundary' if wanted is None else
                    'keep' if wanted==p['hatched'] else 'add_hatch' if wanted else 'clear_hatch')
            check=dict(p,material=wanted,agrees=action=='keep',action=action)
            if partial:
                states=[BRepClass_FaceClassifier(f,point,_EPS).State() for f in material_faces]
                check.update(lining_required=wanted,
                             material=None if TopAbs_ON in states else TopAbs_IN in states)
            checks.append(check)
        result['status']='agrees' if all(t['agrees'] for t in checks) else 'review'
        result['checks']=checks
    if 'passages' in result and any('through' not in q for q in result['passages']):
        result['status']='review'
    if 'shown_side' in spec:
        same=spec['shown_side']==spec['side']
        result.update(shown_side=spec['shown_side'],action='keep' if same else 'switch_half')
        if not same:result['status']='review'
        elif result['status']=='planned':result['status']='agrees'
    return result


def sections(solid,view,requests,*,ellipse_rims=False):
    """Each proposed material patch is specific to a plane and to this solid."""
    if not isinstance(requests,list) or not isinstance(view,str) or view not in AXES:
        raise ValueError('须按正投影视图给出断口或剖切方案')
    if not requests:return []
    bounds=_bounds(solid)
    out=[]
    ids=set()
    for source in requests:
        if not isinstance(source,dict) or source.get('kind') not in ('break','full','half','offset','removed'):
            raise ValueError('选择断口、移出断面、全剖、半剖或阶梯剖')
        spec=dict(source)
        kind=spec['kind']
        keys={'id','kind','at'}
        optional={'shown'}
        if kind=='offset':
            keys={'id','kind','parent','cut_path'}
            optional.update(['arrows','linework'])
        elif kind=='removed':
            keys.add('parent')
            optional.add('linework')
            spec.setdefault('linework',{})
        elif kind!='break':
            optional.add('linework')
            keys.add('parent')
            optional.update(['marking','adjacent','symmetry','shaft_axis','ribs'])
            if kind=='full':optional.add('solid_ends')
            if len({'ribs','solid_ends','shaft_axis'}&set(spec))>1:
                raise ValueError('肋板、一体轴端与局部轴剖视须分别处理')
            if 'shaft_axis' in spec and spec['shaft_axis'] not in ('X','Y','Z'):
                raise ValueError('已确认的实心轴用模型 X、Y 或 Z 轴指定方向')
        if kind=='full' and 'passages' in spec:
            from section_passage import probes
            optional.add('passages')
            probes(spec['passages'])
        from_path=kind=='half' and 'cut_path' in spec
        if kind=='half':
            optional.add('shown_side')
            if 'shown_side' in spec and (not isinstance(spec['shown_side'],str) or spec['shown_side'] not in _SIDE):
                raise ValueError('待比对的半剖方向有误')
            if from_path:
                keys.remove('at')
                keys.add('cut_path')
                if 'arrows' in spec and spec['arrows'] is None:raise ValueError('剖切方向不可为空')
                optional.add('arrows')
            else:
                keys.update(['side','divider'])
                if not isinstance(spec.get('side'),str) or spec['side'] not in _SIDE:
                    raise ValueError('须指明目标视图的剖切半侧')
                spec['divider']=number(spec.get('divider'))
        if not keys<=set(spec) or set(spec)-keys-optional:raise ValueError('剖切参数不完整或有误')
        if 'linework' in spec:
            from section_linework import _input
            _input(spec['linework'],sections=True)
            if 'shaft_axis' in spec:raise ValueError('装配局部剖须另查未剖零件的遮挡')
        if not from_path and kind!='offset':spec['at']=number(spec['at'])
        name=spec['id']
        if not isinstance(name,str) or not name.strip() or name in ids:raise ValueError('截面须有唯一名称')
        ids.add(name)
        if 'shown' in spec:
            if not isinstance(spec['shown'],list) or not spec['shown']:raise ValueError('待比对的剖面区域为空')
            for q in spec['shown']:
                if (not isinstance(q,dict) or set(q)!={'xy','hatched'} or
                        type(q['hatched'])!=bool):raise ValueError('须提供坐标和有无剖面线')
                xy(q['xy'])
        row=dict(id=name,kind=kind)
        try:
            if from_path:
                row.update(cut_path=spec['cut_path'],parent=spec['parent'])
                if 'arrows' in spec:row['arrows']=spec['arrows']
                spec.update(half_from_path(view,spec['parent'],spec['cut_path'],spec.get('arrows')))
            if kind=='offset':
                from parallel_cuts import solve
                row.update(parent=spec['parent'],cut_path=spec['cut_path'])
                row.update(solve(solid,view,spec,bounds))
            else:
                row.update(at=spec['at'])
                if kind=='half':row.update(side=spec['side'],divider=spec['divider'])
                allow=ellipse_rims and kind=='full' and not (
                    set(spec)&{'ribs','solid_ends','shaft_axis','passages'})
                row.update(_solve(solid,view,spec,bounds,ellipse_rims=allow))
            if 'linework' in spec:
                from section_linework import attach
                try:attach(solid,view,spec,bounds,row)
                except (Unclear,RuntimeError) as exc:
                    row.update(status='review',linework=dict(reason=str(exc)))
        except (Unclear,RuntimeError) as e:
            row.update(status='uncertain',reason=str(e),regions=[])
        out.append(row)
    return out
