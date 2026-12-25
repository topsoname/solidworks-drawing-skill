"""SOLIDWORKS drawing center marks, grouped connection graphics and centerlines.

Dimensions reference the native objects' own sketch, never a lookalike line in
the drawing view. All coordinates in public layout functions are sheet mm.
"""
from __future__ import annotations
from math import atan2, cos, sin, dist, pi, hypot

import association_guard as guard


def value(obj):
    return obj() if type(obj).__name__ == 'method' else obj


def require(ok, why):
    if not ok:
        raise ValueError(why)


def select_edges(doc, view, edges):
    """Select a group in O(n), checking ownership and identity on each append."""
    doc.ClearSelection2(True)
    require(doc.ActivateView(view.GetName2), 'cannot activate drawing view')
    sm = doc.SelectionManager
    try:
        for i, edge in enumerate(edges):
            data = sm.CreateSelectData
            data.View = view
            require(edge.Select4(bool(i), data), 'center reference selection failed')
            guard.check_selection(doc, view, edge, i+1)
    except Exception:
        doc.ClearSelection2(True)
        raise


def mark_group(doc, view, edges, style, *, connections=None, size=.0045,
               rotation=None, gap=.0008, extensions=False):
    """2 single cross, 3 aligned set, 4 pitch circle. Size is in model metres."""
    require(style in (2, 3, 4) and len(edges) >= style - 1, 'incomplete center group')
    require(style != 2 or len(edges) == 1, 'one reference per single mark')
    select_edges(doc, view, edges)
    try:
        cm = doc.InsertCenterMark3(style, False, False)
    finally:
        doc.ClearSelection2(True)
    require(cm is not None, 'native center mark refused')
    cm.UseDocDisplaySettings = False
    cm.ShowLines = extensions
    cm.Size = size
    cm.Gap = gap
    cm.CenterLineFont = True
    if rotation is not None:
        cm.RotationAngle = rotation
    cm.ConnectionLines = {2:0, 3:1, 4:2}[style] if connections is None else connections
    return cm


def center_line(doc, view, edges):
    require(len(edges) == 2, 'centerline needs two flanks')
    select_edges(doc, view, edges)
    try:
        axis = value(doc.InsertCenterLine2)
    finally:
        doc.ClearSelection2(True)
    require(axis is not None, 'native centerline refused')
    return axis


def attached(obj, expected, kind):
    a = obj.GetAnnotation
    require(a.GetType == kind and not a.IsDangling, 'lost native center')
    refs = list(a.GetAttachedEntities3 or ())
    require(len(refs) == len(expected), 'changed center member count')
    for original in expected:
        for i, ref in enumerate(refs):
            if guard.same_entity(original, ref):
                refs.pop(i)
                break
        else:
            raise ValueError('center attached to wrong member')
    return a


def line_display(obj):
    dd = value(obj.GetAnnotation.GetDisplayData)
    r = dd.GetLineAtIndex3(0)
    return tuple(1000*r[j] for j in (4, 5, 7, 8))


def project(view, p):
    x, y = p[:2]
    a = view['angle']
    s = view['mat'][12]
    u, v = view['loc'][:2]
    return u+s*(x*cos(a)-y*sin(a)), v+s*(x*sin(a)+y*cos(a))


def segment_data(view, item):
    def xyz(p):
        return project(view, (1000*p.X, 1000*p.Y))
    kind = item.GetType
    if kind not in (0, 1):
        return
    a, b = xyz(item.GetStartPoint2), xyz(item.GetEndPoint2)
    if kind == 0:
        return (a, b) if dist(a, b) > 1.e-6 else None
    return a, b, xyz(item.GetCenterPoint2), item.GetRadius*1000*view['mat'][12]


def axis_delta(axis, other):
    a, b = axis
    x, y = b[0]-a[0], b[1]-a[1]
    size = hypot(x, y)
    if size < 1.e-6:
        return float('inf')
    return max(abs((p[0]-a[0])*y-(p[1]-a[1])*x)/size for p in other)


def angle_at(c, p):
    return atan2(p[1]-c[1], p[0]-c[0])


def mid(a, b):
    return ((a[0]+b[0])/2, (a[1]+b[1])/2)


def radial_sector(segments, center, radius, toward, tol=.003):
    """Favor the native PCD sector facing the label, even across zero."""
    def score(row):
        _, (a,b,c,r) = row
        target = angle_at(c, toward)
        t = angle_at(c, a)
        da = (angle_at(c, b)-t) % (2*pi)
        if da>pi:
            t,da=angle_at(c,b),2*pi-da
        signed = (target-t-da/2+pi) % (2*pi)-pi
        return (max(0., abs(signed)-da/2), abs(signed))
    candidates = [(e,t) for e,t in segments if len(t) == 4 and
                  dist(t[2], center)<tol and abs(t[3]-radius)<tol]
    require(candidates, 'no native pitch circle at the measured center and diameter')
    return min(candidates, key=score)[0]


def native_segments(view, sketch):
    out = []
    for e in sketch.GetSketchSegments or ():
        data = segment_data(view, e)
        if data:
            out.append((e, data))
    return out


def native_sketch(view):
    for a in view.GetAnnotations or ():
        if a.GetType != 4:
            continue
        if not a.GetAttachedEntityCount3:
            continue
        types = a.GetAttachedEntityTypes or ()
        if 24 in types:
            ref = (a.GetAttachedEntities3 or ())[types.index(24)]
            if ref is not None:
                return ref.GetSketch


def capture(ann, call):
    """Read back the actual group definition and the paper geometry of an axis."""
    obj = ann.GetSpecificAnnotation
    require(obj is not None and not ann.IsDangling, 'missing native center object')
    if ann.GetType == 15:
        line = line_display(obj)
        require(dist(line[:2],line[2:])>.01,'empty native centerline')
        return dict(axis=sorted([[round(u,4) for u in p] for p in (line[:2],line[2:])]))
    require(ann.GetType==13 and obj.Style in (2,3,4), 'unsupported native mark')
    require(not obj.HasDetachCenterMark, 'detached native mark')
    n = max(int(obj.GroupCount),1)
    points = []
    for j in range(n):
        if n>1 and obj.IsDeleted(j):
            continue
        p = obj.GetPosition(j)
        require(p is not None and len(p)>=2, 'missing center mark position')
        points.append([round(v*1000.,5) for v in p[:3]])
    rotation = obj.RotationAngle % (2*pi)
    result=dict(style=obj.Style,connections=int(obj.ConnectionLines),positions=sorted(points),
                rotation=round(rotation if rotation<2*pi-1.e-6 else 0.,7),
                size=round(obj.Size*1000.,5),gap=round(obj.Gap*1000.,5),
                font=bool(obj.CenterLineFont),extensions=bool(obj.ShowLines))
    if result['extensions'] and obj.Style==3:
        result['arms']=sorted([p,[round(1000*obj.GetExtendedLength(i,j),5) for j in range(4)]]
                              for i,p in enumerate(points))
    return result


def _singular(rows, predicate, label):
    ii = [i for i,item in enumerate(rows) if predicate(item)]
    require(len(ii)==1,label)
    return rows.pop(ii[0])


def verify_members(record, meta, spec):
    """Compare model coordinates, projected points and pitch-center membership."""
    mark=record['native_center']
    require(record['kind']==13 and mark['style']==spec['kind'] and record.get('visible',1)!=0,
            'wrong center mark type')
    require(mark['connections']==spec['connect'],'center mark connector changed')
    if spec.get('arms'):
        require(mark.get('arms')==spec['arms'],'extended native connection changed')
    targets=list(record['targets'])
    pts=[project(meta,p) for p in mark['positions']]
    def matches(ref,m):
        return (ref[:1]==['edge'] and ref[1][0]=='circle'
                and dist(ref[1][1],m['xyz'])<.001 and abs(ref[1][3]*2-m['d'])<.001)
    for member in spec['members']:
        _singular(targets,lambda q:matches(q,member),'ambiguous native opening')
        _singular(pts,lambda q:dist(q,member['p'])<.003,'shifted native mark')
    if spec['kind']==4:
        _singular(pts,lambda q:dist(q,spec['center'])<.003,'wrong pitch center')
        radius = meta['mat'][12]*spec['diameter']/2
        require(all(abs(dist(spec['center'],m['p'])-radius)<.003 for m in spec['members']),
                'member outside pitch circle')
    require(not targets and not pts, 'unplanned group member')


def axis_covers(core,actual):
    """A shared step can trim the overrun. Both measured ends must remain covered."""
    p,q=actual
    return (dist(p,q)>.01 and axis_delta(core,actual)<.004 and
            all(dist(a,p)+dist(a,q)<=dist(p,q)+.008 for a in core))


def verify_axis(record,spec):
    actual=record['native_center']['axis']
    if 'walls' not in spec:
        line=spec['line']
        require(all(dist(a,b)<.003 for a,b in zip(actual,sorted((list(line[:2]),list(line[2:]))))),
                'axis changed')
        return
    require(axis_covers(spec['axis'],actual),'centerline lost measured span')
    targets=list(record['targets'])
    def same_wall(t,wall):
        return (t[0]=='edge' and t[1][0]=='line' and
                any(all(dist(x,y)<.002 for x,y in zip(wall,pair)) for pair in
                    (t[1][1:3],t[1][1:3][::-1])))
    for wall in spec['walls']:
        _singular(targets,lambda t:same_wall(t,wall),'changed bore-wall reference')
    require(not targets,'unexpected centerline reference')


def verify_plans(proof, meta, plans):
    names = {(a['view'],a['name']):a for a in proof['auxiliary'] if a['kind'] in (13,15)}
    dims = {(a['view'],a['name']):a for a in proof['records'] if a['kind']==4}
    require(len(names)==len(plans), 'native center count changed')
    for spec in plans:
        v=meta[spec['k']]
        key=(v['n'],spec['name'])
        record=names.pop(key,None)
        require(record is not None and record.get('native_center'),str(key)+' missing native center')
        if spec['kind']==15:
            require(record['kind']==15 and record.get('targets') and
                    all(a[0] in ('edge','face') for a in record['targets']),str(key)+' axis changed')
            verify_axis(record,spec)
            continue
        verify_members(record,v,spec)
        if spec.get('dimension'):
            d=dims[v['n'],spec['dimension']]
            row=d['dimension']
            t=d['targets']
            pair=spec.get('two_point',False)
            linked=({9,10}.issubset(d.get('pitch_constraints',())) if pair else d.get('center_reference'))
            require(row['type']==6 and abs(row['value']*1000-spec['diameter'])<.001 and
                    linked and len(t)==1 and t[0][:3]==['sketch',1,pair]
                    and dist(project(v,t[0][5]),spec['center'])<.003
                    and abs(t[0][6]*2-spec['diameter'])<.001,
                    str(key)+' pitch diameter not linked to native mark')
    return len(plans)


def resolve_center_references(rows,view_sketch):
    """SW may not report attachment type 24 until the first reopen.

    Accept the actual native arm only if its 3-D midpoint identifies exactly
    one live mark in this view. Never infer from sheet coordinates alone.
    Keep the entire segment and its depth for the ordinary proof comparison.
    """
    points=[p for a in rows if a['kind']==13 and a.get('visible',1)!=0
            for p in a.get('native_center',{}).get('positions',())]
    if not points:
        return
    def belongs(t):
        if len(t)<5 or t[:3]!=['sketch',0,False] or t in view_sketch:
            return False
        center=[(u+v)/2 for u,v in zip(t[3],t[4])]
        return (len(center)==3 and dist(t[3],t[4])>.0001 and
                sum(dist(center,p)<.0001 for p in points if len(p)==3)==1)
    for row in rows:
        if row.get('dimension',{}).get('type')==2 and any(belongs(t) for t in row['targets']):
            row['center_reference']=True


def verify_angles(proof,meta,angles):
    from turret_polar import delta
    rows={(a['view'],a['name']):a for a in proof['records'] if a['kind']==4}
    for plan in angles:
        key=(meta[plan['k']]['n'],plan['name'])
        row=rows[key]
        z=row.get('sector')
        require(row.get('center_reference') and len(row['targets'])==2 and
                all(t[:3]==['sketch',0,False] for t in row['targets']) and
                row['dimension']['type']==3 and abs(row['dimension']['value']-plan['span'])<.00005
                and z and dist(z['center'],plan['center'])<.003 and
                abs(delta(z['start'],plan['start']))<.0001 and
                abs(z['span']-plan['span'])<.00005, str(key)+' angular references changed')
    return len(angles)


def center_plan(k, geometry, groups, patterns, openings=None):
    """Resolve process IDs to this view's visible edge IDs before selecting.

    The circular owner takes precedence. Sharing a center point permits a
    connected rectangular set only for compatible rows in the same plane.
    """
    mapped=openings is not None
    openings=tuple(openings or ())
    used=set()
    places={}
    plans=[]
    def member(i):
        g=geometry[i]
        require(g[1]=='c' and g[5]>359.98 and len(g)>9 and abs(g[6]-g[7][2])<.002,
                f'{k} center is not a full projected opening')
        return dict(xyz=g[9],d=g[4],p=g[2:4],z=g[6])

    def key(i):
        return tuple(round(x,3) for x in geometry[i][2:4])

    def add(kind, indices, **data):
        members=[member(i) for i in indices]
        require(len(set(map(key,indices)))==len(indices),f'{k} duplicate projected centers')
        require(not any(key(i) in places for i in indices),f'{k} projected center assigned twice')
        used.update(indices)
        places.update((key(i),i) for i in indices)
        plans.append(dict(k=k,kind=kind,ix=list(indices),members=members,**data))

    # Establish the principal cross first. Its dimension also makes the native
    # center sketch available for exact selection of the smaller concentric arcs.
    for p in sorted(patterns,key=lambda t:(len(t['members'])==2,-t['diameter'])):
        ids=list(p['members'])
        require(len(ids)>=2 and len(ids)==len(set(ids)),f'{k} underdetermined pitch circle')
        c=p['center']
        d=p['diameter']
        if len(ids)==2:
            # Two points do not define a pitch circle. Require the registered
            # physical axis and a real concentric bore in the owning view.
            ring=p['ring']
            a=ring['center']
            normal=ring['normal']
            def axial(x):
                return sum((i-j)*n for i,j,n in zip(x,a,normal))
            require(abs(sum(t*t for t in normal)-1.)<.00001 and
                    all(abs(axial(member(i)['xyz']))<.003 and
                        abs(dist(member(i)['xyz'],a)-d/2)<.003 for i in ids),
                    f'{k} pair is not on the registered pitch plane')
            anchors=[]
            for i,g in geometry.items():
                if g[1]!='c' or g[5]<359.98 or len(g)<10 or dist(g[2:4],c)>.002:
                    continue
                z=axial(g[9])
                if abs(g[6]-g[7][2])<.002 and dist(g[9],[u+z*n for u,n in zip(a,normal)])<.002:
                    anchors.append((abs(z),-g[4],i))
            require(anchors,f'{k} no verified bore for two-member pitch circle')
            anchors.sort()
            require(len(anchors)==1 or anchors[0][:2]!=anchors[1][:2],f'{k} ambiguous pitch axis')
            for j,i in enumerate(ids):
                other={} if j else dict(pattern=p,diameter=d,center=c,anchor=anchors[0][2],
                                       pair=ids,two_point=True)
                add(2,[i],connect=0,rotation=angle_at(c,member(i)['p']),**other)
        else:
            outer=not any(dist(q['center'],c)<.003 and q['diameter']>d and
                          len(q['members'])>=3 for q in patterns)
            add(4,ids,center=c,diameter=d,connect=10 if outer else 2,pattern=p)

    physical={m['id']:m['edge'] for m in openings if m.get('edge') is not None}
    exposed=set(physical.values())
    selected=[]
    candidates=set()
    for g in groups:
        if 'operation' in g:
            require(all(i in physical for i in g['members']),f'{k} unmapped process opening')
            ids=[physical[i] for i in g['members']]
        else:
            ids=[i for i in g['members'] if not mapped or i in exposed]
        ids=[i for i in ids if key(i) not in places]
        if not ids:
            continue
        for i in ids:
            member(i)
        candidates.update(ids)
        if len(ids)<2:
            continue
        x,y,u,v=g['line']
        require(axis_delta(((x,y),(u,v)),[geometry[i][2:4] for i in ids])<.005,
                f'{k} connector misses its opening')
        require(max(geometry[i][6] for i in ids)-min(geometry[i][6] for i in ids)<.005,
                f'{k} row crosses distinct entry planes')
        angle=angle_at((x,y),(u,v))
        if len(ids)==2 and 'operation' in g and abs(sin(4*angle))>.0001:
            # A diagonal between staggered members is not proof of an aligned
            # row. Retain a single mark at each opening unless a run exists.
            continue
        selected.append((set(ids),angle))
    # Use the longest straight run first. A center cannot have two competing
    # directions in one SOLIDWORKS linear set. Do not bridge a staggered pair.
    runs=[]
    for ids,a in sorted(selected,key=lambda r:(-len(r[0]),sorted(r[0]))):
        connected=[]
        for j,(other,b) in enumerate(runs):
            if not ids.intersection(other):
                continue
            if abs(sin(2*(a-b)))>.0001:
                ids.difference_update(other)
            else:
                connected.append(j)
        for j in reversed(connected):
            ids.update(runs.pop(j)[0])
        if len(ids)>1:
            runs.append((ids,a))
    for ids,a in runs:
        def lateral(i):
            x,y=geometry[i][2:4]
            return round(x*sin(a)-y*cos(a),3),round(x*cos(a)+y*sin(a),3)
        row=sorted(ids,key=lateral)
        # First two define the native set's rotation. Find a real aligned pair.
        initial=next(((i,j) for i in row for j in row if i!=j and
                      abs(lateral(i)[0]-lateral(j)[0])<.005),None)
        require(initial,f'{k} missing seed row')
        seq=[*initial,*(i for i in row if i not in initial)]
        add(3,seq,connect=1,rotation=a)
    candidates.update(m['edge'] for m in openings if m.get('edge') is not None and not m.get('pattern'))
    for i in sorted(candidates-used):
        if key(i) not in places:
            add(2,[i],connect=0)
    return plans


def pair_lines(cm):
    dd=value(cm.GetAnnotation.GetDisplayData)
    return [[1000*row[j] for j in (4,5,7,8)]
            for row in (dd.GetLineAtIndex3(i) for i in range(dd.GetLineCount))]


def pair_connected(points,segments):
    """The display kernel can merge two facing arms into one dashed stroke."""
    a,b=points
    width=dist(a,b)
    if width<.01:
        return False
    def coordinate(p):
        return sum((x-u)*(v-u) for x,u,v in zip(p,a,b))/width
    ranges=[]
    for s in segments:
        p,q=s[:2],s[2:]
        if axis_delta(points,(p,q))>.004:
            continue
        lo,hi=sorted((coordinate(p),coordinate(q)))
        if lo<-.004 or hi>width+.004:
            continue
        ranges.append((lo,hi))
    midpt=width/2
    for lo,hi in sorted(ranges):
        if lo+.004<midpt<hi-.004 and abs(lo+hi-width)<.008:
            return True
    return (any(lo<midpt-.004 and abs(hi-midpt)<.004 for lo,hi in ranges)
            and any(hi>midpt+.004 and abs(lo-midpt)<.004 for lo,hi in ranges))


def connect_pair(cm,meta,members,indices=None):
    """SW 2021 can suppress the connector on a vertical pair. Extend the
    two facing native arms to their common midpoint and measure them back.
    """
    indices=tuple(indices) if indices is not None else tuple(range(cm.GroupCount))
    require(cm.GroupCount==len(members) and len(indices)==2 and cm.Style==3, 'not a linear pair')
    points=[project(meta,[1000*x for x in cm.GetPosition(j)]) for j in indices]
    scale=meta['mat'][12]
    target=mid(*points)
    cm.ShowLines=True
    original=pair_lines(cm)
    for j,p in zip(indices,points):
        member,=[z for z in members if dist(z['p'],p)<.003]
        theta=angle_at(p,target)-cm.RotationAngle-meta['angle']
        index=round(theta*2/pi)
        require(abs(theta-index*pi/2)<.0001,'native arm is not aligned')
        handle=(index-1)%4
        # Use the displayed stub. Document settings can clip the extension
        # inside a small hole, or use a different gap from the nominal one.
        length=dist(target,p)
        ends=[dist(p,x) for s in original for x in (s[:2],s[2:])
              if dist(p,x)+dist(x,target)<=length+.001]
        require(ends and max(ends)>.01,'no visible native arm')
        amount=cm.GetExtendedLength(j,handle)+(length-max(ends))*.001/scale
        require(amount>=0 and cm.SetExtendedLength(j,handle,amount),
                'cannot extend center mark to common midpoint')
    segments=pair_lines(cm)
    require(pair_connected(points,segments),f'native pair does not meet on its axis {target}')
    return capture(cm.GetAnnotation,value)['arms']


def connect_row(cm,meta,members):
    if len(members)==2:return connect_pair(cm,meta,members)
    n=cm.GroupCount
    require(n==len(members) and n>2 and cm.Style==3,'invalid linear group')
    pts=[project(meta,[1000*x for x in cm.GetPosition(i)]) for i in range(n)]
    ends=max(((a,b) for a in pts for b in pts),key=lambda t:dist(*t))
    require(dist(*ends)>.01 and axis_delta(ends,pts)<.003,'group is not a single row')
    order=sorted(range(n),key=lambda i:dist(pts[i],ends[0]))
    old={(i,j):cm.GetExtendedLength(i,j) for i in order for j in range(4)}
    try:
        for a,b in zip(order,order[1:]):
            result=connect_pair(cm,meta,members,(a,b))
        lines=pair_lines(cm)
        require(all(pair_connected((pts[a],pts[b]),lines) for a,b in zip(order,order[1:])),
                'missing centerline interval')
        return result
    except Exception:
        for (i,j),v in old.items():cm.SetExtendedLength(i,j,v)
        raise


def bridge_plan(plans, openings, fixture=None):
    """只认本视图已核实的孔口。行列分别接续，不按孔距截断或合并加工规格。"""
    # Face and operation still govern native sets, dimensions and hole counts.
    # Different sets may share an alignment line on the projected view.
    openings=list(openings)
    candidates={}
    for h in openings:
        if h.get('visible',True):
            candidates.setdefault(h['edge'],[]).append(h)
    points={}
    for p in plans:
        if p['kind'] not in (2,3) or p.get('dimension') or p.get('pattern'):
            continue
        for e,m in zip(p['ix'],p['members']):
            hits=candidates.get(e,())
            if len(hits)!=1 or hits[0].get('pattern'):
                continue
            item=hits[0]
            if item.get('face') is None or dist(m['p'],item['point'])>.003:
                continue
            require(e not in points,'重复的原生中心符号成员')
            points[e]=m['p']
    result=[]
    for along in (0,1):
        cross=1-along
        ordered=sorted(points,key=lambda e:(points[e][along],points[e][cross]))
        for j,e in enumerate(ordered):
            a=points[e]
            if any(f!=e and dist(a,z)<.01 for f,z in points.items()):
                continue
            for f in ordered[j+1:]:
                b=points[f]
                if abs(a[cross]-b[cross])>.003:
                    continue
                if b[along]-a[along]<.01 or any(g!=f and dist(b,z)<.01 for g,z in points.items()):
                    break
                # Do not jump over a missing or unverified coincident centre.
                if any(a[along]+.003<z['point'][along]<b[along]-.003 and
                       abs(z['point'][cross]-a[cross])<z['radius']+.12
                       for z in openings if z.get('visible',True) and z['edge'] not in (e,f)):
                    break
                result.append((e,f))
                break
    return result


def bridge_groups(view,plans,pairs,*,repair=True):
    """复用两个原生中心符号的相向延伸臂。已连通时只读，失败时恢复本批改动。"""
    if not pairs:return 0
    meta=dict(angle=view.Angle,mat=view.ModelToViewTransform.ArrayData,
              loc=[v*1000. for v in view.Position])
    used={e for pair in pairs for e in pair}
    names={a.GetName:a for a in view.GetAnnotations or () if a.GetType==13}
    ends,changes,original,objects,sizes={},{},{},{},{}
    try:
        for plan in plans:
            if not used.intersection(plan.get('ix',())) or plan['kind'] not in (2,3):continue
            ann=names[plan['name']]
            cm=ann.GetSpecificAnnotation
            require(not ann.IsDangling and cm.Style==plan['kind'] and not cm.HasDetachCenterMark,
                    '中心符号脱离原始孔口')
            pts=[project(meta,[1000*x for x in cm.GetPosition(j)])
                 for j in range(max(1,cm.GroupCount))]
            for e,m in zip(plan['ix'],plan['members']):
                if e not in used:continue
                i,=[i for i,pt in enumerate(pts) if dist(m['p'],pt)<.003]
                require(e not in ends,'中心符号有重复成员')
                ends[e]=(cm,i,pts[i])
            objects[plan['name']]=cm
            if repair and not cm.ShowLines:
                original[plan['name']]=cm.ShowLines
                cm.ShowLines=True
        # Set the cross size before changing the first arm. Changing it later
        # on a rectangular pattern can shorten the perpendicular arm too.
        if repair:
            for e,f in pairs:
                for i,j in ((e,f),(f,e)):
                    cm,index,pt=ends[i];other=ends[j][2]
                    if cm==ends[j][0]:continue  # the native set owns this row
                    limit=dist(pt,other)
                    reach=max((dist(pt,u) for s in pair_lines(cm) for u in (s[:2],s[2:])
                               if dist(pt,u)+dist(u,other)<=limit+.002),default=0.)
                    if reach<=limit/2+.003:continue
                    if any(abs(cm.GetExtendedLength(index,h))>1.e-6 for h in range(4)):continue
                    sizes.setdefault(cm.GetAnnotation.GetName,cm.Size)
                    cm.Size=max(.0006,cm.Size-(reach-limit/2+.08)*.001/meta['mat'][12])
        for e,f in pairs:
            p,q=ends[e],ends[f]
            points=(p[2],q[2])
            lines=lambda:pair_lines(p[0])+pair_lines(q[0])
            if pair_connected(points,lines()):continue
            require(repair,'同组中心符号延长线断开')
            target=mid(*points)
            for cm,index,pt in (p,q):
                theta=angle_at(pt,target)-cm.RotationAngle-meta['angle']
                arm=round(theta*2/pi)
                require(abs(theta-arm*pi/2)<.0001,'原生中心符号方向不符')
                handle=(arm-1)%4
                length=dist(pt,target)
                # A short pitch can put a native stub beyond the midpoint.
                # On independent marks, measure that overrun too, so the arm
                # is shortened by the excess instead of extending it again.
                limit=points[1] if pt==points[0] else points[0]
                if p[0]==q[0]:limit=target
                reach=max(dist(pt,u) for s in pair_lines(cm) for u in (s[:2],s[2:])
                          if dist(pt,u)+dist(u,limit)<=dist(pt,limit)+.002)
                old=cm.GetExtendedLength(index,handle)
                amount=old+(length-reach)*.001/meta['mat'][12]
                require(amount>=0 and cm.SetExtendedLength(index,handle,amount),
                        f'原生延伸臂调整失败 {e}/{f} 半距 {length:.4f} 原长 {reach:.4f} 延伸 {old:.6f} 到 {amount:.6f}')
                changes.setdefault((cm.GetAnnotation.GetName,index,handle),old)
            require(pair_connected(points,lines()),'相邻孔中心线未能接续')
        if repair:
            for e,f in pairs:
                p,q=ends[e],ends[f]
                require(pair_connected((p[2],q[2]),pair_lines(p[0])+pair_lines(q[0])),
                        '调整相邻孔后原有行列断开')
            updated={}
            for name,cm in objects.items():
                if cm.Style==3:updated[name]=capture(cm.GetAnnotation,value)['arms']
            for plan in plans:
                if plan.get('name') in updated:plan['arms']=updated[plan['name']]
        return len(changes)+len(sizes)
    except Exception:
        for (name,i,h),old in changes.items():objects[name].SetExtendedLength(i,h,old)
        for name,old in sizes.items():objects[name].Size=old
        for name,old in original.items():objects[name].ShowLines=old
        raise


def create_group(b,k,plan):
    """Member edges have already been checked against the current model and configuration."""
    scale=b.V[k].ScaleDecimal
    if plan['kind']==4:
        require(all(abs(dist(m['p'],plan['center'])-scale*plan['diameter']/2)<.003
                    for m in plan['members']), 'member not on measured pitch circle')
    edges=[b.E[k][i] for i in plan['ix']]
    size=min(.0075,max(.001,max(m['d'] for m in plan['members'])*.0005+.00045/scale))
    if len(edges)>1:
        gaps=[dist(a['p'],z['p'])/scale-(a['d']+z['d'])/2
              for i,a in enumerate(plan['members']) for z in plan['members'][i+1:]]
        size=min(size,max(.0006,min(gaps)*.00031))
    rotation=(plan['rotation']-b.V[k].Angle) if 'rotation' in plan else None
    cm=mark_group(b.m,b.V[k],edges,plan['kind'],connections=plan['connect'],size=size,rotation=rotation)
    ann=attached(cm,edges,13)
    if cm.Style==plan['kind']==3 and plan['connect']==1 and cm.ConnectionLines==0 and len(edges)>=2:
        view=b.V[k]
        meta=dict(angle=view.Angle,mat=view.ModelToViewTransform.ArrayData,
                  loc=[v*1000. for v in view.Position])
        plan['arms']=connect_row(cm,meta,plan['members'])
        plan['connect']=0
    require(cm.Style==plan['kind'] and cm.ConnectionLines==plan['connect'],
            f"{k} {plan['ix']} mark {cm.Style}/{cm.ConnectionLines} expected {plan['kind']}/{plan['connect']}")
    plan['name']=ann.GetName
    return cm


def _pick_circle(doc,view,cm,pattern,scale,null):
    """Bootstrap the first diameter if no dimension yet exposes the center sketch."""
    c=pattern['center']
    angles=sorted(angle_at(c,m['p']) for m in pattern['members'])
    gaps=sorted(((b-a,(a+b)*.5) for a,b in zip(angles,angles[1:]+[angles[0]+2*pi])),reverse=True)
    sm=doc.SelectionManager
    r=pattern['diameter']*scale/2
    require(doc.ActivateView(view.GetName2),'cannot activate pitch view')
    for gap,a in gaps:
        for off in (0.,.13,-.13):
            x,y=c[0]+r*cos(a+off*gap),c[1]+r*sin(a+off*gap)
            doc.ClearSelection2(True)
            if not doc.Extension.SelectByID2('','CENTERMARKSYM',x*.001,y*.001,0.,False,0,null,0):
                continue
            if (sm.GetSelectedObjectCount2(-1)==1 and sm.GetSelectedObject6(1,-1)==cm and
                    sm.GetSelectedObjectsDrawingView2(1,-1)==view):
                return
    doc.ClearSelection2(True)
    raise ValueError('pitch circle cannot be selected in its owning view')


def paired_circle(b,k,plan):
    """A two-hole group needs the measured bore to resolve its axis.

    Use a constrained pitch circle only. Both center marks are native singles.
    """
    doc,view=b.m,b.V[k]
    u,v=view.Position[:2]
    a=view.Angle
    scale=view.ScaleDecimal
    def local(p):
        x,y=p[0]*.001-u,p[1]*.001-v
        return (x*cos(a)+y*sin(a))/scale,(y*cos(a)-x*sin(a))/scale,0.
    def relation(one,two,kind):
        doc.ClearSelection2(True)
        require(doc.ActivateView(view.GetName2),'cannot activate pitch view')
        try:
            guard.select(doc,view,one)
            guard.select(doc,view,two,True)
            doc.SketchAddConstraints(kind)
        finally:
            doc.ClearSelection2(True)
    doc.ClearSelection2(True)
    require(doc.ActivateView(view.GetName2),'cannot activate pitch view')
    sm=doc.SketchManager
    old=sm.AddToDB
    locked=view.FocusLocked
    try:
        view.FocusLocked=True
        sm.AddToDB=True
        circle=sm.CreateCircleByRadius(*local(plan['center']),plan['diameter']/2000.)
        circle.ConstructionGeometry=True
        through=sm.CreatePoint(*local(plan['members'][0]['p']))
    finally:
        sm.AddToDB=old
        view.FocusLocked=locked
        doc.ClearSelection2(True)
    relation(circle,b.E[k][plan['anchor']],'sgCONCENTRIC')
    relation(through,b.E[k][plan['ix'][0]],'sgCONCENTRIC')
    relation(through,circle,'sgCOINCIDENT')
    require(all({9,10}.issubset(r.GetRelationType for r in obj.GetRelations or ())
                for obj in (circle,through)), 'missing model constraints on two-hole pitch')
    require(abs(circle.GetRadius*2000.-plan['diameter'])<.0005,'two-hole pitch radius changed')
    return circle


def insert_pitch(b,k,plan,cm,null,precision):
    doc=b.m
    view=b.V[k]
    angle=view.Angle
    meta=dict(angle=angle,mat=view.ModelToViewTransform.ArrayData,
              loc=[v*1000. for v in view.Position])
    xy=plan['pattern']['xy']
    d=plan['diameter']
    prev=native_sketch(view)
    doc.ClearSelection2(True)
    try:
        if prev is not None:
            seg=radial_sector(native_segments(meta,prev),plan['center'],d*view.ScaleDecimal/2,xy)
            require(doc.ActivateView(view.GetName2),'cannot activate pitch view')
            guard.select(doc,view,seg)
        else:
            _pick_circle(doc,view,cm,plan,view.ScaleDecimal,null)
        di=doc.AddDimension2(xy[0]*.001,xy[1]*.001,0.)
    finally:
        doc.ClearSelection2(True)
    require(di is not None,'native pitch dimension refused')
    b.latest=a=di.GetAnnotation
    di.Diametric=True
    di.SolidLeader=False
    di.SetSecondArrow(False,False)
    di.SetBrokenLeader2(False,2)
    di.CenterText=False
    di.SetPrecision3(precision,-1,2,-1)
    a.SetPosition2(xy[0]*.001,xy[1]*.001,0.)
    require(not a.IsDangling and not di.GetOverride and di.Type2==6 and
            abs(di.GetDimension2(0).SystemValue*1000-d)<.0004 and
            a.GetAttachedEntityCount3==1 and list(a.GetAttachedEntityTypes or ())==[24],
            'pitch diameter is not driven by native center geometry')
    arc=a.GetAttachedEntities3[0]
    t=segment_data(meta,arc)
    require(t and len(t)==4 and dist(t[2],plan['center'])<.003 and
            abs(t[3]*2/view.ScaleDecimal-d)<.001,'wrong native pitch circle')
    b.ob[k][a.GetName]=a
    b.hist.append((k,[arc],a.GetName,'d',d))
    plan['dimension']=a.GetName
    return a


def section_axes(k,geometry,sections,scale):
    """Only use the two measured bore walls of an actual diameter stage."""
    done=set()
    for section in sections:
        for task in section['tasks']:
            if task['kind']!='diameter' or len(task['edges'])!=2:
                continue
            i,j=task['edges']
            if tuple(sorted((i,j))) in done:
                continue
            g,h=geometry[i],geometry[j]
            if g[1]!='l' or h[1]!='l':
                continue
            p,q=g[2:4],g[4:6]
            x,y=h[2:4],h[4:6]
            length=dist(p,q)
            if min(length,dist(x,y))<.05:
                continue
            dx,dy=(q[0]-p[0])/length,(q[1]-p[1])/length
            def uv(pt):
                a,b=pt[0]-p[0],pt[1]-p[1]
                return a*dx+b*dy,b*dx-a*dy
            (u,a),(v,b)=sorted((uv(x),uv(y)))
            width=abs(a)/scale
            if abs(a-b)>.002 or abs(width-task['value'])>.002:
                continue
            lo,hi=max(u,0.),min(v,length)
            if hi-lo<.05:
                continue
            def center(t):
                return (p[0]+dx*t-dy*a/2,p[1]+dy*t+dx*a/2)
            done.add(tuple(sorted((i,j))))
            yield dict(k=k,kind=15,ix=[i,j],axis=(center(lo),center(hi)),diameter=width)


def insert_axis(b,k,spec):
    edges=[b.E[k][i] for i in spec['ix']]
    obj=center_line(b.m,b.V[k],edges)
    b.latest=obj.GetAnnotation
    ann=attached(obj,edges,15)
    line=line_display(obj)
    a,c=line[:2],line[2:]
    require(axis_covers(spec['axis'],(a,c)),
            'axis does not bisect the measured bore')
    walls=[b.G[k][i][8:10] for i in spec['ix']]
    require(all(len(t)==2 for t in walls),'missing original wall coordinates')
    spec.update(name=ann.GetName,line=line,walls=walls)


def view_segments(view):
    sketch=native_sketch(view)
    if sketch is None:
        return []
    meta=dict(angle=view.Angle,mat=view.ModelToViewTransform.ArrayData,
              loc=[p*1000 for p in view.Position])
    return native_segments(meta,sketch)


def angle_arms(segments,geometry,spec):
    """Use a radial arm *at that hole*, or the baseline centered on its bore."""
    c=spec['c']
    picked=[]
    for i,t in zip(spec['edges'],(spec['start'],spec['start']+spec['span'])):
        point=geometry[i][2:4] if i is not None else c
        axis=(c,(c[0]+cos(t),c[1]+sin(t)))
        candidates=[(e,s) for e,s in segments if len(s)==2 and dist(mid(*s),point)<.003
                    and axis_delta(axis,s)<.003 and abs(sin(angle_at(*s)-t))<.0001]
        require(candidates,'no matching radial center mark')
        if i is not None:
            require(len(candidates)==1,'ambiguous radial center mark')
        # Several concentric bolt circles can share the same horizontal or
        # vertical baseline. Use the longest through the true common center.
        picked.append(max(candidates,key=lambda z:dist(*z[1]))[0])
    return picked


def insert_angle(b,k,segments,spec,radius,error):
    from turret_polar import point
    doc,view=b.m,b.V[k]
    refs=angle_arms(segments,b.G[k],spec)
    pos=point(spec['c'],radius,spec['start']+spec['span']/2)
    doc.ClearSelection2(True)
    require(doc.ActivateView(view.GetName2),'cannot activate angular view')
    try:
        for j,ref in enumerate(refs):
            guard.select(doc,view,ref,j>0)
        di=doc.Extension.AddSpecificDimension(pos[0]*.001,pos[1]*.001,0.,3,error())
    finally:
        doc.ClearSelection2(True)
    require(di is not None,'angular smart dimension refused')
    b.latest=a=di.GetAnnotation
    value_rad=di.GetDimension2(0).SystemValue
    require(di.Type2==3 and not di.GetOverride and abs(value_rad-spec['span'])<.00005,
            'measured wrong angle')
    di.CenterText=False
    di.ArrowSide=0 if radius*spec['span']>=7. else 3
    a.SetPosition2(pos[0]*.001,pos[1]*.001,0.)
    require(not a.IsDangling and a.GetAttachedEntityCount3==2 and
            list(a.GetAttachedEntityTypes or ())==[24,24] and
            abs(di.GetDimension2(0).SystemValue-spec['span'])<.00005 and
            guard.same_entities(refs,a.GetAttachedEntities3),'angle detached from its native radial arms')
    b.ob[k][a.GetName]=a
    b.hist.append((k,refs,a.GetName,'angle',value_rad))
    return a
