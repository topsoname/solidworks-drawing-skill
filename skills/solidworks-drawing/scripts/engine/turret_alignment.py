"""以毫米为单位整理同链尺寸和孔标注。计算阶段不访问 COM，也不修改尺寸值或测量基准。"""
from copy import deepcopy
from math import cos, sin, pi, dist, hypot
from statistics import median
from collections import defaultdict

from sheet_layout import bounds, inside, crosses, overlap, Layout
from turret_clearance import _arrow, _pose, _apply, _within, _joined, _Index


def _ink(t, kind=4, pad=.16):
    s, x, y, z, h, a = t
    local = bounds((s, 0., 0., z, h, 0.), kind, pad=pad)
    return (local, (x, y, cos(a), sin(a))) if local else None


def _touch(line, ink):
    box, (x, y, u, v) = ink
    a, b, c, d = line
    return inside(((a-x)*u+(b-y)*v, (b-y)*u-(a-x)*v,
                   (c-x)*u+(d-y)*v, (d-y)*u-(c-x)*v), box)


def legibility(annotations, geometry, views, *, pad=.12, details=None, exclusions=()):
    """旋转后的真实文字带，标注线与模型轮廓分开。符号和框线按各自线段判断。"""
    index = _Index(annotations, geometry, views, exclusions, details)
    issues = defaultdict(set)
    for k, seq in annotations.items():
        for row in seq:
            key = k, row['n']
            for t in row.get('text', []):
                ink = _ink(t, row['t'], pad)
                if not ink:
                    continue
                rect = bounds(t, row['t'], pad=pad)
                for n, b in index.rects_near(rect):
                    if n != key and overlap(rect, b):
                        issues[key].add(('文字', n))
                for layer, label in ((index.layout, '标注线'), (index.static, '轮廓')):
                    for n, _, line in layer.near(rect):
                        if n != key and _touch(line, ink):
                            issues[key].add((label, n))
    return issues


def _measure(index, own, box, ls):
    if index.hit(box, own):
        return None
    if any(index.crosses_text(l, own) for l in ls[:-1]):
        return None
    rays = ls[:-1]
    cuts, witness, contour = set(), set(), set()
    for line in rays:
        for other, kind, seg in index.layout.near(line):
            if other in own or not crosses(line, seg):
                continue
            group = witness if kind == 'w' else cuts
            group.add(tuple(round(x, 2) for x in seg))
        for other, _, seg in index.static.near(line):
            if crosses(line, seg):
                contour.add(other)
    return 8*len(cuts) + 2.75*len(witness) + .62*len(contour) + .102*dist(ls[0][:2], ls[0][2:])


def _candidates(x, y, step, radius):
    # 先同列、同排，再少量侧移，最后半毫米微调。对称取样避免偏向上、下任何一侧。
    seen = set()
    displacements = [0, -1, 1, -2, 2, -4, 4]
    for units in range(0, int(radius / step)+1):
        for lateral in displacements:
            for dy in (units, -units):
                for i, j in ((lateral, dy), (dy, lateral) if abs(lateral) <= 1 else (lateral, dy)):
                    if i*i+j*j > (radius/step)**2 or (i, j) in seen:
                        continue
                    seen.add((i, j))
                    yield x+step*i, y+step*j


def plan_leaders(annotations, geometry, views, supports, *, targets=None,
                 limits=(25., 10., 1179., 831.), exclusions=(), details=None,
                 radius=30., step=2., guides=None):
    """在原生读回结果上批量缩短/避让引线。只移动已确认孔口，带公差框的组合不拆。"""
    if step <= 0 or radius < step:
        raise ValueError('候选间距必须为正且不大于搜索范围')
    ann = deepcopy(annotations)
    rows = {(k, a['n']): a for k, seq in ann.items() for a in seq}
    static = Layout({}, geometry, {k: views[k]['scale'] for k in geometry}, details=details)
    info = {}
    for key in rows if targets is None else targets:
        k, name = key
        a = rows[key]
        if k not in geometry or a['t'] != 4 or a.get('type') not in (5, 6):
            continue
        support = supports.get(k, {}).get(name)
        if not support:
            continue
        arrow = _arrow(a, geometry[k], views[k]['scale'], support, views[k].get('mat'),views[k].get('half_mids'))
        if not arrow or _joined(a, ann[k]):
            continue
        arrow['detail'] = (details or {}).get(k)
        info[key] = arrow
    changes, unsolved = {}, set()
    index = None
    for key in sorted(info, key=lambda n: (not rows[n].get('hole'), n)):
        if index is None:
            index = _Index(ann, geometry, views, exclusions, details, static)
        arrow, a = info[key], rows[key]
        own = {key}
        x, y = a['p'][:2]
        old = _pose(a, arrow, x, y)
        if not old:
            continue
        base = _measure(index, own, *old)
        if base is not None and base <= 3.:
            continue
        best = None
        def consider(tx, ty):
            nonlocal best
            penalty = .25*abs(tx-x) + .13*abs(ty-y)
            if best and penalty >= best[0]:
                return
            pose = _pose(a, arrow, tx, ty)
            if not pose or not _within(pose[0], limits):
                return
            value = _measure(index, own, *pose)
            if value is None:
                return
            cost = round(value+penalty, 5)
            if not best or cost < best[0]:
                best = (cost, (tx, ty), pose[1])
        for p in (guides or {}).get(key, ()):
            consider(*p)
        for p in _candidates(x, y, step, radius):
            consider(*p)
        if not best:
            if base is None:
                unsolved.add(key)
            continue
        for p in _candidates(*best[1], min(.5, step), step*1.3):
            consider(*p)
        if dist((x, y), best[1]) < .1 or (base is not None and best[0] >= base-1.):
            continue
        move = dict(view=key[0], name=key[1], xy=best[1], line=best[2], edge=arrow['edge'],
                    before=base, after=best[0])
        changes[key] = move
        _apply(a, move)
        index = None
    return dict(moves=list(changes.values()), unresolved=sorted(unsolved))


def chain_lanes(annotations, chains, *, max_shift=3., gap=8.):
    """对齐共链的正交或斜向尺寸。沿尺寸法向平移，不修改标注值、文字顺序或设计基准。

    chains 由同一视图内的定位关系给出，成员为原生尺寸名称。牌号、角度、独立公差框不参与。
    若成员占用同一区间则不能强制重叠。通过真实端点识别最短可行分层。
    """
    table = {(k, row['n']): row for k, seq in annotations.items() for row in seq}
    changes = []
    for k, names in chains:
        group = []
        direction = None
        for n in names:
            a = table[k, n]
            if a['t'] != 4 or a.get('type') not in (2, 11, 12) or a.get('over') or a.get('hole') or not a.get('text'):
                raise ValueError((k, n, '无效线性尺寸'))
            angle = a['text'][0][-1] % pi
            if direction is None:
                direction = (cos(angle), sin(angle))
            u, v = direction
            if abs(u*sin(angle)-v*cos(angle)) > 1.e-5:
                raise ValueError((k, n, '不同方向的尺寸不能共用一条线'))
            x, y = a['p'][:2]
            normal = -v*x+u*y
            pieces = []
            for x1, y1, x2, y2 in a['line']:
                if max(abs(u*py-v*px-normal) for px, py in ((x1, y1), (x2, y2))) < .02:
                    pieces.append(sorted((x1*u+y1*v, x2*u+y2*v)))
            if not pieces:
                raise ValueError((k, n, '无法确认实际尺寸线'))
            lo, hi = max(pieces, key=lambda l: l[1]-l[0])
            group.append((lo, hi, normal, n, x, y))
        groups = []
        for item in sorted(group, key=lambda z: (z[2], z[0])):
            layer = next((g for g in groups
                          if max(abs(x[2]-item[2]) for x in g) <= max_shift and
                          all(min(x[1], item[1])-max(x[0], item[0]) < .07 for x in g)), None)
            if layer is None:
                groups.append([item])
            else:
                layer.append(item)
        for layer in groups:
            if len(layer) < 2:
                continue
            lane = round(median(x[2] for x in layer), 3)
            if any(abs(lane-other[2]) < gap-.05 and abs(lane-other[2]) > max_shift and
                   any(min(r[1], other[1])-max(r[0], other[0]) > .05 for r in layer)
                   for other in group if other not in layer):
                continue
            for _, _, normal, n, x, y in layer:
                delta = lane-normal
                if abs(delta) > .01:
                    changes.append(dict(view=k, name=n, xy=(x-v*delta, y+u*delta)))
    return changes


def _free_text(index, key, text, kind, pad=.4):
    rect = bounds(text, kind, pad=pad)
    ink = _ink(text, kind, pad)
    if not ink:
        return False
    for name, b in index.rects_near(rect):
        if name != key and overlap(rect, b):
            return False
    for layer in (index.layout, index.static):
        for n, _, line in layer.near(rect):
            if n != key and _touch(line, ink):
                return False
    return True


def slide(annotations, geometry, views, *, targets=None, limit=22., step=.5, exclusions=(), details=None):
    """只沿已经对齐的尺寸线微调文字。保留界线和内外侧次序，不越过尺寸端点。"""
    if step <= 0:
        raise ValueError('步距须为正')
    ann = deepcopy(annotations)
    rows = {(k, a['n']): a for k, seq in ann.items() for a in seq}
    static = Layout({}, geometry, {k: views[k]['scale'] for k in geometry}, details=details)
    moves, pending = [], []
    index = None
    for key in rows if targets is None else targets:
        a = rows[key]
        if (a['t'] != 4 or a.get('type') not in (2, 11, 12) or a.get('hole') or
                a.get('over') or len(a.get('text', [])) != 1 or not a.get('line')):
            continue
        t, = a['text']
        if not t[0].strip():
            continue
        u, v = cos(t[-1]), sin(t[-1])
        x, y = a['p'][:2]
        mid, lane = x*u+y*v, y*u-x*v
        segments = []
        for x1, y1, x2, y2 in a['line']:
            if all(abs(yy*u-xx*v-lane) < .01 for xx, yy in ((x1, y1), (x2, y2))):
                segments.append(sorted((x1*u+y1*v, x2*u+y2*v)))
        segments = [z for z in segments if z[0] <= mid <= z[1]]
        if len(segments) != 1:
            continue
        low, high = segments[0]
        if index is None:
            index = _Index(ann, geometry, views, exclusions, details, static)
        if _free_text(index, key, t, 4, .22):
            continue
        dx, dy = t[1]-x, t[2]-y
        raw, _ = _ink(t, 4, .28)
        offset = dx*u+dy*v
        start = low-raw[0]-offset+.7
        end = high-raw[2]-offset-.7
        # SW 原生界线外的短尺寸应单独换向，不能把数字移到箭头上。
        if mid < start or mid > end:
            pending.append(key)
            continue
        found = False
        for i in range(1, int(limit/step)+1):
            for length in (-i*step, i*step):
                if not start <= mid+length <= end:
                    continue
                new = [t[0], t[1]+length*u, t[2]+length*v, *t[3:]]
                if not _free_text(index, key, new, 4):
                    continue
                xy = (x+length*u, y+length*v)
                moves.append(dict(view=key[0], name=key[1], xy=xy, line=a['line']))
                a['text'] = [new]
                a['p'][:2] = xy
                index = None
                found = True
                break
            if found:
                break
        if not found:
            pending.append(key)
    return dict(moves=moves, unresolved=pending)


def redundant_angles(proof, keep_side=None):
    """只合并同一视图、相同两条中心线、同值同精度且无公差的对顶角。"""
    from collections import defaultdict
    import json
    groups = defaultdict(list)
    linked = set()
    for z in proof['records']:
        for t in z['targets']:
            if t[0]=='dimension' or (t[0]=='annotation' and t[1]==4):
                linked.add((z['view'], t[-1]))
    for z in proof['records']:
        d = z.get('dimension') or {}
        t = z['targets']
        if (z['kind'] != 4 or d.get('type') != 3 or d.get('hole') or d.get('par')
                or d['tolerance']['type'] or len(t) != 2 or any(d['fields'])
                or (z['view'], z['name']) in linked
                or not all(x[:3] == ['sketch', 0, True] or
                           (z.get('center_reference') and x[:3]==['sketch', 0, False]) for x in t)):
            continue
        signature = json.dumps((z['view'], sorted(t), d, z['text']), sort_keys=True)
        groups[signature].append(z)
    pairs = []
    for seq in groups.values():
        if len(seq) != 2:
            continue
        a, b = seq
        if dist(a['position'], b['position']) < 2.:
            continue
        if keep_side:
            a, b = sorted(seq, key=keep_side, reverse=True)
        else:
            a, b = sorted(seq, key=lambda z: z['position'][0], reverse=True)
        pairs.append((a['view'], a['name'], b['name']))
    return pairs


def center_chains(annotations, geometry, views, **options):
    """整图按实测端点接链，外部仍使用原有的移动计划接口。"""
    from turret_continuous import plan
    return plan(annotations, geometry, views, **options)


def finish_dimensions(annotations, geometry, views, supports, *, limits, exclusions=(), details=None,
                      strokes=(), openings=None, completed=()):
    """先离线回放整组让位，再调整孔引线，最后只沿尺寸线微调。每项只写回一次。"""
    from turret_clearance import plan_dimensions, project_moves
    from turret_continuous import joints
    from turret_clearance import canonical_leader
    annotations={k:[dict(r,line=canonical_leader(r)) if r.get('type') in (5,6) else r
                    for r in rows] for k,rows in annotations.items()}
    shared=dict(exclusions=exclusions,details=details)
    base=plan_dimensions(geometry,views,annotations,supports,limits=limits,**shared)
    initial=project_moves(annotations,base['moves'])
    # 成对圆弧和被迫让位的尺寸按整组保留，不让二次优化拆开。
    fixed={(z['view'],z['name']) for z in base['moves']}
    from turret_compact import blocked_leader
    def obstructed(k,row):
        if not row.get('hole') or not row.get('line'):return False
        ref=supports.get(k,{}).get(row['n'])
        if not ref:return False
        g=_arrow(row,geometry[k],views[k]['scale'],ref,views[k].get('mat'),views[k].get('half_mids'))
        return g and blocked_leader(row['line'][0],(openings or {}).get(k,()),g['center'],.4)
    targets=[(k,row['n']) for k,seq in initial.items() for row in seq
             if row['t']==4 and row.get('type') in (5,6) and
             not row.get('tol') and ((k,row['n']) not in fixed or obstructed(k,row))]
    centered=center_chains(initial,geometry,views,limits=limits,strokes=strokes,locked=fixed,**shared)
    lined=project_moves(initial,centered)
    from turret_proximity import pack,leader_report,intersection_guides,section_guides
    try:
        import numpy
    except ImportError:
        routes=plan_leaders(lined,geometry,views,supports,targets=targets,step=3.,limits=limits,**shared)
    else:
        extra=intersection_guides(lined,views,completed)
        extra.update(section_guides(lined,views,geometry,completed))
        routes=pack(lined,geometry,views,supports,targets=set(targets),limits=limits,
                    strokes=strokes,openings=openings,extra=extra,
                    **shared)
    current=project_moves(lined,routes['moves'])
    metrics=leader_report(current,geometry,views,keys=set(targets))
    movable=[]
    for k,rows in current.items():
        for row in rows:
            if (row['t']==4 and row.get('type') in (2,11,12)
                    and row.get('line') and not row.get('tol') and not row.get('par')
                    and not row.get('ref') and not _joined(row,rows)):
                movable.append((k,row['n']))
    shifts=slide(current,geometry,views,targets=movable,**shared)
    moves={(z['view'],z['name']):z for z in base['moves']+centered+routes['moves']}
    for z in shifts['moves']:
        moves.setdefault((z['view'],z['name']),{}).update(z)
    fixed={(z['view'],z['name']) for z in routes['moves']}
    fixed.update(routes.get('placed',()))
    pending=[z for z in base['unresolved'] if (z['view'],z['name']) not in fixed]
    seen={(z['view'],z['name']) for z in pending}
    for k,n in routes['unresolved']+shifts['unresolved']:
        if (k,n) not in seen:
            pending.append(dict(view=k,name=n,reason='原位附近无不干涉的替代位置'))
            seen.add((k,n))
    from turret_polar import plan as plan_angles
    angles,conflicts=plan_angles(project_moves(current,shifts['moves']),geometry,views,
                                  limits=limits,**shared)
    for z in angles:
        moves[z['view'],z['name']]=z
    for group in conflicts:
        k,n=group[0]
        pending.append(dict(view=k,name=n,reason='同心角度链没有完整的无干涉排位'))
    # 孔引线让位后重新利用空出的尺寸层，公差、方向和原始附着仍由原生尺寸控制。
    arranged=project_moves(annotations,moves.values())
    last=center_chains(arranged,geometry,views,limits=limits,strokes=strokes,**shared)
    for z in last:
        moves.setdefault((z['view'],z['name']),{}).update(z)
    final=project_moves(arranged,last)
    # 孔口、孔标注与两个方向的定位尺寸要能一起找到。不能只看压字和接链数量。
    import turret_readability as reading
    links=reading.anchors(final,geometry,views,supports,completed)
    closer=reading.plan(final,geometry,views,links,limits=limits,strokes=strokes,**shared)
    if closer:
        for z in closer:
            moves.setdefault((z['view'],z['name']),{}).update(z)
        final=project_moves(final,closer)
    from turret_short import plan as compact_short, dot_plan
    short=compact_short(final,geometry,views,limits=limits,strokes=strokes,**shared)
    if short:
        for z in short:
            moves.setdefault((z['view'],z['name']),{}).update(z)
        final=project_moves(final,short)
    endpoints=dot_plan(final,geometry,views,details=details)
    from turret_detail import candidates,arrange
    choices=candidates(final,geometry,views,supports,openings or {},completed,links) if links else []
    detail_plans=arrange(choices,final,geometry,views,limits=limits,strokes=strokes,**shared)
    joins=joints(final,views)
    participating={(k,n) for k,a,b in joins for n in (a,b)}
    return dict(moves=list(moves.values()),unresolved=pending,
                joints=sorted(joins),location_links=links,endpoints=endpoints,detail_plans=detail_plans,
                stats=dict(primary=len(base['moves']),leaders=len(routes['moves']),centered=len(centered),
                           joints_before=len(joints(annotations,views)),joints_after=len(joins),
                           chained_dimensions=len(participating),repacked=len(last),
                           closer_locations=len(closer),short_fit=len(short),short_ends=len(endpoints),detail_candidates=len(detail_plans),
                           max_distance=max((z['outside'] for z in metrics.values()),default=0.),
                           max_leader=max((z['length'] for z in metrics.values()),default=0.),
                           angular=len(angles),text=len(shifts['moves'])))
