"""Compare round openings on two registered planar faces, in assembly mm.

Measure the entrance, not a nominal thread, a run of cylindrical relief or
a projection of it. Use the real adjacency of every rim edge. Unmatched
features over a cavity can belong to a third component. Only a nominated
pair has functional intent. No re-alignment or implied tolerance.
"""
from math import dist
from assembly_ports import _id,_face,_circle
from section_planes import _objects,_internal_trace
from section_scope import vector,distance
from pairing_graph import solve
from axial_verify import _geometry,_common

_E=1.e-6


def _adjacency(solid):
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_FACE
    try:
        from OCP.collections import IndexedDataMap_TopoDS_Shape_List_TopoDS_Shape_TopTools_ShapeMapHasher as Map
    except ImportError:
        from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape as Map
    table=Map()
    TopExp.MapShapesAndAncestors_s(solid,TopAbs_EDGE,TopAbs_FACE,table)
    return table


def _wall(table,face,wire):
    from OCP.TopAbs import TopAbs_EDGE,TopAbs_REVERSED
    from OCP.TopoDS import TopoDS
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Cone
    kinds=set()
    for edge in _objects(wire,TopAbs_EDGE):
        other=[f for f in table.FindFromKey(edge) if not f.IsSame(face)]
        if len(other)!=1:return 'unknown','unknown'
        f=TopoDS.Face(other[0])
        s=BRepAdaptor_Surface(f)
        if s.GetType()==GeomAbs_Cylinder:
            kind='cylinder'
            support=s.Cylinder()
        elif s.GetType()==GeomAbs_Cone:
            kind='cone'
            support=s.Cone()
        else:return 'unknown','unknown'
        inner=(f.Orientation()==TopAbs_REVERSED)==support.Position().Direct()
        kinds.add(('opening' if inner else 'boss',kind))
    return kinds.pop() if len(kinds)==1 else ('unknown','unknown')


def _inventory(body,face,other):
    from OCP.gp import gp_Pnt
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_WIRE,TopAbs_IN,TopAbs_OUT,TopAbs_ON
    from OCP.BRepClass import BRepClass_FaceClassifier
    table=_adjacency(body)
    outer=BRepTools.OuterWire_s(face)
    if outer.IsNull():raise ValueError('无法识别贴合面外轮廓')
    items=[]
    nonround=0
    for w in _objects(face,TopAbs_WIRE):
        if outer.IsSame(w) or _internal_trace(w):continue
        circle=_circle(w)
        if not circle:
            nonround+=1
            continue
        center,r=circle
        role,wall=_wall(table,face,w)
        state=BRepClass_FaceClassifier(other,gp_Pnt(*center),_E).State()
        opposed={TopAbs_IN:'material',TopAbs_OUT:'off_face',TopAbs_ON:'boundary'}
        items.append(dict(center=list(center),mouth_mm=2*r,role=role,wall=wall,
                          opposite_at_center=opposed.get(state,'unknown')))
    items.sort(key=lambda x:x['center'])
    return items,nonround


def _compare(a,b):
    t=dist(a['center'],b['center'])
    roles={a['role'],b['role']}
    row=dict(centers=[a['center'],b['center']],delta_mm=t,
             mouths_mm=[a['mouth_mm'],b['mouth_mm']])
    if 'unknown' in roles:row['type']='unknown'
    elif roles=={'boss'}:row['type']='two_bosses'
    elif 'boss' in roles:
        hole,boss=(a,b) if a['role']=='opening' else (b,a)
        row.update(type='boss_opening',
                   radial_margin_mm=(hole['mouth_mm']-boss['mouth_mm'])/2-t)
    else:
        margin=(a['mouth_mm']+b['mouth_mm'])/2-t
        # This is local overlap of the two mouth disks only. Nested
        # features, the extent of each drilling and the flow path need
        # independent inspection.
        row.update(type='two_openings',overlap=('separate' if margin<-_E else
                   'tangent_or_uncertain' if margin<=_E else 'positive'))
    return row


def _requests(links):
    if not isinstance(links,list):raise ValueError('按已知用途列出确需核对的配对')
    keys=set()
    for link in links:
        if (not isinstance(link,dict) or set(link)!={'id','use','centers'}
                or link['use'] not in ('locating','coaxial','passage')
                or not isinstance(link['centers'],list) or len(link['centers'])!=2
                or _id(link['id']) in keys):
            raise ValueError('给每项明确的用途和两侧入口圆心')
        keys.add(link['id'])
        yield link['id'],link['use'],list(map(vector,link['centers']))


def _verify(row,use):
    kind=row['type']
    if kind in ('unknown','two_bosses'):return 'check_wall'
    if use=='passage':
        if kind!='two_openings':return 'check_channel'
        if row['overlap']!='positive':return 'no_proven_open_area'
        return
    if use=='locating' and kind!='boss_opening':return 'check_locator'
    if row['delta_mm']>_E:return 'different_axes'
    if kind=='boss_opening' and row['radial_margin_mm']<-_E:return 'check_interference'


def _match(out,sides,requests):
    a,b=sides
    matched=[set(),set()]
    possible={i:[j for j,r in enumerate(b) if dist(p['center'],r['center'])<=_E]
              for i,p in enumerate(a)}
    pairs=solve(possible,range(len(b)))
    for i,j in sorted(pairs['fixed'].items()):
        row=_compare(a[i],b[j])
        out['coincident'].append(row)
        matched[0].add(i)
        matched[1].add(j)
        issue=_verify(row,'coaxial')
        if issue:out['issues'].append('pair%d:'%len(out['coincident'])+issue)
    if len(pairs['fixed'])<pairs['cardinality']:out['issues'].append('ambiguous_axes')
    used=set()
    for k,use,centers in requests:
        groups=[[i for i,r in enumerate(s) if dist(r['center'],c)<=_E]
                for s,c in zip(sides,centers)]
        if any(len(g)!=1 for g in groups):
            out['issues'].append(k+':confirm_mouth')
            continue
        i,j=(g[0] for g in groups)
        if (i,j) in used:raise ValueError('同一对入口不可重复登记')
        used.add((i,j))
        row=_compare(a[i],b[j])
        out['checks'][k]=dict(row,use=use)
        issue=_verify(row,use)
        if issue:out['issues'].append(k+':'+issue)
        matched[0].add(i)
        matched[1].add(j)
    for i,p in enumerate(a):
        for j,q in enumerate(b):
            if i in matched[0] and j in matched[1]:continue
            if dist(p['center'],q['center'])<=(p['mouth_mm']+q['mouth_mm'])/2+_E:
                out['near'].append(_compare(p,q))
    if out['near']:out['issues'].append('confirm_offset_mouths')
    for side,items,done in zip(out['faces'],sides,matched):
        for i,r in enumerate(items):
            if i in done:continue
            out['unpaired'].append(dict(r,part=side['part']))
            if r['opposite_at_center']!='off_face' or r['role']=='unknown':
                out['issues'].append('unpaired%d:check_purpose'%len(out['unpaired']))


def inspect_solids(spec,bodies):
    if (not isinstance(spec,dict) or spec.get('kind')!='face_register'
            or set(spec)-{'id','kind','faces','links'} or not isinstance(bodies,dict)
            or len(bodies)!=2 or not isinstance(spec.get('faces'),list)
            or len(spec['faces'])!=2):
        raise ValueError('指定两个实例在装配系下的贴合平面')
    out=dict(id=_id(spec.get('id')),kind='face_register',faces=[],issues=[],
             coincident=[],checks={},unpaired=[],near=[])
    requests=list(_requests(spec.get('links',[])))
    for solid in bodies.values():_geometry(solid)
    refs=spec['faces']
    planes=[_face(q,bodies) for q in refs]
    if refs[0][0]==refs[1][0]:raise ValueError('须选择不同实例')
    if not all(r for r,f in planes):
        out['issues'].append('select_material_interior')
        return out
    (a,f),(b,g)=planes
    out['faces']=[a,b]
    if (dist(a['normal'],[-x for x in b['normal']])>1.e-8
            or distance(a['point'],b['point'],a['normal'])>_E):
        out['issues'].append('not_opposed_in_plane')
        return out
    out['contact_mm2']=_common(f,g,True)
    if out['contact_mm2']<=1.e-9:
        out['issues'].append('no_contact_patch')
        return out
    out['solid_overlap_mm3']=_common(*bodies.values())
    if out['solid_overlap_mm3']>1.e-9:out['issues'].append('check_solid_intersection')
    for (row,face),other in zip(planes,(g,f)):
        rows,n=_inventory(bodies[row['part']],face,other)
        row.update(rims=rows,nonround=n)
    _match(out,[a['rims'],b['rims']],requests)
    return out
