"""Orthogonal quadrant cut of a registered assembly for local study.

Mask *new* faces from the Boolean history, not every face on the plane.
The cut is an illustration. Mates, instance identity, state and the two
cutting planes are supplied in one assembly frame.
"""
from math import sqrt
from exploded_study import _combine, _fit
from isometric_study import _eye, _path, _project
from projection_intervals import number, xy
from section_planes import _bounds, _objects
from section_scope import classify, vector, REGIONS
from study_union import volume


def _tool(bodies,pivot,eye,axis):
    from OCP.gp import gp_Pnt
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    limits=[_bounds(m) for m in bodies.values()]
    lo=[min(p)-1 for p in zip(*(r[0] for r in limits))]
    hi=[max(p)+1 for p in zip(*(r[1] for r in limits))]
    for i,e in enumerate(eye):
        if i==axis:continue
        if not lo[i]+1<pivot[i]<hi[i]-1:raise ValueError('两剖切平面均应穿过装配范围')
        (lo if e>0 else hi)[i]=pivot[i]
    return BRepPrimAPI_MakeBox(gp_Pnt(*lo),gp_Pnt(*hi)).Shape()


def _remove(solid,tool,pivot,eye,axis):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    from OCP.TopoDS import TopoDS
    from OCP.GeomAbs import GeomAbs_Plane
    lo,hi=_bounds(solid)
    sides=[i for i in range(3) if i!=axis]
    if any((hi[i] if eye[i]>0 else lo[i])*eye[i]<=pivot[i]*eye[i]+1.e-8 for i in sides):
        return solid,1.,{}
    if all((lo[i] if eye[i]>0 else hi[i])*eye[i]>=pivot[i]*eye[i]-1.e-8 for i in sides):
        return None,0.,{}
    op=BRepAlgoAPI_Cut()
    op.SetNonDestructive(True)
    objects,tools=type(op.Arguments())(),type(op.Arguments())()
    objects.Append(solid)
    tools.Append(tool)
    op.SetArguments(objects)
    op.SetTools(tools)
    op.Build()
    if not op.IsDone():raise ValueError('装配剖切失败')
    raw=op.Shape()
    if raw.IsNull() or not BRepCheck_Analyzer(raw).IsValid():
        raise ValueError('装配剖切无效')
    if not any(True for _ in _objects(raw,TopAbs_SOLID)):
        raise ValueError('非整件移除却无剩余实体')
    fraction=volume(raw)/volume(solid)
    if fraction>1.+1.e-7:raise ValueError('剖切后材料增加')
    faces={}
    original=[]
    for f in _objects(solid,TopAbs_FACE):
        original.append(f)
        original.extend(op.Modified(f))
    for side in _objects(tool,TopAbs_FACE):
        for f in op.Modified(side):
            if any(a.IsSame(f) for a in original):continue
            surface=BRepAdaptor_Surface(TopoDS.Face(f))
            if surface.GetType()!=GeomAbs_Plane:raise ValueError('新增面并非平面')
            plane=surface.Plane()
            direction=plane.Axis().Direction().Coord()
            k=max(range(3),key=lambda i:abs(direction[i]))
            at=plane.Location().Coord()[k]
            if k==axis or abs(at-pivot[k])>1.e-6 or abs(direction[k])<1.-1.e-10:
                raise ValueError('新增面未对应剖切位置')
            faces.setdefault(k,[]).append(f)
    if not faces:
        if abs(fraction-1.)<1.e-7:return solid,1.,{}
        raise ValueError('实体被切除但未识别新剖切面')
    return raw,fraction,faces


def _requirements(bodies,plan):
    if (not isinstance(plan,dict) or set(plan)-{'parts','axis','eye','pivot','preserve',
            'styles','scale','resolution','paper','margins'}):
        raise ValueError('有未识别的立体剖切字段')
    if len(bodies)<2 or not all(isinstance(k,str) and k.strip() for k in bodies):
        raise ValueError('指定两个以上的独立装配实例')
    part=plan.get('parts')
    if not isinstance(part,dict) or set(part)!=set(bodies):
        raise ValueError('逐一指定每个装配实例的实际用途')
    if plan.get('axis') not in ('X','Y','Z'):raise ValueError('两剖切平面的交线应平行于 X、Y 或 Z')
    keep=plan.get('preserve',[])
    if not isinstance(keep,list) or not all(isinstance(k,str) and k in bodies for k in keep) or len(set(keep))!=len(keep):
        raise ValueError('只可保留已列实例，名称不可重复')
    styles=plan.get('styles',{})
    if not isinstance(styles,dict) or set(styles)-set(bodies):raise ValueError('剖面线样式须对应现有实例')
    for style in styles.values():
        if xy(style)[1]<.5:raise ValueError('图面线距至少 0.5 mm')
    return 'XYZ'.index(plan['axis']),set(keep),styles


def section(bodies,plan):
    """Prepare a copy-free set of intact and newly cut shapes and a face mask."""
    from axial_verify import _geometry
    if isinstance(plan,dict) and 'bearings' in plan:
        from bearing_section import bind
        plan=dict(plan)
        groups=plan.pop('bearings')
        plan['parts'],plan['styles'],sets=bind(groups,plan.get('parts',{}),bodies,plan.get('styles'))
        if any(k in plan.get('preserve',[]) for g in sets.values() for k in g['roles']):
            raise ValueError('不能同时保留整件并指定其按轴承规定画法处理')
    axis,keep,styles=_requirements(bodies,plan)
    eye,pivot=_eye(plan['eye']),vector(plan['pivot'])
    for m in bodies.values():_geometry(m)
    tool=_tool(bodies,pivot,eye,axis)
    table={}
    output={}
    masks=[]
    used=set()
    for k,m in bodies.items():
        role=plan['parts'][k]
        if isinstance(role,str):role={'role':role}
        if not isinstance(role,dict) or set(role)-{'role','direction','point','reveal'}:
            raise ValueError(k+' 需要核对剖切用途和装配轴线')
        role=dict(role,name=k)
        classify(role,pivot,(1.,0.,0.),.001)
        if role.get('role') in REGIONS:raise ValueError(k+' 不能将局部的齿、肋或腹板规则用于整个零件')
        if k in keep:
            output[k]=m
            table[k]=dict(mode='preserve',fraction=1.)
            continue
        raw,fraction,faces=_remove(m,tool,pivot,eye,axis)
        if not faces:
            if raw is not None:output[k]=raw
            table[k]=dict(mode='removed' if raw is None else 'outside',fraction=fraction)
            continue
        decisions={}
        for i in faces:
            n=tuple(float(eye[i] if j==i else 0) for j in range(3))
            decisions['XYZ'[i]]=classify(role,pivot,n,.001)
        modes={r['mode'] for r in decisions.values()}
        if modes=={'uncut'}:
            output[k]=m
            table[k]=dict(mode='uncut',fraction=1.,planes=decisions)
            continue
        if modes!={'cut'}:
            why=', '.join(f"{plane} {r['reason']}" for plane,r in decisions.items())
            raise ValueError(k+' 须确认局部剖切范围或轴向，'+why)
        used.update(faces)
        count=len(masks)
        a,pitch=xy(styles.get(k,[45 if count%2==0 else -45,2.4+.45*((count//2)%4)]))
        regions=[f for items in faces.values() for f in items]
        masks.append((regions,a,pitch))
        output[k]=raw
        table[k]=dict(mode='cut',fraction=fraction,planes=decisions,
                      faces=len(regions),style=[a,pitch])
    if len(used)!=2:raise ValueError('两剖切平面未同时切到被剖材料，请复核交线和保留件')
    return output,masks,table


def render(bodies,plan):
    from cad_tone import underlay
    parts,masks,table=section(bodies,plan)
    eye=_eye(plan['eye'])
    scale=number(plan['scale'])
    if not .0001<=scale<=1000:raise ValueError('比例超出绘图范围')
    res=plan.get('resolution',7)
    if type(res)!=int or res<3:raise ValueError('剖面线采样密度须至少为每毫米三个像素')
    body=_combine(parts,dict.fromkeys(parts,(0.,0.,0.)))
    lines=list(_project(body,eye,scale))
    if not lines:raise ValueError('未能生成装配轮廓')
    (w,h),origin=_fit((p for line in lines for p in line),plan)
    gray=underlay(body,eye,(-eye[1],eye[0],0),origin,sqrt(1.5)*scale,(w,h),res,sections=masks)
    x,y=origin
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.6f}mm" height="{h:.6f}mm" '
         f'viewBox="0 0 {w:.6f} {h:.6f}">',gray,
         f'<g transform="translate({x:.6f} {y:.6f})" fill="none" stroke="#161616" '
         'stroke-width=".30" stroke-linejoin="round">']
    out.extend(f'<path d="{_path(line)}"/>' for line in lines)
    out.append('</g></svg>')
    return '\n'.join(out),dict(issues=[],eye=eye,origin=origin,paper=(w,h),scale=scale,
                instances=table,section_faces=sum(len(f) for f,_,_ in masks))
