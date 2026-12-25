"""True boundary of ONE identified flat face, in its registered view.

An auxiliary projection of an entire solid can include an adjacent ledge.
A partial true-shape exercise for that face must not acquire the ledge.
Require actual face membership, outward normal, unobstructed area and full
projected perimeter. Preserve inner wires at the same drawing origin.
"""
from math import dist,fsum,isfinite
from section_scope import vector
from projection_frame import basis
from section_planes import _bounds,_objects,_internal_trace
from section_linework import _record

_E=1.e-6


def _surface(solid,point):
    from OCP.gp import gp_Pnt
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED,TopAbs_IN
    from OCP.TopoDS import TopoDS
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    q=gp_Pnt(*point)
    for raw in _objects(solid,TopAbs_FACE):
        f=TopoDS.Face(raw)
        surf=BRepAdaptor_Surface(f)
        if surf.GetType()!=GeomAbs_Plane:continue
        plane=surf.Plane()
        if plane.Distance(q)>_E or BRepClass_FaceClassifier(f,q,_E).State()!=TopAbs_IN:continue
        sign=-1 if (f.Orientation()==TopAbs_REVERSED)==plane.Direct() else 1
        yield f,[sign*x for x in plane.Axis().Direction().Coord()]


def _measure(f):
    from OCP.TopAbs import TopAbs_WIRE,TopAbs_EDGE
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.TopoDS import TopoDS
    from OCP.GCPnts import GCPnts_AbscissaPoint
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    mass=GProp_GProps()
    BRepGProp.SurfaceProperties_s(f,mass,1.e-9)
    wires=[w for w in _objects(f,TopAbs_WIRE) if not _internal_trace(w)]
    lengths=[]
    for w in wires:
        # Fixed-order integration can miss hundredths of a mm on an ellipse.
        for raw in _objects(w,TopAbs_EDGE):
            c=BRepAdaptor_Curve(TopoDS.Edge(raw))
            lengths.append(GCPnts_AbscissaPoint.Length_s(c,1.e-9))
    return mass.Mass(),len(wires)-1,fsum(lengths)


def _length(e):
    if 'a' in e:return dist(e['a'],e['b'])
    if 'radius' in e:return e['radius']*e['sweep_rad']
    from OCP.GCPnts import GCPnts_AbscissaPoint
    from OCP.gp import gp_Ax2,gp_Elips
    from OCP.GeomAdaptor import GeomAdaptor_Curve
    from OCP.Geom import Geom_Ellipse
    arc=gp_Elips(gp_Ax2(),e['semi_major'],e['semi_minor'])
    c=GeomAdaptor_Curve(Geom_Ellipse(arc))
    u=e['start_rad']
    return GCPnts_AbscissaPoint.Length_s(c,u,u+e['sweep_rad'],1.e-8)


def _isolated(solid,camera,source,edges):
    """Separate a requested true face from the already computed projection.

    Retain the complete view in its own scope. Only return a split if every
    interval of the actual rim is visible there, including partial arcs.
    """
    from step_sight import _project
    from view_corrections import review,_encode
    full,unknown=source if source is not None else _project(solid,camera)
    if unknown or not full:return dict(status='review',reason='unresolved_view')
    try:
        change=review(edges,_encode(full,True))
    except (TypeError,ValueError,OverflowError):
        return dict(status='review',reason='ambiguous_intervals')
    if change['status']=='agrees':
        return dict(status='isolated',excluded=[],revised=_encode(edges,False))
    if change['status']!='different' or change['edits']['add'] or change['edits']['restyle']:
        return dict(status='review',reason='boundary_not_in_projection')
    revised=dict(visible=change['revised']['visible'])
    if change['revised']['hidden'] or review(edges,revised)['status']!='agrees':
        return dict(status='review',reason='inconsistent_face_reprojection')
    return dict(status='isolated',excluded=change['edits']['remove'],revised=revised)


def inspect(solid,camera,request,*,rotation_ok=True,source=None):
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
    from OCP.gp import gp_Vec
    from axial_verify import _common
    from step_sight import _project
    from view_corrections import review
    if (not isinstance(request,dict) or set(request)-{'point','draft','isolate'}
            or type(request.get('isolate',False))!=bool
            or 'point' not in request):
        raise ValueError('只核对指定平面，给出面内实际点和可选的完整边界')
    if 'draft' in request and (not isinstance(request['draft'],dict) or set(request['draft'])!={'visible'}):
        raise ValueError('单面真形只核对本面的内外轮廓实线')
    point=vector(request['point'])
    out=dict(status='review',point=list(point))
    if not rotation_ok:return dict(out,reason='unconfirmed_view_frame')
    choices=list(_surface(solid,point))
    if len(choices)!=1:return dict(out,reason='check_interior_point')
    f,normal=choices[0]
    eye=basis(camera)[2]
    out['outward']=normal
    if dist(eye,normal)>1.e-8:return dict(out,reason='align_to_outward_normal')
    area,holes,length=_measure(f)
    if holes<0 or not all(isfinite(q) and q>_E for q in (area,length)):
        return dict(out,reason='check_face_geometry')
    h=dist(*_bounds(solid))+1.
    corridor=BRepPrimAPI_MakePrism(f,gp_Vec(*(t*h for t in eye)),True).Shape()
    if _common(corridor,solid)>1.e-8:return dict(out,reason='obstructed_face')
    edges,other=_project(f,camera)
    if (not edges or other or any(not e['visible'] for e in edges) or
            abs(fsum(_length(e) for e in edges)-length)>max(1.e-5,length*2.e-6)):
        return dict(out,reason='incomplete_boundary')
    out.update(area_mm2=area,perimeter_mm=length,openings=holes,status='projected',
               visible=[[e['a'],e['b']] if 'a' in e else _record(e) for e in edges])
    if request.get('isolate'):
        result=_isolated(solid,camera,source,edges)
        out['isolation']=result
        if result['status']=='review':
            return dict(out,status='review',reason=result['reason'])
    if 'draft' in request:
        draft=review(edges,request['draft'])
        out.update(status=draft['status'],draft=draft)
    return out
