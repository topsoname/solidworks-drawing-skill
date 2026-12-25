"""Measure the radial stack of plain parallel keys in positioned solid models.

The caller identifies the mating instances and common axis. The key gives
the radial direction. Work in a local XYZ frame (axial, tangential, radial).
Check actual projected face coverage instead of matching extreme coordinates.
"""
from collections import defaultdict
from math import fsum, hypot
from axial_verify import _bbox, _common, _geometry
from parallel_key import evaluate, _interval
from section_scope import direction, vector, product
from step_preflight import _reversal


TOL=1.e-6


def _to_frame(shapes,axis,origin):
    from OCP.gp import gp_Ax3,gp_Pnt,gp_Dir,gp_Trsf
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    p=GProp_GProps()
    BRepGProp.VolumeProperties_s(shapes['key'],p,True)
    r=[v-o for v,o in zip(p.CentreOfMass().Coord(),origin)]
    u=product(r,axis)
    radial=direction([v-u*a for v,a in zip(r,axis)])
    tr=gp_Trsf()
    tr.SetTransformation(gp_Ax3(gp_Pnt(*origin),gp_Dir(*radial),gp_Dir(*axis)))
    return {k:BRepBuilderAPI_Transform(b,tr,False).Shape() for k,b in shapes.items()},radial


def _faces(body):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane,GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    planes=defaultdict(list)
    rings=defaultdict(list)
    it=TopExp_Explorer(body,TopAbs_FACE)
    while it.More():
        face=TopoDS.Face(it.Current())
        it.Next()
        s=BRepAdaptor_Surface(face,True)
        rev=_reversal(s,face.Orientation()==TopAbs_REVERSED)
        if s.GetType()==GeomAbs_Plane:
            p=s.Plane()
            a=p.Axis().Direction().Z()*(-1 if rev else 1)
            if abs(a)>1.-1.e-12:
                low,high=_bbox(face)
                if high[2]-low[2]<TOL:
                    planes[round(p.Location().Z(),7),a>0].append(face)
        if s.GetType()==GeomAbs_Cylinder:
            c=s.Cylinder()
            o=c.Location()
            if (abs(c.Axis().Direction().X())>1.-1.e-12 and
                    hypot(o.Y(),o.Z())<TOL):
                lo,hi=_bbox(face)
                rings[round(c.Radius(),7),rev].append((lo[0],hi[0]))
    return planes,rings


def _covers(spans,a,b):
    end=a
    for lo,hi in sorted(spans):
        if lo>end+TOL:break
        end=max(end,hi)
    return end>=b-TOL


def _area(faces):
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    result=[]
    for face in faces:
        p=GProp_GProps()
        BRepGProp.SurfaceProperties_s(face,p)
        result.append(p.Mass())
    return fsum(result)


def _footprint(faces,dest,dz):
    from OCP.gp import gp_Trsf,gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    tr=gp_Trsf()
    tr.SetTranslation(gp_Vec(0,0,dz))
    moved=[BRepBuilderAPI_Transform(f,tr,False).Shape() for f in faces]
    return fsum(_common(f,g,True) for f in moved for g in dest)


def _full(covered,total):
    return total>1.e-7 and abs(total-covered)<=max(1.e-7,1.e-7*total)


def _locate(planes,side,z):
    return [f for (level,up),fs in planes.items() if up==side and abs(level-z)<TOL for f in fs]


def measure(shaft,key,hub,axis,origin,*,clearance=None):
    """Inspect *assembled*, symmetric parallel keys. Return observations only."""
    shapes=dict(shaft=shaft,key=key,hub=hub)
    for shape in shapes.values():_geometry(shape)
    if clearance is not None:_interval(clearance)
    a=direction(axis)
    o=vector(origin)
    v,radial=_to_frame(shapes,a,o)
    issues=[]
    out=dict(issues=issues,radial=list(radial))
    for part in ('shaft','hub'):
        vol=_common(v['key'],v[part])
        out[part+'_overlap_mm3']=vol
        if vol:issues.append('key_material_overlap:'+part)
    lo,hi=_bbox(v['key'])
    if lo[2]<=0 or hi[2]-lo[2]<=TOL or abs(hi[1]+lo[1])>TOL:
        issues.append('confirm_key_orientation')
        return out
    bottom,top=round(lo[2],7),round(hi[2],7)
    pl,_=_faces(v['key'])
    lower=_locate(pl,False,bottom)
    upper=_locate(pl,True,top)
    if not lower or not upper:
        issues.append('confirm_parallel_key_faces')
        return out
    floor,outer=_faces(v['shaft'])
    roof,inner=_faces(v['hub'])
    radii=[]
    for rings,inside in ((outer,False),(inner,True)):
        matches=[r for (r,hole),span in rings.items() if hole==inside and
                 bottom+TOL<r<top-TOL and _covers(span,lo[0],hi[0])]
        if len(matches)!=1:
            issues.append('confirm_mating_journals')
            return out
        radii.append(matches[0])
    sr,hr=radii
    contact=_footprint(lower,_locate(floor,True,bottom),0.)
    out.update(key_base_mm2=_area(lower),land_mm2=contact,key_top_mm2=_area(upper))
    if not _full(contact,out['key_base_mm2']):
        issues.append('confirm_key_seating')
        return out
    matches=[]
    for (level,up),fs in roof.items():
        if up or level<=hr+TOL:continue
        cover=_footprint(upper,fs,level-top)
        if cover>1.e-7:matches.append((level,cover))
    # Reliefs, stepped keyways or partial engagement need a different check.
    if len(matches)!=1 or not _full(matches[0][1],out['key_top_mm2']):
        issues.append('confirm_hub_roof')
        return out
    z,area=matches[0]
    out['roof_cover_mm2']=area
    inputs=dict(shaft=dict(diameter=round(2*sr,7),radial=bottom),
                hub=dict(diameter=round(2*hr,7),radial=z),
                height=round(top-bottom,7),on_floor=True,coaxial=True)
    if clearance is not None:inputs['clearance']=clearance
    result=evaluate(inputs)
    issues.extend(result.pop('issues'))
    if 0<result['top_gap_mm'][0]<=TOL:issues.append('below_model_resolution')
    out.update(result,measured=inputs)
    return out


def inspect_keys(specs,bodies,axis):
    if not isinstance(specs,list) or not specs:raise ValueError('须给键连接实例组')
    names=set()
    rows=[]
    for item in specs:
        kind=item.get('kind','parallel_key') if isinstance(item,dict) else None
        if kind not in ('wedge_key','parallel_key'):raise ValueError('须指定受支持的键型')
        option='slope' if kind=='wedge_key' else 'clearance'
        if (not isinstance(item,dict) or set(item)-{'id','kind','shaft','key','hub','origin',option}
                or not {'id','shaft','key','hub','origin'}<=set(item)):
            raise ValueError('须给组名、轴、键、轮毂和轴上一点')
        label=item['id']
        refs=[item[k] for k in ('shaft','key','hub')]
        if (not isinstance(label,str) or label.strip()!=label or not label or label in names
                or any(not isinstance(x,str) or x not in bodies for x in refs) or len(set(refs))!=3):
            raise ValueError('核实键组名及不同的三个装配实例')
        names.add(label)
        if 'clearance' in item:_interval(item['clearance'])
        solve=measure
        if kind=='wedge_key':
            from wedge_seats import measure as solve
            if 'slope' in item:
                from axial_stack import _q
                if not _q(item['slope']):raise ValueError('楔键斜度不能为零')
        row=solve(*(bodies[x] for x in refs),axis,item['origin'],**{option:item.get(option)})
        if ('kind' not in item and 'clearance' not in item and
                'confirm_parallel_key_faces' in row['issues']):
            # A sloping face is a clue, not permission to change the specified fit.
            from wedge_seats import measure as candidate
            alternative=candidate(*(bodies[x] for x in refs),axis,item['origin'])
            if abs(alternative.get('key_top_slope',0.))>TOL:
                row=alternative
                row['issues'].insert(0,'confirm_key_type')
                kind='wedge_key'
        rows.append(dict(id=label,kind=kind,**row))
    return rows
