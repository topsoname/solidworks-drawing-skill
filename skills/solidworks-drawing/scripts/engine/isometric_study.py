"""Read-only isometric or front oblique study of one solid, optionally cut by an L.

An oblique camera sees into the removed quadrant. Each new exposed patch
faces the eye; any ray from it towards the eye stays in that open quadrant.
This does not hold for part-depth cutaways, multiple bodies or other cameras.
"""
from math import atan2, ceil, cos, dist, isfinite, pi, sin, sqrt, tau
from projection_intervals import number, xy
from section_planes import AXES, _bounds, _objects, sections
from step_sight import _basis, _encode_edges

_E=1.e-5


def _point(row):
    if not isinstance(row,(list,tuple)) or len(row)!=3:raise ValueError('需要三维点')
    return tuple(map(number,row))


def _eye(signs):
    x,y,z=_point(signs)
    if any(abs(q)!=1 for q in (x,y,z)):raise ValueError('正等测方向分量应为 1 或 -1')
    return int(x),int(y),int(z)


def _q(eye,pt):
    """Sheet x right, y down. Each projected basis vector has unit length."""
    u,v,w=eye
    x,y,z=pt
    return (u*y-v*x)*(.5*sqrt(3)),.5*w*(u*x+v*y)-z


def _cut(solid,eye,cut):
    from OCP.gp import gp_Pnt
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from study_union import simplified_section
    if (not isinstance(cut,dict) or set(cut)!={'parent','cut_path','arrows','lining'}
            or cut['parent'] not in AXES or cut['arrows'] is None):
        raise ValueError('单件剖切给出母视、折线和两个箭头')
    lining=cut['lining']
    ribs=lining.get('ribs') if isinstance(lining,dict) and set(lining)=={'ribs'} else None
    if lining!='solid' and (not isinstance(ribs,dict) or not ribs):
        raise ValueError('先确认单件剖切为普通材料还是含纵剖肋板')
    ribs=ribs or {}
    spec=dict(id='quarter',kind='half',parent=cut['parent'],cut_path=cut['cut_path'],
              arrows=cut['arrows'])
    low,high=([q+d for q in a] for a,d in zip(_bounds(solid),(-1.,1.)))
    axis=abs(AXES[cut['parent']][2])-1
    faces={}
    for i,sign in enumerate(eye):
        if i==axis:continue
        view=next(k for k,v in AXES.items() if v[2]==sign*(i+1))
        request=dict(spec,ribs=ribs[view]) if view in ribs else spec
        row,=sections(solid,view,[request])
        if row['status']!='planned':
            raise ValueError(row.get('reason','未取得完整材料剖面'))
        (low if sign==1 else high)[i]=row['at']
        faces[view]=row
    if set(ribs)-set(faces):raise ValueError('肋板剖面与观察方向不符')
    tool=BRepPrimAPI_MakeBox(gp_Pnt(*low),gp_Pnt(*high)).Shape()
    op=BRepAlgoAPI_Cut()
    args,tools=type(op.Arguments())(),type(op.Arguments())()
    args.Append(solid);tools.Append(tool)
    op.SetArguments(args);op.SetTools(tools);op.SetNonDestructive(True)
    op.Build()
    return simplified_section(op),faces


def _cabinet(eye,p):
    """Viewed from the front. Keep X,Z true, send Y to a 45° half-axis."""
    x,y,z=p
    return x+eye[0]*sqrt(.125)*y,-z-eye[2]*sqrt(.125)*y


def _project(part,eye,scale,*,curved=None,cabinet=False):
    from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
    from OCP.HLRBRep import HLRBRep_Algo,HLRBRep_HLRToShape
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.GCPnts import GCPnts_QuasiUniformDeflection
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from OCP.BRepLib import BRepLib
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line
    if cabinet:
        if eye[1]!=-1:raise ValueError('正面斜二测的视点应在模型 Y 负侧')
        # Visibility must be computed along the oblique rays, before
        # the image is sheared into the front plane. Keep the B-rep rigid.
        u,v=eye[0]*sqrt(.125),eye[2]*sqrt(.125)
        axes=gp_Ax2(gp_Pnt(),gp_Dir(u,-1,v),gp_Dir(1,u,0))
        a=sqrt(1+u*u)
        b=u*v/a
        height=sqrt(1+u*u+v*v)/a
        f=sqrt(1+u*u+v*v)*scale  # largest possible stretch
        def sheet(p):return (a*p.X()*scale,-(b*p.X()+height*p.Y())*scale)
    else:
        axes=gp_Ax2(gp_Pnt(),gp_Dir(*eye),gp_Dir(-eye[1],eye[0],0))
        f=sqrt(1.5)*scale
        def sheet(p):return (p.X()*f,-p.Y()*f)
    algo=HLRBRep_Algo()
    algo.Add(_encode_edges(part))
    algo.Projector(HLRAlgo_Projector(axes))
    algo.Update();algo.Hide()
    drawing=HLRBRep_HLRToShape(algo)
    for edges in (drawing.VCompound(),drawing.OutLineVCompound()):
        if edges.IsNull():continue
        BRepLib.BuildCurves3d_s(edges)
        for raw in _objects(edges,TopAbs_EDGE):
            c=BRepAdaptor_Curve(TopoDS.Edge(raw))
            if c.GetType()==GeomAbs_Line:
                pts=[c.Value(t) for t in (c.FirstParameter(),c.LastParameter())]
            else:
                if curved is not None:curved.append(True)
                spline=GCPnts_QuasiUniformDeflection(c,.008/f)
                if not spline.IsDone() or spline.NbPoints()<2:
                    raise ValueError('曲线离散失败，检查轴测轮廓')
                pts=[spline.Value(i+1) for i in range(spline.NbPoints())]
            yield [sheet(p) for p in pts]


def _hatch_rim(ring,view,at,project,scale):
    u,v=map(_basis,AXES[view][:2])
    k=abs(AXES[view][2])-1
    def to_sheet(x,y):
        pt=[x*a+y*b for a,b in zip(u,v)]
        pt[k]=at
        return project(pt)
    def arc(center,r,a,sweep):
        # A chord on the projected ellipse deviates by at most .008 mm.
        n=max(2,ceil(abs(sweep)*sqrt(r*scale*sqrt(1.5)/.064)))
        if n>100000:raise ValueError('轴测圆弧超出绘图范围')
        for i in range(n):
            b=a+sweep*i/n
            yield to_sheet(center[0]+r*cos(b),center[1]+r*sin(b))
    if 'radius' in ring:
        yield from arc(ring['center'],ring['radius'],0,tau)
        return
    for e in ring['edges']:
        if 'radius' in e:
            x,y=e['center']
            a=atan2(e['a'][1]-y,e['a'][0]-x)
            yield from arc(e['center'],e['radius'],a,e['sweep_rad'])
        else:yield to_sheet(*e['a'])


def _anchor_xyz(anchor):
    if ('point' in anchor)==('views' in anchor):raise ValueError('选择三维起点或多视图交点')
    if 'point' in anchor:return _point(anchor['point'])
    views=anchor['views']
    if not isinstance(views,dict) or set(views)-set(AXES):raise ValueError('需配准的基本投影视图')
    result=[None]*3
    for name,pos in views.items():
        for axis,value in zip(AXES[name],xy(pos)):
            z=value if axis>0 else -value
            i=abs(axis)-1
            if result[i] is not None and abs(result[i]-z)>_E:
                raise ValueError('起点的同名投影不一致')
            result[i]=z
    if None in result:raise ValueError('起点缺少另一方向的定位')
    return tuple(result)


def _anchor(anchor,solid,part,project,scale):
    from OCP.TopAbs import TopAbs_VERTEX
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool
    if (not isinstance(anchor,dict) or set(anchor)-{'point','views','kind','tag','lowest','at'}
            or type(anchor.get('lowest',False))!=bool):
        raise ValueError('指定起点、可选代号、纸面位置及是否为最低点')
    p=_anchor_xyz(anchor)
    kind=anchor.get('kind','vertex')
    actual=any(dist(BRep_Tool.Pnt_s(TopoDS.Vertex(v)).Coord(),p)<_E
               for v in _objects(part,TopAbs_VERTEX))
    guides=[]
    if kind=='vertex':
        if not actual:raise ValueError('指定起点并非保留体的实际顶点')
    elif kind=='envelope':
        # Use the source part: a subsequent cut must not change a point
        # defined by the original overall dimensions.
        low,high=_bounds(solid)
        for i,(z,l,h) in enumerate(zip(p,low,high)):
            if min(abs(l-z),abs(h-z))>_E:raise ValueError('起点不在原实体包围盒的角上')
            if i<2:
                end=list(p)
                end[i]+=(1 if abs(l-z)<_E else -1)*min(10./scale,h-l)
                guides.append([project(p),project(end)])
    else:raise ValueError('起点来源须为实体顶点或外形包络角')
    return p,actual,guides


def _arc_guides(curves,k,p,r,at):
    # Use the trimmed edge. A radius and an axis alone do not identify
    # the side of an interrupted rim.
    u,v=(k+1)%3,(k+2)%3
    corners=set()
    for arc in curves:
        start,stop=arc.FirstParameter(),arc.LastParameter()
        n=round((stop-start)/(pi/2))
        if n not in (1,2) or abs(stop-start-n*pi/2)>1.e-7:continue
        nodes=[]
        for i in range(n+1):
            xyz=arc.Value(start+(stop-start)*i/n).Coord()
            q=tuple((xyz[j]-p[j])/r for j in (u,v))
            ix=tuple(round(t) for t in q)
            if dist(q,ix)>1.e-7 or sum(abs(a) for a in ix)!=1:break
            nodes.append(ix)
        if len(nodes)==n+1:
            corners.add(min(tuple(nodes),tuple(reversed(nodes))))
    if len(corners)!=1:raise ValueError('需要唯一的轴向四分之一圆或半圆弧')
    nodes=corners.pop()
    guides=[]
    for a,b in zip(nodes,nodes[1:]):
        # Endpoint tangents intersect at the corner of one quadrant.
        x,y=a[0]+b[0],a[1]+b[1]
        guides.append([at(*a),at(x,y),at(*b)])
        guides.append([at(0,0),at(x,y)])
        guides.append([at(x/sqrt(2),0),at(x/sqrt(2),y/sqrt(2)),at(0,y/sqrt(2))])
    axes=[]
    for i in (0,1):
        s=[pt[i] for pt in nodes]
        def end(t):return at(0,t) if i else at(t,0)
        axes.append([end(min(s)-.08),end(max(s)+.08)])
    return guides,axes


def _trimmed_guides(curves,k,p,r,at,witness):
    """Follow a genuine trimmed arc. Endpoints alone cannot select major arcs."""
    w=_point(witness)
    arcs={}
    for curve in curves:
        a,b=curve.FirstParameter(),curve.LastParameter()
        if b-a>=tau-1.e-8:continue
        cir=curve.Circle().Position()
        x=cir.XDirection().Coord()
        y=cir.YDirection().Coord()
        offsets=[q-t for q,t in zip(w,p)]
        theta=atan2(sum(t*d for t,d in zip(y,offsets)),sum(t*d for t,d in zip(x,offsets)))
        t=a+(theta-a)%tau
        if min(t-a,b-t)*r<=_E or dist(curve.Value(t).Coord(),w)>_E:continue
        def xyz(t):return tuple(round(v,8) for v in curve.Value(t).Coord())
        node=tuple(map(xyz,(a,(a+b)*.5,b)))
        arcs[min(node,node[::-1])]=(curve,a,b)
    if len(arcs)!=1:raise ValueError('给出实际圆弧内部一点，不选整圆、端点或缺口')
    curve,a,b=next(iter(arcs.values()))
    u,v=(k+1)%3,(k+2)%3
    def unit(t):
        pt=curve.Value(t).Coord()
        return tuple((pt[i]-p[i])/r for i in (u,v))
    x,y=unit(a)
    start=atan2(y,x)
    # A mirrored axis frame may flip the parametric direction.
    x2,y2=unit(a+min(.01,(b-a)*.25))
    sign=1 if x*y2>y*x2 else -1
    grid=[a,b]
    for i in range(4):
        t=a+(sign*(i*pi*.5-start))%tau
        if min(t-a,b-t)>1.e-7:grid.append(t)
    grid.sort()
    nodes=[unit(t) for t in grid]
    guides=[]
    for i,(s,t) in enumerate(zip(grid,grid[1:])):
        A,B=nodes[i:i+2]
        # Meet tangents in the circle plane before projecting into the drawing.
        d=1+A[0]*B[0]+A[1]*B[1]
        corner=at(*[(q+z)/d for q,z in zip(A,B)])
        guides.append([at(*A),corner,at(*B)])
        guides.append([at(0,0),at(*unit(.5*(s+t))),corner])
    axes=[]
    for dim in (0,1):
        a0,b0=min(0.,*(q[dim] for q in nodes)),max(0.,*(q[dim] for q in nodes))
        ends=[a0-.08,b0+.08]
        axes.append([at(0,t) if dim else at(t,0) for t in ends])
    return guides,axes,dict(center=list(p),radius_mm=r,axis='XYZ'[k],
                            ends=[list(curve.Value(t).Coord()) for t in (a,b)],
                            sweep_deg=(b-a)*360/tau,segments=len(nodes)-1)


def _guides(solid,requests,project,scale,eye,visible):
    """Guide boxes may only refer to circular edges existing before the cut."""
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Circle
    if not isinstance(requests,list):raise ValueError('给出需作辅助图的圆')
    if not requests:return [],[],[],[]
    circles=[]
    for edge in _objects(solid,TopAbs_EDGE):
        c=BRepAdaptor_Curve(TopoDS.Edge(edge))
        if c.GetType()==GeomAbs_Circle:circles.append((c,c.Circle()))
    guides=[];centers=[];seen={};trimmed=[]
    masters=[];repeat=[]
    for q in requests:
        if (not isinstance(q,dict) or set(q)-{'center','radius','axis','arc','repeat_visible','through'} or not {'center','radius','axis'}<=set(q)
                or type(q.get('arc',False))!=bool or type(q.get('repeat_visible',False))!=bool
                or q['axis'] not in ('X','Y','Z')):raise ValueError('指定轴向、圆心和半径')
        k='XYZ'.index(q['axis'])
        p=_point(q['center']);r=number(q['radius'])
        matches=[curve for curve,a in circles if dist(a.Location().Coord(),p)<_E and
                 abs(a.Radius()-r)<_E and abs(a.Axis().Direction().Coord()[k])>1.-1e-12]
        if r<=_E or not matches:raise ValueError('没有对应的模型圆边，检查中心、轴向和半径')
        arc=q.get('arc',False)
        if q.get('repeat_visible') and (k,p,r) not in repeat:repeat.append((k,p,r))
        through=_point(q['through']) if 'through' in q else None
        if through and (not arc or q.get('repeat_visible')):
            raise ValueError('实际圆弧选点须和 arc 一起使用，不能外推到其他截面')
        if (k,p,r) in seen:
            if (arc,through)!=seen[k,p,r]:
                raise ValueError('同一圆位只指定一次辅助线范围')
            continue
        seen[k,p,r]=(arc,through)
        def at(a,b):
            pt=list(p)
            pt[(k+1)%3]+=a*r;pt[(k+2)%3]+=b*r
            return project(pt)
        if arc:
            if through:
                rows,axes,record=_trimmed_guides(matches,k,p,r,at,through)
                trimmed.append(record)
            else:
                rows,axes=_arc_guides(matches,k,p,r,at)
            guides.extend(rows)
            centers.extend(axes)
            masters.append((k,p,r,axes))
            continue
        square=[at(x,y) for x,y in [(1,1),(-1,1),(-1,-1),(1,-1)]]
        guides.append(square+[square[0]])
        mid=[at(x,y) for x,y in [(0,1),(-1,0),(0,-1),(1,0)]]
        span=1+min(.35,2/(scale*r))
        axes=[[at(0,span),at(0,-span)],[at(-span,0),at(span,0)]]
        centers.extend(axes)
        masters.append((k,p,r,axes))
        for i,c in enumerate(square):
            if dist(mid[i],mid[i-1])**2>2*dist(mid[i],c)**2:
                guides.append([mid[(i+1)%4],c,mid[(i+2)%4]])
    from isometric_axes import exposed
    more,details=exposed(solid,repeat,project,eye,visible,masters)
    return guides,centers+more,details,trimmed


def _path(points):
    return 'M'+'L'.join(f'{x:.5f},{y:.5f}' for x,y in points)


def _svg(curves,guides,centers,patches,angles,w,h,dx,dy,label,aux=()):
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.6f} {h:.6f}" '
         f'width="{w:.6f}mm" height="{h:.6f}mm">','<defs>']
    for view,angle in angles.items():
        out.append(f'<pattern id="h{view}" width="2.8" height="2.8" patternUnits="userSpaceOnUse" '
                   f'patternTransform="rotate({angle})"><path d="M0 1H2.8" '
                   'stroke="#233542" stroke-width=".17"/></pattern>')
    out.extend(['</defs>',f'<g transform="translate({dx:.6f} {dy:.6f})" '
                'fill="none" stroke-linecap="round" stroke-linejoin="round">'])
    out.extend(aux)
    for view,loops in patches:
        boundary=''.join(_path(loop)+'Z' for loop in loops)
        out.append(f'<path d="{boundary}" fill="url(#h{view})" fill-rule="evenodd"/>')
    for name,data,color,width,dash in (
            ('construction',guides,'#8192a2',.13,''),('axes',centers,'#394b59',.18,' stroke-dasharray="8 1.2 1 1.2"'),
            ('visible',curves,'#172232',.42,'')):
        if not data:continue
        out.append(f'<g id="{name}" stroke="{color}" stroke-width="{width}"{dash}>')
        out.extend(f'<path d="{_path(line)}"/>' for line in data)
        out.append('</g>')
    if label is not None:
        x,y,tag=label
        out.append(f'<text x="{x:.4f}" y="{y+6:.4f}" font-family="sans-serif" '
                   f'font-size="3.5" text-anchor="middle" fill="#172232">{tag}</text>')
    out.append('</g></svg>')
    return '\n'.join(out)


def check_draft(curves,request,*,curved=False):
    """Compare visible crease spans in the draft's own paper frame.

    End-point counts alone miss an absent edge between two existing
    junctions. Preserve occlusion by comparing the projected intervals
    *after* HLR, without auxiliary construction or centre marks.
    """
    from view_corrections import review
    if (not isinstance(request,dict) or not {'origin_mm','visible'}<=set(request)
            or set(request)-{'origin_mm','visible','epsilon_mm'}):
        raise ValueError('给出模型原点在草图中的投影和可见棱线')
    x,y=xy(request['origin_mm'])
    eps=number(request.get('epsilon_mm',.001))
    lines=request['visible']
    if (not isinstance(lines,list) or len(lines)>1500 or
            any(not isinstance(pair,(list,tuple)) or len(pair)!=2 for pair in lines)
            or not 1.e-6<=eps<=.1):
        raise ValueError('直棱轴测草图最多 1500 段，核对图纸毫米误差')
    if curved or any(len(chain)!=2 for chain in curves):
        return dict(status='review',reason='curved_isometric_outline')
    def point(p):
        return p[0]+x,p[1]+y
    ref=[dict(a=point(a),b=point(b),visible=True) for a,b in curves if dist(a,b)>1.e-7]
    if any(dist(e['a'],e['b'])<=2*eps for e in ref):
        return dict(status='review',reason='check_resolution_or_projection')
    return review(ref,dict(visible=lines),epsilon=eps)


def render(solid,plan):
    """Return editable SVG linework and an independent geometric report."""
    from OCP.TopAbs import TopAbs_SOLID
    if not isinstance(plan,dict) or set(plan)-{'projection','eye','scale','cut','circles','guides','axes','anchor','paper','elevations','profiles','auto_axes','draft'}:
        raise ValueError('未知的轴测图条件')
    if sum(1 for _ in _objects(solid,TopAbs_SOLID))!=1:raise ValueError('仅处理单个实体')
    if any(type(plan.get(key,False))!=bool for key in ('elevations','profiles','auto_axes')):
        raise ValueError('辅助立面和纵向轴线使用布尔开关')
    mode=plan.get('projection','isometric')
    if mode not in ('isometric','cabinet'):raise ValueError('选择正等测或正面斜二测')
    cabinet=mode=='cabinet'
    if cabinet and 'cut' in plan:raise ValueError('正面斜二测仅处理未剖实体')
    eye=_eye(plan.get('eye',(-1,-1,1)) if cabinet else plan['eye'])
    scale=number(plan.get('scale',1.))
    if not .0001<=scale<=1000:raise ValueError('比例超出绘图范围')
    frame=_cabinet if cabinet else _q
    def project(pt):return tuple(q*scale for q in frame(eye,pt))
    part,faces=_cut(solid,eye,plan['cut']) if 'cut' in plan else (solid,{})
    curved=[]
    curves=list(_project(part,eye,scale,curved=curved,cabinet=cabinet))
    if not curves:raise ValueError('无可见轴测轮廓')
    guides,centers,repeats,trimmed=_guides(solid,plan.get('circles',[]),project,scale,eye,curves)
    axes=plan.get('axes',[])
    if not isinstance(axes,list):raise ValueError('指定练习图中心线的空间端点')
    for pair in axes:
        if not isinstance(pair,list) or len(pair)!=2:raise ValueError('每根中心线给两个三维端点')
        line=[project(_point(p)) for p in pair]
        if dist(*line)<_E:raise ValueError('中心线投影退化为点')
        centers.append(line)
    automatic=[]
    if plan.get('auto_axes'):
        from isometric_axes import longitudinal
        lines,automatic=longitudinal(part,project,curves,scale,centers)
        centers.extend(lines)
    extra=plan.get('guides',[])
    if not isinstance(extra,list):raise ValueError('需要辅助线数组')
    for line in extra:
        if not isinstance(line,list) or len(line)<2:raise ValueError('一条辅助线须有两个以上三维点')
        guides.append([project(_point(p)) for p in line])
    angles={}
    patches=[]
    areas={}
    relief={}
    for v,row in faces.items():
        i=abs(AXES[v][2])-1
        if 'rib_interfaces' in row:
            relief[v]=dict(material_area_mm2=row['material_area_mm2'],ribs=row['ribs'],
                           interfaces=row['rib_interfaces'])
            for line in row['rib_interfaces']:
                ring=dict(edges=[line,dict(a=line['b'],b=line['a'])])
                curves.append(list(_hatch_rim(ring,v,row['at'],project,scale)))
        angles[v]=(60,-60,0)[i]*eye[0]*eye[1]*eye[2]
        areas[v]=row['area_mm2']
        for region in row['regions']:
            loops=[list(_hatch_rim(r,v,row['at'],project,scale))
                   for r in [region['outer'],*region['openings']]]
            patches.append((v,loops))
    x0,y0=map(min,zip(*(p for line in curves for p in line)))
    x1,y1=map(max,zip(*(p for line in curves for p in line)))
    report=dict(eye=eye,scale=scale,section_mm2=areas,lines=len(curves),repeated_rims=repeats,
                width_mm=x1-x0,height_mm=y1-y0)
    if cabinet:
        report.update(projection=mode,depth_axis_mm=project((0,1,0)))
    if relief:report["unlined_ribs"]=relief
    if trimmed:report['trimmed_arcs']=trimmed
    lo=[x0,y0];hi=[x1,y1]
    for line in guides+centers:
        for p in line:
            for i,val in enumerate(p):
                lo[i]=min(lo[i],val);hi[i]=max(hi[i],val)
    label=None
    fixed=None
    if 'anchor' in plan:
        anchor=plan['anchor']
        p,actual,marks=_anchor(anchor,solid,part,project,scale)
        guides.extend(marks)
        for line in marks:
            for point in line:
                for i,v in enumerate(point):
                    lo[i]=min(lo[i],v)
                    hi[i]=max(hi[i],v)
        x,y=project(p)
        gap=0. if abs(y1-y)<1.e-10 else y-y1
        report.update(anchor_xyz_mm=list(p),anchor_on_vertex=actual,
                      anchor_offset_mm=gap,below_anchor_mm=max(0.,-gap))
        if anchor.get('lowest') and y1-y>.01:
            raise ValueError('模型仍有点低于指定最低点，检查视向或起点')
        if 'at' in anchor:
            if 'paper' not in plan:raise ValueError('给出起点图纸坐标时须指定图幅')
            a,b=xy(anchor['at'])
            fixed=a-x,b-y
        if 'tag' in anchor:
            tag=anchor['tag']
            if not isinstance(tag,str) or len(tag)!=1 or not 'A'<=tag<='Z':
                raise ValueError('起点代号使用单个大写字母')
            label=x,y,tag
            hi[1]=max(hi[1],y+7.)
    aux=[]
    if plan.get('auto_axes'):report['automatic_axes']=automatic
    if plan.get('elevations'):
        from isometric_transfer import elevations
        aux,box,info=elevations(solid,eye,scale,(lo[0]+hi[0])/2,lo[1]-10.)
        report['elevations']=info
        lo=[min(lo[j],box[j]) for j in range(2)]
        hi=[max(hi[j],box[2+j]) for j in range(2)]
    if plan.get('profiles'):
        from isometric_profiles import profiles
        extra,box,info=profiles(solid,scale,(lo[0]+hi[0])/2,lo[1]-10.,hi[0]-lo[0])
        report['profiles']=info
        if box is not None:
            aux.extend(extra)
            lo=[min(lo[j],box[j]) for j in range(2)]
            hi=[max(hi[j],box[2+j]) for j in range(2)]
    w,h=xy(plan.get('paper',[b-a+20 for a,b in zip(lo,hi)]))
    dx,dy=fixed or ((w-lo[0]-hi[0])/2,(h-lo[1]-hi[1])/2)
    if (not all(isfinite(v) for v in (dx,dy,w,h,x0,x1,y0,y1)) or
            min(lo[0]+dx,lo[1]+dy,w-hi[0]-dx,h-hi[1]-dy)<1.99):
        raise ValueError('轴测图超出图纸或留边不足，检查起点、图幅和比例')
    if 'anchor' in plan:report['at']=[x+dx,y+dy]
    report['paper']=[w,h]
    report['origin_mm']=[dx,dy]
    if 'draft' in plan:
        report['draft']=check_draft(curves,plan['draft'],curved=bool(curved))
    return _svg(curves,guides,centers,patches,angles,w,h,dx,dy,label,aux),report
