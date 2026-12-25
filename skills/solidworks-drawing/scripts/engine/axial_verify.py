"""Read-only material and actual seat-area check for axial_stack placements.

Supply one closed OCP solid per instance, with radial position and rotation
already fixed. Shapes use mm and the directed axis passes through the common
origin of station coordinates. No edit to the source part or mates is made.
"""
from itertools import combinations
from math import isfinite, fsum
from axial_stack import solve, _q, _value
from section_scope import direction, product


def _geometry(body):
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID
    if (body.IsNull() or body.ShapeType()!=TopAbs_SOLID
            or not BRepCheck_Analyzer(body).IsValid()):
        raise ValueError('每个装配实例须提供单一有效实体')
    p=GProp_GProps()
    BRepGProp.VolumeProperties_s(body,p,True)
    if not isfinite(p.Mass()) or p.Mass()<=1.e-9:
        raise ValueError('实体未闭合、方向反转或体积过小')


def _bbox(body):
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    box=Bnd_Box()
    BRepBndLib.AddOptimal_s(body,box,False,False)
    return box.CornerMin().Coord(),box.CornerMax().Coord()


def _common(a,b,face=False,*,patches=None):
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.TopAbs import TopAbs_SOLID,TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    op=BRepAlgoAPI_Common()
    op.SetNonDestructive(True)
    args,tools=type(op.Arguments())(),type(op.Arguments())()
    args.Append(a)
    tools.Append(b)
    op.SetArguments(args)
    op.SetTools(tools)
    op.Build()
    if not op.IsDone() or op.Shape().IsNull() or not BRepCheck_Analyzer(op.Shape()).IsValid():
        raise RuntimeError('装配求交未完成，复核实体、方向和单位')
    measure=BRepGProp.SurfaceProperties_s if face else BRepGProp.VolumeProperties_s
    it=TopExp_Explorer(op.Shape(),TopAbs_FACE if face else TopAbs_SOLID)
    values=[]
    while it.More():
        p=GProp_GProps()
        measure(it.Current(),p)
        val=p.Mass()
        if not isfinite(val) or val<=1.e-10:
            raise RuntimeError('退化的交集，须复查接触处')
        if patches is not None:patches.append(it.Current())
        values.append(val)
        it.Next()
    return fsum(values)


def _planes(body,axis,station):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    it=TopExp_Explorer(body,TopAbs_FACE)
    while it.More():
        face=TopoDS.Face(it.Current())
        s=BRepAdaptor_Surface(face)
        if s.GetType()==GeomAbs_Plane:
            plane=s.Plane()
            if station is None or abs(product(plane.Location().Coord(),axis)-station)<1.e-6:
                sign=product(plane.Axis().Direction().Coord(),axis)
                # A revolved plane can have an indirect frame. Use dU x dV
                # before applying the topological reversal of the face.
                if not plane.Direct():sign=-sign
                if face.Orientation()==TopAbs_REVERSED:sign=-sign
                if abs(sign)>1.-1.e-12:yield sign,face
        it.Next()


def _moved(bodies,axis,offset,stations):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.gp import gp_Vec,gp_Trsf
    result={}
    for k,body in bodies.items():
        dx=_value(stations[k]-offset[k])
        if not dx:
            result[k]=body
            continue
        t=gp_Trsf()
        t.SetTranslation(gp_Vec(*(x*dx for x in axis)))
        result[k]=BRepBuilderAPI_Transform(body,t,False).Shape()
    return result


def _verify(item,placed,axis,stations,seats):
    bb={k:_bbox(v) for k,v in placed.items()}
    clashes=[]
    for i,j in combinations(placed,2):
        # Only disjoint bounding boxes are a certificate. Never count
        # intersecting boxes as evidence of actual intrusion.
        if any(min(bb[i][1][d],bb[j][1][d])<max(bb[i][0][d],bb[j][0][d])-1.e-7
               for d in range(3)):continue
        volume=_common(placed[i],placed[j])
        if volume:
            clashes.append(dict(instances=[i,j],volume_mm3=volume))
    contact=[]
    for link in seats:
        i,u=link['a']
        j,v=link['b']
        x,y=[_value(stations[k]+_q(item['parts'][k][p])) for k,p in ((i,u),(j,v))]
        area=0.
        if abs(x-y)<1.e-6:
            left=list(_planes(placed[i],axis,x))
            right=list(_planes(placed[j],axis,y))
            area=fsum(_common(f,g,True) for a,f in left for b,g in right if a*b<0)
        contact.append(dict(id=link['id'],gap_mm=y-x,area_mm2=area))
    issues=['material_overlap'] if clashes else []
    for seat in contact:
        if seat['area_mm2']<=1.e-8:issues.append('seat_not_proved:'+seat['id'])
    return dict(issues=issues,collisions=clashes,seats=contact)


def _measure_extent(item,bodies,axis,offsets,result):
    """Model extents include protruding hardware, with current poses removed."""
    from axial_stack import _parts, _edges, _envelope, _span_input
    from terminal_seat import _extrema
    table=_parts(item['parts'])
    declared,reported=_span_input(item,table)
    spans={}
    errors={}
    for k,body in bodies.items():
        a,b=(round(v-_value(offsets[k]),6) for v in _extrema(body,axis))
        if not a<b:raise ValueError('实体投影范围过小，复查单位及方向')
        spans[k]=(_q(a),_q(b))
        if declared and any(abs(v-_value(w))>1.e-5 for v,w in zip((a,b),declared[k])):
            errors[k]=[a,b]
    result['model_spans_mm']={k:[_value(v) for v in pair] for k,pair in spans.items()}
    if errors:
        result['issues'].append('stack_extents_disagree')
        result['extent_differences']=errors
    if 'stack_inconsistent' not in result['issues']:
        ref,base=item['anchor']
        result['model_overall']=_envelope(table,list(_edges(table,item['relations'])),
                                          spans,ref,_q(base))
        # Geometric extremities are to a modelling precision. Keep the exact
        # decimal comparison on the independent nominal chain in solve().
        if 'compare' in item and set(item['compare'])==set(spans):
            actual={k:_q(v) for k,v in item['compare'].items()}
            result['as_drawn_length_mm']=_value(max(actual[k]+s[1] for k,s in spans.items())
                                                -min(actual[k]+s[0] for k,s in spans.items()))


def verify(item,bodies,axis,*,current=None,contact=()):
    """Return diagnostics and the independently determined collision-free trial.

    current maps each body to its present origin station (default zero).
    contact names gap=0 relations where a real end-face seat is required.
    The optional compare positions are evaluated independently as drawn.
    """
    result,exact=solve(item)
    axis=direction(axis)
    if set(bodies)!=set(item['parts']):raise ValueError('实体实例与定位清单不一致')
    if current is None:current=dict.fromkeys(bodies,0)
    if not isinstance(current,dict) or set(current)!=set(bodies):
        raise ValueError('须给每个实体的当前原点位置')
    offsets={k:_q(x) for k,x in current.items()}
    if (not isinstance(contact,(list,tuple)) or any(not isinstance(s,str) for s in contact)
            or len(set(contact))!=len(contact)):
        raise ValueError('实际贴合面按装配关系名称指定')
    seats=[r for r in item['relations'] if r['id'] in contact and r.get('gap')==0]
    if len(seats)!=len(contact):raise ValueError('仅对明确的零距离端面核对贴合面积')
    for b in bodies.values():_geometry(b)
    _measure_extent(item,bodies,axis,offsets,result)
    if 'compare' in item:
        proposal={**exact,**{k:_q(x) for k,x in item['compare'].items()}}
        if len(proposal)==len(bodies):
            shown=_moved(bodies,axis,offsets,proposal)
            result['as_drawn']=_verify(item,shown,axis,proposal,seats)
    if len(exact)!=len(bodies):return result,{}
    trial=_moved(bodies,axis,offsets,exact)
    if 'as_drawn' in result and proposal==exact:
        result['solved']=result['as_drawn']
    else:result['solved']=_verify(item,trial,axis,exact,seats)
    result['issues'].extend(result['solved']['issues'])
    pending=any(r['status']!='verified' for r in result.get('checks',[]))
    pending|=bool(result.get('extent_differences')) or result.get('overall',{}).get('status')=='conflict'
    return result,({} if pending or result['solved']['issues'] else trial)
