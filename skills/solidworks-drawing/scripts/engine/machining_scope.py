"""Resolve approved finishing scope against physical planar faces, not mark count.

A plan names one point strictly inside a flat. Use 'face' for that flat,
'band' only when an actual instruction covers the whole ring of flats,
'unknown' to ask about the scope without assigning it. The axis is in
the model frame. 'symmetric' requires a confirmed finishing requirement
across a specified mirror plane. Shape alone never authorizes machining a
hidden face.
"""
from math import dist
from section_scope import vector
from section_planes import sections
from projection_frame import AXES
from surface_view import _surface
from prism_faces import _profile

_E = 1.e-6


def _span(face, a, b):
    """Check a full side, including any breaks away from its midpoint."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.gp import gp_Pnt
    edge = BRepBuilderAPI_MakeEdge(gp_Pnt(*a), gp_Pnt(*b)).Edge()
    common = BRepAlgoAPI_Common(face, edge)
    if not common.IsDone():
        return False
    props = GProp_GProps()
    BRepGProp.LinearProperties_s(common.Shape(), props)
    return abs(props.Mass() - dist(a, b)) < _E


def _ring(surface, axis, station, origin, points, socket):
    """The same flat can be visible in several projections or be split by seams."""
    view = 'RBU'[axis]
    u, v = (abs(q)-1 for q in AXES[view][:2])

    def place(w):
        p = [0., 0., 0.]
        p[axis], p[u], p[v] = station, w.real, w.imag
        if AXES[view][0] < 0:
            p[u] *= -1
        return tuple(p)

    members = []
    for k, a in enumerate(points):
        b = points[k-1]
        mid = place(origin + (a+b)*.5)
        hit = surface(mid)
        if hit is None:
            return
        face, normal = hit
        delta = [x-y for x,y in zip(mid, place(origin))]
        d = dist(mid, place(origin))
        aim = [(-1 if socket else 1)*x/d for x in delta]
        if dist(aim, normal) > _E or not _span(face, place(origin+a), place(origin+b)):
            return
        if any(face.IsSame(row[0]) for row in members):
            return
        members.append((face, mid))
    return members


def _mirrored(surface,p,root,plane):
    """Validate the entire pair, including holes, trimming and material side."""
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.gp import gp_Ax2,gp_Dir,gp_Pnt,gp_Trsf
    from section_scope import direction,product
    if not isinstance(plane,dict) or set(plane)!={'point','normal'}:
        raise ValueError('镜像范围须给出实际对称面上的点和法向')
    n=direction(plane['normal'])
    o=vector(plane['point'])
    def reflect(v,origin):
        d=product([a-b for a,b in zip(v,origin)],n)
        return tuple(a-2*d*b for a,b in zip(v,n))
    q=reflect(p,o)
    other=surface(q)
    if other is None or dist(reflect(root[1],(0,0,0)),other[1])>_E:
        return
    transform=gp_Trsf()
    transform.SetMirror(gp_Ax2(gp_Pnt(*o),gp_Dir(*n)))
    flat=BRepBuilderAPI_Transform(root[0],transform,True).Shape()
    mate=other[0]
    # A matching point, bounding box and area can still hide an offset hole.
    for a,b in ((flat,mate),(mate,flat)):
        op=BRepAlgoAPI_Cut()
        args,tools=type(op.Arguments())(),type(op.Arguments())()
        args.Append(a)
        tools.Append(b)
        op.SetArguments(args)
        op.SetTools(tools)
        op.SetNonDestructive(True)
        op.Build()
        if (not op.IsDone() or op.Shape().IsNull()
                or not BRepCheck_Analyzer(op.Shape()).IsValid()
                or TopExp_Explorer(op.Shape(),TopAbs_FACE).More()):
            return
    group=[(root[0],p)]
    if not root[0].IsSame(mate):
        group.append((mate,q))
    return group


def inspect(solid, requests):
    """Resolve one solid in one session. Keep coincident but distinct faces separate."""
    if not isinstance(requests, list) or not requests:
        raise ValueError('按实体给出待核实的加工范围')
    names = set()
    stations = {}
    points = {}
    records = []
    hits = []

    def surface(p):
        key = tuple(p)
        if key not in points:
            found = list(_surface(solid, p))
            points[key] = found[0] if len(found)==1 else None
        return points[key]

    def rings(k, at):
        key = (k, at)
        if key in stations:
            return stations[key]
        view = 'RBU'[k]
        sec, = sections(solid, view, [dict(id='section', kind='break', at=at)])
        rows = []
        if sec['status'] not in ('uncertain','review'):
            for patch in sec['regions']:
                for is_socket, loops in ((False,[patch['outer']]),(True,patch['openings'])):
                    for loop in loops:
                        for n in (4,6):
                            info = _profile(loop, n)
                            if info is None:
                                continue
                            org, nodes, _ = info
                            row = _ring(surface, k, at, org, nodes, is_socket)
                            if row:
                                rows.append((is_socket, row))
        stations[key] = rows
        return rows

    for req in requests:
        if (not isinstance(req, dict) or not {'id','point','scope'} <= set(req)
                or set(req)-{'id','point','scope','axis','sides','profile','mirror'}
                or not isinstance(req['id'], str) or not req['id'].strip()
                or req['id'] in names or req['scope'] not in ('face','band','unknown','symmetric')):
            raise ValueError('给出唯一标识、面内点和适用范围')
        name, mode = req['id'], req['scope']
        names.add(name)
        p = tuple(vector(req['point']))
        if 'mirror' in req or mode=='symmetric':
            if (mode not in ('unknown','symmetric') or 'mirror' not in req or
                    set(req)&{'axis','sides','profile'}):
                raise ValueError('对称范围单独给定，不能混入整圈工艺或单面标记')
        elif mode == 'face':
            if set(req) & {'axis','sides','profile'}:
                raise ValueError('单面不能附加整圈条件')
        elif (req.get('axis') not in ('X','Y','Z')
                or ('sides' in req and (type(req['sides']) is not int or req['sides'] not in (4,6)))
                or req.get('profile','outer') not in ('outer','socket')):
            raise ValueError('给出模型轴向及实际外棱或内孔条件')
        row = dict(id=name, scope=mode, point=list(p), status='review')
        records.append(row)
        root = surface(p)
        if root is None:
            row['reason'] = 'check_interior_point'
            continue
        if 'mirror' in req:
            group=_mirrored(surface,p,root,req['mirror'])
            if not group:
                row['reason']='check_reflected_face'
                continue
            row['shared_face']=len(group)==1
            if mode=='unknown':
                row.update(reason='confirm_scope',choices=sorted({1,len(group)}),
                           candidate_members=[list(q) for _,q in group])
                continue
        elif mode == 'face':
            group = [(root[0], p)]
        else:
            axis = 'XYZ'.index(req['axis'])
            inner = req.get('profile','outer') == 'socket'
            found = [group for socket, group in rings(axis,p[axis])
                     if inner == socket and any(root[0].IsSame(f) for f,_ in group)]
            if len(found)!=1:
                row['reason'] = 'check_profile_or_transverse_station'
                continue
            group = found[0]
            row['side_count'] = len(group)
            if req.get('sides',len(group)) != len(group):
                row['reason'] = 'side_count_conflict'
                continue
            if mode == 'unknown':
                row['reason'] = 'confirm_scope'
                row['choices'] = [1,len(group)]
                continue
        row.update(status='resolved', members=[list(q) for _,q in group])
        for face, q in group:
            seen = next((entry for other,entry in hits if other.IsSame(face)), None)
            if seen is None:
                seen = dict(point=list(q), sources=[])
                hits.append((face, seen))
            seen['sources'].append(name)
    overlap = [q for _,q in hits if len(q['sources']) > 1]
    issues = sum(q['status']!='resolved' for q in records)+len(overlap)
    return dict(status='review' if issues else 'resolved', issues=issues,
                groups=records, overlaps=overlap, unique_resolved=len(hits),
                total=None if issues else len(hits))
