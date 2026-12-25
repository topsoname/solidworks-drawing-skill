"""Assess a proposed half section against the current part, without opening a drawing.

Coordinates are model millimetres. A match by analytic faces is a candidate only.
Keep the reflected face pairing for the trimmed edge check just before writing.
"""
from collections import Counter
from math import dist, isfinite

from association_guard import require
from turret_reproject import dot, unit


def _r(values):
    return tuple(round(v, 4) for v in values)


def _direction(d):
    u = _r(unit(d))
    return min(u, tuple(-x for x in u))


def _tag(f, dim, middle, mirror):
    kind, area, b = f['code']
    p = f.get('props') or ()
    if (kind not in (4001, 4002, 4004, 4005) or area <= 0 or len(b) != 6
            or not all(map(isfinite, (*b, area, *p)))
            or len(p) < {4001: 3, 4002: 7, 4004: 4, 4005: 8}[kind]):
        return

    if kind != 4004 and not any(p[:3] if kind == 4001 else p[3:6]):
        return

    def reflect(pt, vector=False):
        q = list(pt[:3])
        if mirror:
            q[dim] = (0 if vector else 2*middle) - q[dim]
        return q

    bounds = tuple(tuple(sorted((a, c))) for a, c in zip(_r(reflect(b)), _r(reflect(b[3:]))))
    if kind == 4001:
        # A face normal is oriented out of the material.
        params = _r(unit(reflect(p, True)))
    elif kind == 4004:
        params = _r(reflect(p)) + _r(p[3:4])
    else:
        origin = reflect(p)
        v = unit(reflect(p[3:6], True))
        if kind == 4002:
            # Different kernel seams may place the origin anywhere on this axis.
            t = dot(v, origin)
            origin = [a-t*y for a, y in zip(origin, v)]
        params = _r(origin) + _direction(v) + _r(p[6:8])
    # rev refers to surface sense, not the global normal on a planar face.
    return (kind, round(area, 4), bounds, params, kind != 4001 and bool(f.get('rev')))


def check_plane(faces, dim, center=None):
    """Return a one-to-one involution, or the concrete exceptions for review."""
    require(type(dim) is int and 0 <= dim < 3 and faces, '半剖需要本件实体及有效的分界面方向')
    mid = (min(f['code'][2][dim] for f in faces)
           + max(f['code'][2][dim+3] for f in faces)) * .5
    if center is not None:
        require(isfinite(center), '半剖分界位置无效')
        mid = center
    lookup, pairs, missed = {}, {}, []
    for f in faces:
        sig = _tag(f, dim, mid, False)
        if sig is not None:
            lookup[sig] = f['j'] if sig not in lookup else None
    for f in faces:
        other = lookup.get(_tag(f, dim, mid, True))
        if other is not None:
            pairs[f['j']] = other
    for f in faces:
        j = f['j']
        if pairs.get(pairs.get(j)) != j:
            missed.append(j)
    return dict(normal='XYZ'[dim], offset=round(mid, 6), pairs=pairs, unmatched=missed)


def candidates(faces):
    """Cheap preflight for the principal projections. Never invent permission to cut."""
    if not faces:
        return []
    out = []
    for dim in range(3):
        r = check_plane(faces, dim)
        if not r['unmatched']:
            out.append(dict(normal=r['normal'], offset=r['offset'],
                            evidence='paired_faces', requires_trim_check=True))
    return out

def _border(edge, call, faces=None):
    """Get stable analytic evidence while still inside the model's session."""
    c = call(edge.GetCurve)
    cp = call(edge.GetCurveParams3)
    a, b = call(cp.StartPoint), call(cp.EndPoint)
    if call(c.IsLine):
        return ('line', a, b)
    if not call(c.IsCircle):
        require(faces is not None, '半剖候选含非常规边界，需核实真实邻面')
        from cylinder_border import border
        return border(edge,call,*faces,a,b)
    p = call(c.CircleParams)
    if dist(a, b) < 1.e-8:
        return ('circle', p[:3], p[3:6], p[6])
    from trimmed_arc import middle
    mid = middle(edge,call(c.CircleParams),a,b,abs(call(cp.UMaxValue)-call(cp.UMinValue)))
    require(mid is not None, '半剖圆弧中点不能唯一落在裁剪边上')
    return ('arc', a, b, mid)


def _edge_tag(border, dim, mid, reflect):
    def point(pt):
        x = [a*1000. for a in pt]
        if reflect:
            x[dim] = 2*mid-x[dim]
        return _r(x)
    kind, a, b, *rest = border
    if kind == 'circle':
        n = list(b)
        if reflect:
            n[dim] = -n[dim]
        return kind, point(a), _direction(n), round(rest[0]*1000., 4)
    return (kind, tuple(sorted((point(a), point(b)))), tuple(map(point, rest)))


def verify_borders(scan, plane, call):
    """Real curves and neighbouring faces must agree, including on self-paired faces."""
    require(not plane['unmatched'], '半剖分界两边存在未交代的非对称面')
    dim, mid, pairs = 'XYZ'.index(plane['normal']), plane['offset'], plane['pairs']
    seen, reflected = Counter(), Counter()
    indexed={f['j']:f for f in scan.faces}
    for f in scan.faces:
        i = f['j']
        edges = call(scan.face_at(i).GetEdges)
        require(edges, '半剖缺少可以核对的裁剪边')
        for edge in edges:
            both = scan.adj(edge)
            require(len(both) == 2 and i in both and all(k in pairs for k in both),
                    '半剖边界缺少真实邻面')
            j = both[0] if both[1] == i else both[1]
            if j <= i:
                # A circular seam between identical faces is not a material boundary.
                continue
            item = _border(edge, call, (f,indexed[j]))
            a, b = sorted((pairs[i], pairs[j]))
            seen[i, j, _edge_tag(item, dim, mid, False)] += 1
            reflected[a, b, _edge_tag(item, dim, mid, True)] += 1
    require(seen and seen == reflected, '半剖裁剪轮廓或邻面非对称')
    return sum(seen.values())

def choice(rule):
    require(isinstance(rule, dict) and rule.get('view') in tuple('FBLRUD')
            and ('through' not in rule or isinstance(rule['through'], str) and rule['through'].strip()),
            '半剖需指定正投影和可选的过轴面键')
    if 'cut_path' in rule:
        from section_planes import half_from_path
        require(rule.get('parent') in tuple('FBLRUD')
                and set(rule) <= {'view', 'parent', 'cut_path', 'arrows', 'through'}
                and ('arrows' not in rule or rule['arrows'] is not None),
                '半剖按母图的切去象限推算，不另指定方向')
        # Validate the parent/child relationship. Real model depths must
        # come from the actual transforms read after the views are created.
        half_from_path(rule['view'],rule['parent'],rule['cut_path'],rule.get('arrows'))
    else:
        require(set(rule) <= {'view', 'side', 'through'}
                and rule.get('side') in ('left', 'right', 'top', 'bottom'),
                '半剖需指定剖开侧或母视图路径')
    return rule


def _resolve(rule,cameras):
    if 'cut_path' not in rule:
        return dict(side=rule['side'])
    from section_planes import half_from_path
    def signed(v):
        axis=_principal(v)
        return (axis+1)*(1 if v[axis]>0 else -1)
    names=rule['view'],rule['parent']
    require(all(k in cameras for k in names),'缺少半剖对应的原生视图')
    axes={k:tuple(signed(cameras[k][i:9:3]) for i in range(3)) for k in names}
    require(all(sorted(map(abs,v))==[1,2,3] for v in axes.values()),'半剖轴向变换无效')
    return half_from_path(*names,rule['cut_path'],rule.get('arrows'),axes=axes)


def _principal(d):
    j = max(range(3), key=lambda a: abs(d[a]))
    require(abs(abs(d[j])-1) < 1.e-7 and all(abs(d[i]) < 1.e-7 for i in range(3) if i != j),
            '非主方向半剖需要另外确认实际分界线')
    return j


def _extents(faces, direction):
    dim = _principal(direction)
    sign = direction[dim]
    pts = [sign*f['code'][2][j] for f in faces for j in (dim, dim+3)]
    return min(pts), max(pts)


def _on_axis(face, n):
    p = face.get('props') or ()
    return (face['code'][0] == 4002 and len(p) >= 7 and p[6] > 0
            and abs(dot(unit(p[3:6]), n)) > 1.-1.e-9)


def _source(faces, rule, n, key):
    if 'through' in rule:
        matches = [f for f in faces if key(f) == rule['through']]
        require(len(matches) == 1, '半剖所过的孔或轴需要唯一本件面键')
        f = matches[0]
        p = f.get('props') or ()
        require(f['code'][0] == 4002 and len(p) >= 7 and p[6] > 0
                and abs(dot(n, unit(p[3:6]))) < 1.e-8, '半剖面不包含指定的真实回转轴')
        return dot(n, p)
    section = check_plane(faces, _principal(n))
    require(not section['unmatched'], '外包中面不能代替实际截面，请指定过轴的本件面键')
    return sum(_extents(faces, n))*.5


def propose(faces, rule, cameras, key):
    """Pick the parent which keeps the same sense on all three cut segments.

    Use a short turn entirely outside the stock. With a two-leg sketch SW 2021
    can section from the perpendicular leg even when the child is placed in line.
    Projection, clipping, the actual hatches and the visible center are checked
    independently after creation.
    """
    choice(rule)
    resolved = _resolve(rule,cameras)
    side = resolved['side']
    which = int(side in ('top', 'bottom'))
    m = cameras[rule['view']]
    normal = tuple(m[2:9:3])
    right = tuple(m[0:9:3])
    sign = 1 if side in ('right', 'top') else -1
    opening = tuple(sign*t for t in m[which:9:3])
    along = tuple(m[1-which:9:3])
    a = _principal(opening)
    b = _principal(normal)
    require(sorted((a, b, _principal(along))) == [0, 1, 2], '半剖投影轴重合')
    through = _source(faces, rule, normal, key)
    plane = check_plane(faces, a)
    require(not plane['unmatched'], '分界面两侧不完全对称，需确认其余视图是否已表达差异')
    center = plane['offset']*opening[a]
    if 'at' in resolved:
        require(abs(through-normal[b]*resolved['at']) < .001
                and abs(sign*center-resolved['divider']) < .001,
                '剖切拐点与实体轴位或对称面不一致')
    lo, front = _extents(faces, normal)
    require(lo+.001 < through < front-.001, '半剖面没有切入本件内部')
    far = _extents(faces, opening)[1]
    target = tuple(opening[(i+1)%3]*normal[(i+2)%3]-opening[(i+2)%3]*normal[(i+1)%3]
                   for i in range(3))
    bases = [k for k,v in cameras.items() if k in tuple('FBLRUD') and dist(v[2:9:3],target)<1.e-7]
    require(len(bases) == 1, '没有唯一的对应正投影能表达该半剖')
    parent = cameras[bases[0]]
    def xy(x, z):
        p = tuple(x*i+z*j for i,j in zip(opening,normal))
        return tuple(dot(p, parent[i:9:3]) for i in (0,1))
    step = 12.
    pts = [xy(center-step, front+step), xy(center, front+step),
           xy(center, through), xy(far+step, through)]
    return dict(base=bases[0], view=rule['view'], side=side, line=pts, axis=right, normal=normal,
                opening=opening, along=along, span=_extents(faces, along), through=through,
                center=center, direction=which, symmetry=plane, centered='through' not in rule)


def assure(scan, plan, call):
    """Check the trimmed boundary on every required plane, reusing this scan."""
    mirror = plan.pop('symmetry')
    plan['paired_edges'] = verify_borders(scan, mirror, call)
    if plan['centered']:
        profile = check_plane(scan.faces, _principal(plan['normal']))
        plan['mid_edges'] = verify_borders(scan, profile, call)
    return plan


def _rim(g, p):
    return (g[1] == 'c' and len(g) > 9 and g[5] > 5
            and abs(dot(p['opening'],g[9])-p['center']) < .001
            and abs(g[7][2]-g[6]) < .001 and abs(g[8][2]-g[6]) < .001)


def anchor(faces, plan, projection):
    """Reserve one real coaxial round edge on the original, uncut projection."""
    hits = set()
    norm = plan['normal']
    for g in projection.values():
        if not _rim(g,plan) or dot(norm,g[9]) < plan['through']-.001:
            continue
        for f in faces:
            if not _on_axis(f,norm):
                continue
            p = f['props']
            dif = [x-y for x,y in zip(p,g[9])]
            off = dot(dif, norm)
            if (abs(2*p[6]-g[4]) < .001 and dist(dif,[t*off for t in norm]) < .001
                    and abs(_extents([f],norm)[1]-dot(norm,g[9])) < .001):
                hits.add((tuple(g[9]),g[4]))
    require(hits, '保留侧没有可与实体同轴的中心符号落点')
    # Different axial shoulders may share a center. Never choose between two
    # different functional axes merely because one arc has a larger radius.
    require(max(dot(plan['along'],c) for c,d in hits)
            - min(dot(plan['along'],c) for c,d in hits) < .001, '半剖分界线上有多个独立轴心')
    center,dia = min(hits,key=lambda row:(-dot(norm,row[0]),row[1]))
    plan.update(rim=center, diameter=dia)
    return plan


def _on_divider(endpoints, plan):
    return all(abs(dot(plan['opening'],p)-plan['center']) < .001 for p in endpoints)


def _divider(g, plan):
    return g[1]=='l' and len(g)>9 and _on_divider(g[8:10], plan)


def _semicircle(edge,plan,call):
    """A true trimmed half-rim can witness the two halves of a turned hub."""
    c=call(edge.GetCurve)
    if c is None or not call(c.IsCircle):return
    origin=call(c.CircleParams)
    if not origin or abs(dot(origin[3:6],plan['normal']))<1.-1.e-9:return
    center=tuple(1000.*x for x in origin[:3])
    radius=origin[6]*1000.
    if radius<.005 or abs(dot(center,plan['opening'])-plan['center'])>.001:return
    cp=call(edge.GetCurveParams3)
    if cp is None:return
    a,b=call(cp.StartPoint),call(cp.EndPoint)
    ends=[tuple(1000.*x for x in pt) for pt in (a,b)]
    if not _on_divider(ends,plan) or abs(dist(*ends)-2*radius)>.001:return
    lo,hi=call(cp.UMinValue),call(cp.UMaxValue)
    from math import pi
    if abs(abs(hi-lo)-pi)>1.e-6:return
    from trimmed_arc import middle
    mid=middle(edge,origin,a,b,abs(hi-lo))
    if mid is None:return
    lift=dot([1000.*x-y for x,y in zip(mid,center)],plan['opening'])
    if abs(abs(lift)-radius)>.001:return
    depth=dot(plan['normal'],center)-plan['through']
    if (abs(depth)<.001 and lift>.001) or (depth>.001 and lift<-.001):
        return list(_r((*center,lift)))


def _semicircles(active,plan,call):
    return sorted(row for e in active if (row:=_semicircle(e,plan,call)) is not None)


def _valid_shape(edges, plan, entities=None, call=None):
    """A cut must expose material at the requested station, on one side only."""
    d, n = plan['opening'], plan['normal']
    lo, hi = plan['center'], plan['through']
    cut, retained = [], []
    for g in edges.values():
        if g[1]!='l' or len(g)<10:
            continue
        x = [dot(d,p)-lo for p in g[8:10]]
        z = [dot(n,p)-hi for p in g[8:10]]
        if max(map(abs,z)) < .001 and min(x)>-.001 and max(x)>.001:
            cut.append(g)
        if min(z)>.001 and max(x)<.001 and min(x)<-.001:
            retained.append(g)
    if entities and (not cut or not retained or plan.get('arc_proof')):
        arcs=_semicircles([entities[j] for j,g in edges.items() if g[1]=='c'],plan,call)
        if plan.get('arc_proof'):
            require(plan['arc_proof']==arcs,'原生半剖圆边归属改变')
        elif arcs:
            plan['arc_proof']=arcs
        cut.extend(p for p in arcs if p[-1]>0)
        retained.extend(p for p in arcs if p[-1]<0)
    require(cut and retained, '原生半剖没有同时保留指定的剖切侧和外形侧')


def _hatches(v, plan, call):
    """Keep the planar hatch patches, not just the outline of the child."""
    n, d = plan['normal'], plan['opening']
    through, center = plan['through'], plan['center']
    axis = _principal(n)
    rows = []
    for ink in call(v.GetFaceHatches) or ():
        f = ink.Face
        require(f is not None, '半剖剖面线无实体')
        box = [x*1000 for x in call(f.GetBox)]
        require(len(box)==6, '原生剖面线范围无效')
        # The zero projected area return at the midline is also reported by SW.
        if max(abs(dot(d,p)-center) for p in (box[:3],box[3:])) < .002:
            continue
        require(all(abs(dot(n,p)-through)<.002 and dot(d,p)>=center-.002
                    for p in (box[:3],box[3:])), '剖面线偏离指定侧或跨越对称中心')
        require(abs(box[axis+3]-box[axis])<.002 and ink.Pattern and not ink.SolidFill,
                '缺少实体剖面图案')
        rows.append([*_r(box),round(call(f.GetArea)*1.e6,4),ink.Pattern,
                     round(ink.Angle,6),round(ink.Scale2,6)])
    require(rows, '没有在指定剖切平面产生剖面线')
    return sorted(rows)

def oriented(v, plan):
    m = v.ModelToViewTransform.ArrayData
    require(dist(m[0:9:3],plan['axis']) < 1.e-6 and dist(m[2:9:3],plan['normal']) < 1.e-6,
            '半剖观察方向或保留半边改变')


def clean_transition(host, scan, plan):
    """Hide only a generated center seam. Keep real crease or silhouette edges."""
    from turret_scan import scan_views
    from turret_sw_centers import select_edges
    k = plan['k']
    v = host.views[k]
    original = host.views[plan['view']]
    oriented(v, plan)
    call, vector = host.api['call'], host.api['vector']
    data = scan_views({k:v,'whole':original}, scan, call, vector)
    _valid_shape(data.G[k],plan,data.E[k],call)
    require(not any(_divider(g,plan) for g in data.G['whole'].values()),
            '半剖分界与原件棱线重合，请改局部剖或另选投影')
    plan['hatches'] = _hatches(v,plan,call)
    hidden = []
    for j,g in data.G[k].items():
        if not _divider(g, plan):
            continue
        require(tuple(data.A[k][j]) == (-2,-2) and all(
                dot(plan['normal'],q) >= plan['through']-.001 for q in g[8:10]),
                '分界处与模型轮廓重合，不能隐藏')
        hidden.append(j)
    if hidden:
        select_edges(host.doc,v,[data.E[k][i] for i in hidden])
        try:
            call(host.doc.HideEdge)
        finally:
            host.doc.ClearSelection2(True)
    plan['generated_seams'] = len(hidden)


def verify_cut(views, plan, call):
    from offset_sections import verify_native
    v = views[plan['k']]
    oriented(v,plan)
    verify_native(views[plan['base']],v,plan['local'],call)
    require(_hatches(v,plan,call)==plan['hatches'], '重建后半剖材料区域或剖面线改变')
    components = call(v.GetVisibleComponents)
    require(components and len(components)==1, '半剖不再是单零件')
    active = v.GetVisibleEntities2(components[0],1)
    require(active, '半剖投影已空')
    if plan.get('arc_proof'):
        require(_semicircles(active,plan,call)==plan['arc_proof'],'重建后半剖圆边或保留侧改变')
    for e in active:
        c = call(e.GetCurve)
        if c is None or not call(c.IsLine):
            continue
        cp = call(e.GetCurveParams3)
        a,b = [[x*1000. for x in call(pt)] for pt in (cp.StartPoint,cp.EndPoint)]
        require(not (_on_divider((a,b),plan)
                     and abs(dot(a,plan['along'])-dot(b,plan['along']))>.001),
                '重建后半剖对称线与轮廓实线重合')


def _span(mark, center, dim):
    across = 1-dim
    ends = [p[across] for line in mark['strokes']
            if max(abs(line[i]-center[dim]) for i in (dim, dim+2))<.003
            for p in (line[:2],line[2:])]
    require(ends,'原生中心符号缺少分界方向端点')
    return min(ends),max(ends)


def divider(doc, v, data, plan, call):
    """Extend a native center mark along the center of symmetry. No drawn line."""
    import turret_sw_centers as nc
    k = plan['k']
    edges = data.G[k]
    _valid_shape(edges,plan,data.E[k],call)
    require(not any(_divider(g,plan) for g in edges.values()), '半剖分界处仍有可见实线')
    candidates = [i for i,g in edges.items() if _rim(g,plan)
                  and dist(g[9],plan['rim']) < .001 and abs(g[4]-plan['diameter']) < .001]
    require(len(candidates) == 1, '保留侧的对称圆弧与原件不唯一对应')
    i = candidates[0]
    g = edges[i]
    center = g[2:4]
    scale = v.ScaleDecimal
    dim = plan['direction']
    member = dict(xyz=g[9],p=center,d=g[4],z=g[6])
    height = dot(plan['along'],g[9])
    lo,hi = [center[1-dim]+(x-height)*scale for x in plan['span']]
    edge = data.E[k][i]
    cm = nc.mark_group(doc,v,[edge],2,size=.004/scale,extensions=True,rotation=-v.Angle)
    ann = nc.attached(cm,[edge],13)
    mark = nc.capture(ann,call)
    arm = _span(mark,center,dim)
    from math import pi
    for sign,station,endpoint in ((-1,lo,arm[0]),(1,hi,arm[1])):
        extra = 3.+(station-endpoint)*sign
        if extra <= .001:
            continue
        quadrant = (1-dim) + (2 if sign<0 else 0)
        # Handle zero is model +Y, then counter-clockwise after view rotation.
        handle = (quadrant-1-round((v.Angle+cm.RotationAngle)*2/pi))%4
        amount = cm.GetExtendedLength(0,handle)+extra*.001/scale
        require(cm.SetExtendedLength(0,handle,amount),'不能延伸对称中心线')
    mark = nc.capture(ann,call)
    ends = _span(mark,center,dim)
    require(ends[0]<=lo-2.99 and ends[1]>=hi+2.99, '半剖中心线未覆盖本件轮廓')
    plan['mark'] = ann.GetName
    result=dict(k=k,kind=2,ix=[i],name=ann.GetName,connect=0,members=[member],
                divider=mark['strokes'],arc_endpoints=[g[7][:2],g[8][:2]])
    if abs(g[5]-180.)<.0001:
        witness=_semicircle(edge,plan,call)
        require(witness and witness[3]<0,'中心符号未贴在保留侧的原生半圆')
        result['arc_middle']=[p+witness[3]*v for p,v in zip(g[9],plan['opening'])]
    return result


def preflight(rule, scan, cameras, geometry, call, key):
    plan = propose(scan.faces,rule,cameras,key)
    data, _ = geometry(plan['view'])
    anchor(scan.faces,plan,data.G[plan['view']])
    require(not any(_divider(g,plan) for g in data.G[plan['view']].values()),
            '中心分界处有实棱线，建议局部剖')
    return assure(scan,plan,call)


def create(host, plan, letter, pos, den):
    from turret_cosmetics import sketch_mm
    local = [sketch_mm(host.views[plan['base']],pt) for pt in plan['line']]
    plan.update(k=letter.lower(),local=local)
    return host.cut(plan['base'],plan['line'],letter,pos,den,plan['axis'])


def verify_mark(record, meta, spec):
    row = record['native_center']
    require(row.get('extensions') and row.get('font') and row.get('strokes')==spec['divider'],
            '半剖中心符号的延长臂或线型改变')
    refs = record['targets']
    require(len(refs)==1 and refs[0][0]=='edge' and refs[0][1][0]=='circle'
            and len(refs[0][1])>=7,'半剖基准圆弧未保留')
    if 'arc_middle' in spec:
        from trimmed_arc import from_proof
        mid=from_proof(refs[0][1])
        require(mid and dist(mid,spec['arc_middle'])<.003,'半剖分界中心改挂到互补半圆')
    m = meta['mat']
    def xy(pt):
        return tuple(1000.*m[9+i]+m[12]*dot(m[i:9:3],pt) for i in (0,1))
    a,b = [xy(pt) for pt in refs[0][1][5:7]]
    u,v = spec['arc_endpoints']
    require(min(max(dist(a,u),dist(b,v)),max(dist(a,v),dist(b,u))) < .003,
            '半剖中心符号改挂到同心的其他圆段')
