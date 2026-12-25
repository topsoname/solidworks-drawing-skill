"""Detect a longitudinal split bore on a cylindrical shaft/hub interface.

The two circumferential shares are generally NOT semicircles. Match actual
cylindrical walls, require both adjacent seating surfaces, and compare a full
band of each wall with its theoretical sector. Stations are signed distances
along a common axis in assembly mm. No thread, joint machining, screw reach
or through condition is inferred from the verification interval.
"""
from math import acos, degrees, dist, fsum, tau
from axial_stack import _name
from section_scope import direction, product, vector

_E=2.e-6


def _sub(a,b):
    return tuple(x-y for x,y in zip(a,b))


def _radial(p,n):
    z=product(p,n)
    return _sub(p,tuple(z*v for v in n))


def _groups(body,n):
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder
    from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED,TopAbs_VERTEX
    from OCP.TopoDS import TopoDS
    from OCP.BRep import BRep_Tool
    from section_planes import _objects
    from terminal_seat import _extrema
    groups=[]
    for f in _objects(body,TopAbs_FACE):
        face=TopoDS.Face(f)
        surf=BRepAdaptor_Surface(face)
        if surf.GetType()!=GeomAbs_Cylinder:continue
        cyl=surf.Cylinder()
        axis=cyl.Axis().Direction().Coord()
        if min(dist(n,axis),dist(n,[-x for x in axis]))>1.e-9:continue
        p=_radial(cyl.Location().Coord(),n)
        inside=(face.Orientation()==TopAbs_REVERSED)==cyl.Position().Direct()
        r=cyl.Radius()
        matches=[g for g in groups if inside==g['in'] and _same(g,p,r)]
        if len(matches)>1:raise ValueError('候选圆柱过近，需提高几何精度')
        if not matches:
            g={'p':p,'r':r,'in':inside,'faces':[],'stations':set()}
            groups.append(g)
        else:g=matches[0]
        a,b=_extrema(face,n)
        if b-a<=_E:continue
        g['faces'].append((a,b,face))
        g['stations'].update([a,b])
        for v in _objects(f,TopAbs_VERTEX):
            q=BRep_Tool.Pnt_s(TopoDS.Vertex(v)).Coord()
            g['stations'].add(product(q,n))
    return [g for g in groups if g['faces']]


def _same(group,p,r):
    return abs(r-group['r'])<=_E and dist(p,group['p'])<=_E


def _sector(row,n,radial,u,v,a,b):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
    from OCP.gp import gp_Ax3,gp_Cylinder,gp_Dir,gp_Pnt
    from axial_verify import _common
    basis=gp_Ax3(gp_Pnt(*row['p']),gp_Dir(*n),gp_Dir(*radial))
    surf=gp_Cylinder(basis,row['r'])
    strip=BRepBuilderAPI_MakeFace(surf,u,v,a,b).Face()
    target=row['r']*(v-u)*(b-a)
    area=fsum(_common(strip,f,True) for lo,hi,f in row['faces'] if lo<b and hi>a)
    return target>1.e-6 and abs(area-target)<=max(1.e-7,target*1.e-7)


def _stations(rows):
    last=None
    for z in sorted(set().union(*(r['stations'] for r in rows))):
        if last is None or z-last>_E:
            yield z
            last=z


def _candidate(n,land,seat,first,second):
    R=land['r']
    r=first['r']
    d=dist(land['p'],first['p'])
    # Require a proper transverse intersection on the journal, not tangency.
    if r>=R-_E or not R-r+_E<d<R+r-_E:return
    inward=direction(_sub(land['p'],first['p']))
    outward=tuple(-v for v in inward)
    alpha=acos((r*r+d*d-R*R)/(2*r*d))
    beta=acos((R*R+d*d-r*r)/(2*R*d))
    # Check both lips of both seats to reject isolated half-cylinders or slots.
    margin=min(.08,.25*r/R)
    rows=[land,seat,first,second]
    marks=list(_stations(rows))
    runs=[]
    incomplete=[]
    for a,b in zip(marks,marks[1:]):
        if b-a<=30*_E:continue
        l,h=a+2*_E,b-2*_E
        active=[any(lo<=l and hi>=h for lo,hi,_ in row['faces']) for row in rows]
        if not all(active[:2]) or not any(active[2:]):continue
        full=(all(active) and _sector(first,n,inward,-alpha,alpha,l,h)
             and _sector(second,n,inward,alpha,tau-alpha,l,h)
             and all(_sector(g,n,outward,u,v,l,h) for g in [land,seat]
                     for u,v in [(beta,beta+margin),(-beta-margin,-beta)]))
        dest=runs if full else incomplete
        if dest and abs(dest[-1][1]-a)<=_E:dest[-1][1]=b
        else:dest.append([a,b])
    if not runs and not incomplete:return
    def extent(group):
        return [min(a for a,b,f in group['faces']),max(b for a,b,f in group['faces'])]
    return dict(shaft_extent_mm=extent(first),hub_extent_mm=extent(second),
                center_mm=list(first['p']),journal_center_mm=list(land['p']),
                journal_diameter_mm=2*R,wall_diameter_mm=2*r,eccentricity_mm=d,
                shaft_arc_deg=degrees(2*alpha),hub_arc_deg=degrees(tau-2*alpha),
                confirmed_bands_mm=runs,incomplete_bands_mm=incomplete)


def inspect_solids(item,models):
    from axial_verify import _geometry,_common
    if (not isinstance(item,dict) or item.get('kind')!='split_bore'
            or set(item)-{'kind','id','axis','origin','shaft','hub'}):
        raise ValueError('核对装配轴向、轴与轮毂实例')
    s,h=_name(item.get('shaft')),_name(item.get('hub'))
    if not isinstance(models,dict) or s==h or set(models)!={s,h}:
        raise ValueError('为轴和轮毂分别提供已就位的独立实体')
    n=direction(item.get('axis'))
    origin=_radial(vector(item['origin']),n) if 'origin' in item else None
    result=dict(kind='split_bore',id=_name(item.get('id')),shaft=s,hub=h,axis=list(n),
                bores=[],review=[],issues=[])
    for body in models.values():_geometry(body)
    a,b=_groups(models[s],n),_groups(models[h],n)
    holes=[(x,y) for x in a if x['in'] for y in b if y['in'] and _same(x,y['p'],y['r'])]
    for outer in a:
        if outer['in'] or origin is not None and dist(outer['p'],origin)>_E:continue
        for inner in b:
            if not inner['in'] or not _same(outer,inner['p'],inner['r']):continue
            for left,right in holes:
                if right is inner:continue
                hit=_candidate(n,outer,inner,left,right)
                if not hit:continue
                if len(hit['confirmed_bands_mm'])!=1 or hit['incomplete_bands_mm']:
                    result['review'].append(hit)
                else:result['bores'].append(hit)
    if result['review']:result['issues'].append('partial_or_interrupted_match')
    if not (result['bores'] or result['review']):result['issues'].append('no_shared_wall')
    if result['bores'] and _common(models[s],models[h])>1.e-7:
        result['issues'].append('material_overlap')
        result['review'].extend(result['bores'])
        result['bores']=[]
    return result


def plan_reveals(item,bodies,report):
    """Add local reveals for centred longitudinal cuts of registered pairs."""
    from projection_frame import AXES
    pairs=item.get('split_pairs')
    if not isinstance(pairs,list) or not pairs:raise ValueError('逐对指明轴与轮毂')
    eye=abs(AXES[report['view']][2])-1
    seen=set()
    evidence={}
    parts={row['name']:row for row in report['parts']}
    for pair in pairs:
        if not isinstance(pair,dict) or set(pair)!={'shaft','hub','id'}:raise ValueError('逐项登记配对')
        s,h=_name(pair['shaft']),_name(pair['hub'])
        key=_name(pair['id'])
        if key in evidence or (s,h) in seen or not {s,h}<=set(parts):raise ValueError('配对实例缺失或重复')
        seen.add((s,h))
        role=item.get('roles',{}).get(s)
        if not isinstance(role,dict) or role.get('role')!='solid_shaft':
            raise ValueError('先核实实心轴、轴线与用途')
        n=direction(role.get('direction'))
        p=vector(role.get('point'))
        spec=dict(pair,kind='split_bore',axis=n,origin=p)
        found=inspect_solids(spec,{s:bodies[s],h:bodies[h]})
        evidence[key]=found
        if found['issues']:report['issues'].append(key+':check_split_pair')
        if parts[s]['selection']!='whole' or abs(n[eye])>1.e-8:continue
        for j,hole in enumerate(found['bores'],1):
            tag=key+'/'+str(j)
            c=hole['center_mm']
            if abs(c[eye]-report['at'])>_E or parts[h]['selection']!='sectioned':
                report['issues'].append(tag+':choose_cut_through_bore')
                continue
            if s not in report['local']:
                report['local'][s]=[]
                report['issues'].append(s+':local_reveal')
            labels=report['local'][s]
            if tag not in labels:labels.append(tag)
            parts[s].update(reveal=list(labels),mode='local',reason='shared_axial_opening')
    report['split_pairs']=evidence
