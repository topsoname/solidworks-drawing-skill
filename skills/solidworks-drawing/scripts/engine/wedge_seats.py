"""Measure rectangular wedge keys in their assembled position (mm).

Resolve the seating plane and both real flanks, then ask for a matched
sloping contact over the journal engagement. No inferred tilt, best-fit
translation, or machining change. Overlap patches refer to the common
assembly axis used for the reported station coordinates.
"""
from collections import defaultdict
from math import hypot
from axial_verify import _bbox, _common, _geometry, _planes
from key_seats import _to_frame, _faces, _covers, _area, _locate, _footprint, _full, TOL
from section_scope import direction, vector
from wedge_key import _analyze


def _r(x):
    return round(x,8)


def _overlap(key,part,role,out):
    patches=[]
    volume=_common(key,part,patches=patches)
    out[role+'_overlap_mm3']=volume
    if volume:
        out['issues'].append('key_material_overlap:'+role)
        out[role+'_collision_x_mm']=sorted([_r(a[0]),_r(b[0])] for a,b in map(_bbox,patches))


def _sides(body):
    sides=defaultdict(list)
    for sign,f in _planes(body,[0,1,0],None):
        a,b=_bbox(f)
        if b[1]-a[1]<TOL:sides[_r(a[1]),sign>0].append((a,b,f))
    return sides


def _flanks(inputs,issues,role,walls,key_sides,half):
    from OCP.gp import gp_Trsf,gp_Vec
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    vals=[]
    for sign in (-1,1):
        source=key_sides.get((_r(sign*half),sign>0),[])
        matches=[]
        for (y,plus),faces in walls.items():
            if plus!=(sign<0) or y*sign<=0:continue
            tr=gp_Trsf()
            tr.SetTranslation(gp_Vec(0,y-sign*half,0))
            if any(min(b[0],v[0])-max(a[0],u[0])>TOL and
                   min(b[2],v[2])-max(a[2],u[2])>TOL and
                   _common(BRepBuilderAPI_Transform(f,tr,False).Shape(),g,True)>1.e-7
                   for a,b,f in source for u,v,g in faces):
                matches.append(y)
        if len(matches)!=1:return
        vals.append(matches[0])
    inputs[role+'_width']=_r(vals[1]-vals[0])
    inputs[role+'_offset']=_r(-sum(vals)/2.)
    if min(abs(v)-half for v in vals)<=TOL:issues.append('no_measurable_side_gap:'+role)


def _slants(body,up,span,zmin):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Plane
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    it=TopExp_Explorer(body,TopAbs_FACE)
    while it.More():
        f=TopoDS.Face(it.Current())
        it.Next()
        surf=BRepAdaptor_Surface(f,True)
        if surf.GetType()!=GeomAbs_Plane:continue
        p=surf.Plane()
        nx,ny,nz=p.Axis().Direction().Coord()
        if abs(ny)>1.e-8 or abs(nz)<1.e-8:continue
        if ((nz>0) ^ (not p.Direct()) ^ (f.Orientation()==TopAbs_REVERSED))!=up:continue
        a,b=_bbox(f)
        if (a[1]>=-TOL or b[1]<=TOL or min(span[1],b[0])-max(span[0],a[0])<=TOL
                or min(a[2],b[2])<=zmin+TOL):continue
        pt=p.Location()
        yield f,[[_r(x),_r(pt.Z()-(x-pt.X())*nx/nz)] for x in (a[0],b[0])]


def _engagement(rings,hole,lo,hi):
    choices=[]
    for (r,inside),intervals in rings.items():
        if inside!=hole or not lo[2]+TOL<r<hi[2]-TOL:continue
        if not any(min(hi[0],v)>max(lo[0],u)+TOL for u,v in intervals):continue
        a,b=lo[0],hi[0]
        if hole:
            a=max(a,min(u for u,v in intervals))
            b=min(b,max(v for u,v in intervals))
        if b>a+TOL and _covers(intervals,a,b):choices.append((r,a,b))
    if len(choices)==1:return choices[0]


def measure(shaft,key,hub,axis,origin,*,slope=None):
    shapes=dict(shaft=shaft,key=key,hub=hub)
    for shape in shapes.values():_geometry(shape)
    v,radial=_to_frame(shapes,direction(axis),vector(origin))
    issues=[]
    out=dict(radial=list(radial),issues=issues)
    for role in ('shaft','hub'):_overlap(v['key'],v[role],role,out)
    lo,hi=_bbox(v['key'])
    if min(lo[2],hi[2]-lo[2],hi[1],hi[0]-lo[0])<=TOL or abs(lo[1]+hi[1])>TOL:
        issues.append('confirm_key_orientation')
        return out
    inputs=dict(width=_r(hi[1]-lo[1]))
    if slope is not None:inputs['slope']=slope
    sides=_sides(v['key'])
    for role in ('shaft','hub'):_flanks(inputs,issues,role,_sides(v[role]),sides,hi[1])
    lower=_locate(_faces(v['key'])[0],False,lo[2])
    floor,outer=_faces(v['shaft'])
    _,inner=_faces(v['hub'])
    contact=_footprint(lower,_locate(floor,True,lo[2]),0.)
    base=_area(lower)
    out.update(key_base_mm2=base,land_mm2=contact)
    expected=inputs['width']*(hi[0]-lo[0])
    if not _full(base,expected):issues.append('confirm_rectangular_key')
    inputs['on_floor']=_full(contact,base)
    s=_engagement(outer,False,lo,hi)
    h=_engagement(inner,True,lo,hi)
    inputs['coaxial']=bool(s and h)
    if not (s and h):issues.append('confirm_mating_journals')
    elif h[0]+TOL<s[0]:issues.append('journal_diametral_interference')
    key_faces=list(_slants(v['key'],True,(lo[0],hi[0]),lo[2]))
    if len(key_faces)==1:
        face,top=key_faces[0]
        inputs['key_top']=top
        x,z=top[0]
        y,w=top[1]
        if (not _full(_area([face]),inputs['width']*hypot(y-x,w-z)) or
                abs(x-lo[0])+abs(y-hi[0])>TOL):
            issues.append('confirm_full_key_face')
        if s and h and min(z,w)<=max(s[0],h[0])+TOL:issues.append('confirm_radial_engagement')
    if h:
        r,a,b=h
        out['journal_x_mm']=[_r(a),_r(b)]
        matches=list(_slants(v['hub'],False,(a,b),r))
        if len(matches)==1:
            roof,trace=matches[0]
            inputs['hub_roof']=trace
            if trace[0][0]>a+TOL or trace[-1][0]<b-TOL:issues.append('short_hub_roof')
            if len(key_faces)==1:
                area=_common(face,roof,True)
                projected=area*(y-x)/hypot(y-x,w-z)
                out.update(roof_contact_mm2=area,roof_projected_mm2=projected)
                if not _full(projected,inputs['width']*(b-a)):issues.append('confirm_wedge_contact')
    result=_analyze(inputs,TOL)
    issues.extend(result.pop('issues'))
    out.update(result,measured=inputs)
    return out
