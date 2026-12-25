"""Optional, read-only STEP preflight for a single part. No SOLIDWORKS or GUI.

A separate reader's indices are never SW face keys or annotation bindings.
This path reads explicit geometry only and cannot establish process intent.
"""
from collections import defaultdict
from math import dist, isfinite, tau
from pathlib import Path


def index(shape,kind):
    from OCP.TopExp import TopExp
    from OCP.OCP.collections import IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher
    table=IndexedMap_TopoDS_Shape_TopTools_ShapeMapHasher()
    TopExp.MapShapes_s(shape,kind,table)
    return table


def read_solid(path):
    """Load one validated STEP solid. Its length unit is converted to mm."""
    path=Path(path)
    if path.suffix.lower() not in ('.stp','.step') or not path.is_file():
        raise ValueError('需提供独立零件的本地 STEP')
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.TopAbs import (TopAbs_SOLID, TopAbs_FACE)
    from OCP.OCP.collections import Sequence_TCollection_AsciiString as UnitNames
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.BRepCheck import BRepCheck_Analyzer

    reader=STEPControl_Reader()
    if reader.ReadFile(str(path))!=IFSelect_RetDone:
        raise ValueError('STEP 未读入')
    lengths=UnitNames()
    reader.FileUnits(lengths,UnitNames(),UnitNames())
    units={lengths.Value(i+1).ToCString().strip().lower() for i in range(lengths.Length())}
    if len(units)!=1 or not units<={
            'millimetre','millimeter','metre','meter','centimetre','centimeter',
            'micrometre','micrometer','inch','foot'}:
        raise ValueError('长度单位缺失、混用或不支持，先查原始文件')
    reader.SetSystemLengthUnit(1.)
    if abs(reader.SystemLengthUnit()-1.)>1.e-10:
        raise ValueError('无法保证毫米单位')
    if reader.NbRootsForTransfer()!=1 or reader.TransferRoots()!=1:
        raise ValueError('只接受一个根实体，装配体需另核实各组件')
    model=reader.OneShape()
    solids=index(model,TopAbs_SOLID)
    if solids.Extent()!=1:
        raise ValueError('只接受一个封闭实体')
    solid=solids.FindKey(1)
    faces=index(solid,TopAbs_FACE)
    if (faces.Extent()!=index(model,TopAbs_FACE).Extent() or
            not BRepCheck_Analyzer(solid).IsValid()):
        raise ValueError('存在脱离实体的曲面或不完整的拓扑')
    prop=GProp_GProps()
    BRepGProp.VolumeProperties_s(solid,prop)
    volume=prop.Mass()
    if not isfinite(volume) or volume<=0:
        raise ValueError('无法核实体积或实体方向')
    return solid,next(iter(units)),volume


def _reversal(surface,rev):
    """Account for indirect analytic surface frames, e.g. turned inner walls."""
    from OCP.GeomAbs import (GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone,
                             GeomAbs_Sphere, GeomAbs_Torus)
    fn={GeomAbs_Plane:surface.Plane,GeomAbs_Cylinder:surface.Cylinder,
        GeomAbs_Cone:surface.Cone,GeomAbs_Sphere:surface.Sphere,
        GeomAbs_Torus:surface.Torus}.get(surface.GetType())
    return (rev != (not fn().Direct())) if fn else rev


def geometry(path,*,views=None):
    """Extract analytic supports and wall adjacency in mm from a single STEP solid."""
    return solid_geometry(*read_solid(path),views=views)


def solid_geometry(solid,source_unit,volume,*,views=None):
    """Reuse the single read and validation by read_solid for multiple checks."""
    from OCP.TopAbs import (TopAbs_FACE, TopAbs_EDGE, TopAbs_REVERSED, TopAbs_FORWARD)
    from OCP.TopExp import TopExp
    from OCP.OCP.collections import (
        IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher as TopTools_IndexedDataMapOfShapeListOfShape)
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from OCP.GeomAbs import (GeomAbs_Plane, GeomAbs_Cylinder, GeomAbs_Cone,
                             GeomAbs_Sphere, GeomAbs_Torus)
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve
    from OCP.BRep import BRep_Tool
    from OCP.GeomAbs import GeomAbs_Circle, GeomAbs_Line, GeomAbs_Ellipse

    def bounds(shape):
        bb=Bnd_Box()
        BRepBndLib.AddOptimal_s(shape,bb,False,False)
        if bb.IsVoid() or bb.IsOpen():
            raise ValueError('无界曲面，须先核实实体范围')
        values=bb.CornerMin().Coord()+bb.CornerMax().Coord()
        if not all(map(isfinite,values)):
            raise ValueError('无界曲面，须先核实实体范围')
        return [round(n,4) for n in values]

    def params(surf,rev):
        typ=surf.GetType()
        if typ==GeomAbs_Plane:
            n=surf.Plane().Axis().Direction().Coord()
            return 4001, [(-a if rev else a) for a in n]
        if typ==GeomAbs_Sphere:
            s=surf.Sphere()
            return 4004,[*s.Location().Coord(),s.Radius()]
        if typ==GeomAbs_Cylinder:
            s=surf.Cylinder()
            p=[s.Radius()]
        elif typ==GeomAbs_Cone:
            s=surf.Cone()
            p=[s.RefRadius(),1000*abs(s.SemiAngle())]
        elif typ==GeomAbs_Torus:
            s=surf.Torus()
            p=[s.MajorRadius(),s.MinorRadius()]
        else:
            return 0,None
        sign=-1 if typ==GeomAbs_Cone and s.SemiAngle()>0 else 1
        n=[a*1000*sign for a in s.Axis().Direction().Coord()]
        return {GeomAbs_Cylinder:4002,GeomAbs_Cone:4003,GeomAbs_Torus:4005}[typ], [
            *s.Location().Coord(),*n,*p]

    faces=index(solid,TopAbs_FACE)
    prop=GProp_GProps()
    rows=[]
    for j in range(1,faces.Extent()+1):
        face=TopoDS.Face(faces.FindKey(j))
        if face.Orientation() not in (TopAbs_FORWARD,TopAbs_REVERSED):
            raise ValueError('未识别实体面的朝向')
        surf=BRepAdaptor_Surface(face,True)
        rev=_reversal(surf,face.Orientation()==TopAbs_REVERSED)
        k,ps=params(surf,rev)
        BRepGProp.SurfaceProperties_s(face,prop)
        area=prop.Mass()
        if not isfinite(area) or area<=0 or not all(map(isfinite,ps or [])):
            raise ValueError('无效的曲面参数或面积')
        rows.append(dict(j=j-1,ft='STEP',code=[k,round(area,5),bounds(face)],
                         rev=rev,props=ps,fc=None,ftc=None))
    edges=TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(solid,TopAbs_EDGE,TopAbs_FACE,edges)
    ne=defaultdict(list)
    rims=defaultdict(list)
    precise=defaultdict(list)
    edge_groups=defaultdict(list)
    elliptical=set()
    contacts=defaultdict(list)
    boundary=defaultdict(list)
    for j in range(1,edges.Extent()+1):
        ids=[faces.FindIndex(q)-1 for q in edges.FindFromIndex(j)]
        if not ids or min(ids)<0:
            raise ValueError('无法追溯边与面')
        edge=TopoDS.Edge(edges.FindKey(j))
        for i in set(ids):
            f=rows[i]
            if f['code'][0]!=4003 or not f['rev']:continue
            # Count genuine boundaries only. The apex may be a degenerate
            # edge, while the parametric seam appears twice on the same face.
            f.setdefault('cone_edges',0)
            if BRep_Tool.Degenerated_s(edge):continue
            if len(ids)==2 and ids[0]==ids[1] and BRep_Tool.IsClosed_s(
                    edge,TopoDS.Face(faces.FindKey(i+1))):continue
            f['cone_edges']+=1
        if len(ids)==2 and ids[0]==ids[1] and rows[ids[0]]['code'][0]==4002:
            face=TopoDS.Face(faces.FindKey(ids[0]+1))
            if not BRep_Tool.IsClosed_s(edge,face) or BRepAdaptor_Curve(edge).GetType()!=GeomAbs_Line:
                raise ValueError('圆柱面接缝未核实')
            continue
        if len(ids)==2 and {rows[i]['code'][0] for i in ids}=={4001,4002}:
            plane,wall=sorted(ids,key=lambda i:rows[i]['code'][0])
            if rows[wall]['rev']:
                c=BRepAdaptor_Curve(edge)
                if (c.GetType() in (GeomAbs_Circle,GeomAbs_Ellipse) and
                        abs(c.LastParameter()-c.FirstParameter()-tau)<1.e-8):
                    is_ellipse=c.GetType()==GeomAbs_Ellipse
                    if is_ellipse:elliptical.add(wall)
                    edge_groups[wall].append((edge,plane,is_ellipse))
                if (c.GetType()==GeomAbs_Circle and
                        abs(abs(c.LastParameter()-c.FirstParameter())-tau)<.00003):
                    ring=c.Circle()
                    if views is not None:
                        precise[wall].append(dict(plane=plane,center=ring.Location().Coord(),
                                                  diameter=2.*ring.Radius()))
                    rims[wall].append(dict(plane=plane,center=[round(z,6) for z in ring.Location().Coord()],
                                           diameter=round(2.*ring.Radius(),5)))
        for f in set(ids):
            if rows[f]['code'][0] in (4001,4005):
                contacts[f].append(ids)
                if rows[f]['code'][0]==4001:boundary[f].append((ids,edge))
            if rows[f]['code'][0]==4002:
                ne[str(f)].append(ids)
    for ix,adj in ne.items():
        i=int(ix)
        if rows[i]['rev'] and any(k!=i and rows[k]['code'][0]==4002 and rows[k]['rev']
                                  for pair in adj for k in pair):
            rows[i]['cross_rims']=rims[i]
    from round_pockets import collect
    collect(rows,ne,contacts.get)
    from bore_recesses import collect as shoulders,step_rings
    shoulders(rows,ne,lambda j:step_rings(j,boundary.get(j)))
    bb=bounds(solid)
    out=dict(faces=rows,neighbors=dict(ne),source_unit=source_unit,volume_mm3=round(volume,6),
                span=[round(b-a,4)for a,b in zip(bb,bb[3:])],
                bores={k:v for k,v in ne.items() if rows[int(k)]['rev']},
                wizards=[],features=[])
    ports=[]
    if elliptical:
        from inclined_mouths import ring as rim_data,collect as passages
        pairs={j:[rim_data(BRepAdaptor_Curve(e),p,f) for e,p,f in edge_groups[j]]
               for j in sorted(elliptical)}
        ports=list(passages(rows,pairs,ne))
        if ports:out['inclined_mouths']=ports
    if views is not None:
        from step_sight import review
        from oblique_bores import openings
        out["projection"]=review(solid,views,bores=list(openings(rows,precise,ne)),ports=ports)
    return out


def assess(model, *, details=False):
    """Report evidence, not SW targets. No process values are inferred or stored."""
    from collections import Counter
    from half_sections import candidates
    from opening_sections import suggestions
    from slot_features import find
    from turret_physical_bores import build_holes
    ff={f['j']:f for f in model['faces']}
    slots=find(ff,model['bores'])
    hints=suggestions(ff,slots,{i:i for i in ff})
    ph=build_holes(model)
    bores=ph['solid_profiles']
    covered={i for s in slots for i in s['ends']} | {i for h in bores for i in h['faces']}
    covered.update(z['wall'] for z in ph['round_pockets'])
    ports=[m for m in model.get('inclined_mouths',()) if m['wall'] not in covered]
    covered.update(m['wall'] for m in ports)
    pending=[i for h in bores if h['kind']=='uncertain' for i in h['faces']]
    unclassified=[f['j'] for f in ff.values() if f['code'][0]==4002 and f['rev']
                  and f['j'] not in covered]
    out=dict(source='STEP',stage='preflight',native_bindings=False,
             face_count=len(ff),other_surfaces=sum(not f['code'][0] for f in ff.values()),
             bore_profiles=dict(Counter(p['kind'] for p in bores)),
             rounded_slots=dict(Counter(s['kind'] for s in slots)),
             slot_row_count=len(hints['slot_rows']),round_pocket_count=len(ph['round_pockets']),
             section_hints=dict(Counter(s['kind'] for s in hints['section_candidates'])),
             ambiguous_count=len(pending),other_inner_patches=len(unclassified))
    from shaft_flats import recognize as flats
    milled=flats(model)
    if ports:out['inclined_mouth_count']=len(ports)
    if milled:out['shaft_flat_count']=len(milled)
    recesses=ph.get('internal_recesses',[])
    if recesses:out['internal_recess_count']=len(recesses)
    if "projection" in model:
        from step_sight import export
        out.update(export(model["projection"],details))
    if not details:
        return out
    # Do not expose a through span, tip, or intersection as a prescribed depth.
    def stage(s):
        r=dict(diameter=s['diameter'],end=s['end'])
        if s['end'] in ('shoulder','flat','tip') and s.get('to_mm') is not None:
            r['cylinder_end_mm']=s['to_mm']
        return r
    from radius_surfaces import suggestions as radii
    from bore_pitch import suggestions as circles
    closed_ends={j for s in slots if len(s['ends'])>1 for j in s['ends']}
    skip=closed_ends | {j for h in bores for j in h['faces']} | {m['wall'] for m in ports}
    out['geometry']=dict(radius_candidates=radii(ff,{i:i for i in ff},skip),units='mm',source_unit=model['source_unit'],
        solid_circles=circles(bores,ff,{i:i for i in ff}),
        span=model['span'],volume_mm3=model['volume_mm3'],symmetry=candidates(model['faces']),
        slots=slots,round_pockets=ph['round_pockets'],profiles=[dict(kind=h['kind'],walls=h['faces'],
                    stages=[stage(s) for s in h['stages']],
                    **(dict(terminal_center=h['other']['center'],origin_to_confirm='datum')
                       if h['kind']=='channel_stop' else {}),
                    **(dict(shoulder=h['shoulder'],origin_to_confirm='outside')
                       if h['kind']=='radial_channel' and 'shoulder' in h else {})) for h in bores],
        ambiguous=pending,other_inner_patches=unclassified,
        **hints)
    if ports:out['geometry']['inclined_mouths']=ports
    if milled:out['geometry']['shaft_flats']=milled
    if recesses:out['geometry']['internal_recesses']=recesses
    from shaft_eccentric import suggestions as eccentric
    offsets=list(eccentric(model['faces'],{i:i for i in ff}))
    if offsets:out['geometry']['shaft_offsets']=offsets
    return out


def inspect_files(paths, *, details=False,views=None):
    """Batch mode preserves input order and never returns a file path or a part name."""
    out=[]
    for number,path in enumerate(paths,1):
        try:
            data=assess(geometry(path,views=views),details=details)
        except ImportError:
            data=dict(error='缺少兼容的 OCP。请用当前 Python 安装 cadquery-ocp-novtk==8.0.1.1.0')
        except (ValueError,OSError,RuntimeError,ArithmeticError,LookupError,TypeError):
            data=dict(error='无法核实单实体、单位、拓扑或投影，请检查该项 STEP、投影输入及本地依赖')
        out.append(dict(index=number,**data))
    return out


def command(paths, details=False,views=None):
    """Run with an isolated OCCT log so low-level file diagnostics do not pollute JSON."""
    import json
    import os
    import sys
    # The CLI is single-threaded. Library callers use inspect_files directly.
    sys.stdout.flush()
    saved=os.dup(1)
    try:
        with open(os.devnull,'wb') as quiet:
            os.dup2(quiet.fileno(),1)
            rows=inspect_files(paths,details=details,views=views)
    finally:
        os.dup2(saved,1)
        os.close(saved)
    print(json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False))
    if any('error' in row for row in rows):return 2
    return int(any(q['issues'] for row in rows for q in row.get('views',{}).values()))
