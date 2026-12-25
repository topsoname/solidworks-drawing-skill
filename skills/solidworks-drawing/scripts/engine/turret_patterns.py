"""从本件投影和模型面寻找孔口、等位孔系及螺钉分布圆，不读取任何标注。

几何/邻面输入采用 drawing_rules 的格式。center、line、depth 为图纸毫米，
diameter、wall、thread_depth 为模型毫米，角度逆时针从图纸 +X 轴起算。
members、target 是本次视图的可选边号，写图仍须用当次几何核实关联。
"""
from collections import defaultdict
from math import atan2, degrees, dist, hypot, isfinite, pi
from statistics import median

from drawing_rules import bore_exit, eligible_face

PLANE, CYLINDER, CONE = 4001, 4002, 4003
TOL = .001   # 模型毫米，仅用于容纳投影记录的小数截断


def _bins(rows, value, tolerance):
    group = []
    for row in sorted(rows, key=value):
        v = value(row)
        if group and v - first > tolerance:
            yield group
            group = []
        if not group:
            first = v
        group.append(row)
    if group:
        yield group


def _index(faces, wizards):
    ff = ({int(i): f for i, f in faces.items()} if isinstance(faces, dict)
          else {f.get('j', i): f for i, f in enumerate(faces) if f})
    wi = {}
    for w in wizards.values() if isinstance(wizards, dict) else wizards:
        for i in w.get('codes', ()):
            f = ff.get(i)
            if f is not None and f.get('ft') == w.get('feature'):
                if i in wi and wi[i] != w:
                    raise ValueError('同一模型面存在冲突的孔向导记录')
                wi[i] = w
    return ff, wi, _back_steps(ff, wi)


def _axis(f):
    a = f['props'][3:6]
    length = hypot(*a)
    return [x / length for x in a] if length else []


def _coaxial(f, point):
    axis = _axis(f)
    if not axis or len(point) != 3:
        return False
    offset = [x-y for x, y in zip(point, f['props'][:3])]
    s = sum(x*y for x, y in zip(axis, offset))
    return dist(offset, [x*s for x in axis]) <= TOL


def _front(g, scale):
    if g[10:11]==['projected']:return False
    if len(g) < 10 or g[1] != 'c' or g[4] <= 0 or not (1 < g[5] <= 360.001):
        return False
    # 裁剪剩余的弧段也必须是正视孔口。斜投影椭圆和投影比例错误均不采用。
    for end in g[7:9]:
        if end and (abs(dist(end[:2], g[2:4]) / scale - g[4]/2) > TOL
                    or (len(end) > 2 and abs(end[2]-g[6]) > TOL*scale)):
            return False
    return True


def _tool(f, w, diameter):
    if not w:
        return None
    fields = ('HoleDiameter', 'TapDrillDiameter', 'ThruHoleDiameter', 'Diameter')
    if f['code'][0] == CONE:
        fields = ('ThreadDiameter',)
    if any(abs((w.get(t) or 0)-diameter) <= TOL for t in fields):
        return w


def _circle_rows(edges, adj, ff, wi, scale):
    """只收实际模型上的内圆柱或内圆锥。剖切面生成的圆不是钻孔入口。"""
    for i, g in edges.items():
        if not _front(g, scale):
            continue
        pair = adj.get(i, ())
        if len(pair) != 2 or any(z < 0 or z not in ff for z in pair):
            continue
        plane = next((z for z in pair if ff[z]['code'][0] == PLANE), None)
        for z in sorted(pair, key=lambda z: ff[z]['code'][0]):
            f = ff[z]
            t = f['code'][0]
            if t not in (CYLINDER, CONE) or not f.get('rev') or not _coaxial(f, g[9]):
                continue
            if t == CYLINDER and abs(2*f['props'][6]-g[4]) > TOL:
                continue
            if plane is not None:
                n = ff[plane]['props']
                if abs(sum(a*b for a, b in zip(n, _axis(f)))) < .99999:
                    continue
            w = _tool(f, wi.get(z), g[4])
            if z in wi and not w:
                continue
            if w is None and (plane is None or (t == CYLINDER and g[5] < 359.999)):
                # 加工台面的四分之一圆角可能与螺钉孔同心，不属于该孔。
                continue
            yield dict(edge=i, center=g[2:4], diameter=g[4], depth=g[6], sweep=g[5],
                       model=g[9], face=z, plane=plane, feature=f.get('ft'), surface=t,
                       origin=f['props'][:3], wizard=w)
            break


def _stack(rows, scale):
    """合并同一孔口被交叉槽分开的弧段，保留实际可选边和全部相邻面。"""
    groups = defaultdict(list)
    for row in rows:
        groups[row['face'], round(row['depth']/scale, 4), round(row['diameter'], 4)].append(row)
    layers = []
    for group in groups.values():
        r = max(group, key=lambda a: a['sweep'])
        r['segments'] = sorted(z['edge'] for z in group)
        r['planes'] = sorted({z['plane'] for z in group if z['plane'] is not None})
        layers.append(r)
    layers.sort(key=lambda a: (-a['depth'], -a['diameter']))
    return layers




def _back_steps(ff, wi):
    """两端同轴等径直筒 + 背面短沉台。每层都须由完整面积和独立环形面证实。"""
    tubes, planes, flat = defaultdict(list), defaultdict(list), defaultdict(list)
    for j, f in ff.items():
        t, area, box = f['code']
        if t == CYLINDER and f.get('rev'):
            u = _axis(f)
            if not u or max(map(abs, u)) < .999999:
                continue
            k = max(range(3), key=lambda i: abs(u[i]))
            size = 2*f['props'][6]
            length = box[k+3]-box[k]
            if length < TOL or abs(pi*size*length-area) > .02:
                continue
            center = tuple(round(v, 4) for i,v in enumerate(f['props'][:3]) if i != k)
            tubes[k, center].append((j, size, box[k], box[k+3]))
        elif t == PLANE and max(map(abs,f['props'][:3])) > .999999:
            k = max(range(3), key=lambda i: abs(f['props'][i]))
            if abs(box[k+3]-box[k]) > TOL:
                continue
            flat[k, round(box[k],4)].append((j, box))
            center = tuple(round((box[i]+box[i+3])/2, 4) for i in range(3) if i != k)
            planes[k, center, round(box[k], 4)].append((j,area))
    result = {}
    for (k, center), entries in tubes.items():
        if len(entries) < 2:
            continue
        for j, small, lo, hi in entries:
            w = wi.get(j)
            if not w or w.get('ThreadDepth') or abs(w.get('HoleDiameter',0)-small)>TOL:
                continue
            options = []
            for outer, large, a, b in entries:
                if large <= small+TOL:
                    continue
                if abs(hi-a) < TOL:
                    lip, base, end = a, lo, b
                elif abs(lo-b) < TOL:
                    lip, base, end = b, hi, a
                else:
                    continue
                if abs(base-end) > (w.get('HoleDepth') or 0)+TOL:
                    continue
                ann = [z for z, area in planes.get((k, center, round(lip,4)), ())
                       if abs(area-pi*(large*large-small*small)/4) < .02 and
                       ff[z]['ft'] == ff[outer]['ft']]
                ends = [z for z,box in flat.get((k, round(end,4)), ())
                        if all(box[i]-TOL <= ff[j]['props'][i] <= box[i+3]+TOL
                               for i in range(3) if i != k)]
                if len(ann) != 1 or len(ends) != 1:
                    continue
                options.append(dict(face=outer, shoulder=ann[0], diameter=large, depth=round(b-a,4),
                                    axis=k, start=base, end=end, exit=ends[0]))
            if len(options) == 1:
                result[j] = options[0]
    return result




def _visible_ends(geo, adj, ff, wi, scales, bores):
    """同一完整圆柱的两个真实端口分属正、反投影时，可补足已见两端的邻面。"""
    seen = defaultdict(lambda: defaultdict(set))
    for k, raw in geo.items():
        pairs = adj[k]
        if not isfinite(scales[k]) or scales[k] <= 0:
            raise ValueError('需要正的视图比例')
        for g in (raw.values() if isinstance(raw, dict) else raw):
            if g[1] != 'c' or abs(g[5]-360.) > .001 or not _front(g, scales[k]):
                continue
            ids = pairs.get(g[0], pairs.get(str(g[0]), ()))
            if len(ids) != 2 or ids[0] == ids[1] or not all(z in ff for z in ids):
                continue
            for i in (0,1):
                j, other = ids[i], ids[1-i]
                if j not in wi or j in bores or str(j) in bores:
                    continue
                f = ff[j]
                if (f['code'][0] == CYLINDER and f.get('rev')
                        and abs(2*f['props'][6]-g[4]) < TOL and _coaxial(f,g[9])):
                    seen[j][tuple(g[9])].add(other)
    result = dict(bores)
    for j, pts in seen.items():
        if len(pts) != 2 or any(len(others) != 1 for others in pts.values()):
            continue
        # 只补完整直筒，隐藏断口、槽和交叉孔在后续面积复核时排除。
        result[j] = [[j,next(iter(others))] for others in pts.values()]
    return result


def _inner_end(top, layer, previous, ff, bores, approved):
    """向导同轴内层从前级钻尖进入，必须另有完整的背面开口才可按攻通处理。"""
    w = layer['wizard']
    j = layer['face']
    tube = ff[j]
    if layer['surface'] != CYLINDER or not w or not previous['wizard']:
        return
    pairs = bores.get(j, bores.get(str(j), ()))
    if len(pairs) != 2 or any(len(pair) != 2 or pair.count(j) != 1 or
                              any(z < 0 or z not in ff for z in pair) for pair in pairs):
        return
    ids = sorted([next(z for z in pair if z != j) for pair in pairs],key=lambda z:ff[z]['code'][0])
    end, cone = ids
    if ff[end]['code'][0] != PLANE or ff[cone]['code'][0] != CONE:
        return
    if cone not in previous['wizard']['codes'] or not _coaxial(ff[cone],top['model']):
        return
    axis = _axis(tube)
    ix = max(range(3),key=lambda i:abs(axis[i]))
    if abs(axis[ix]) < .999999 or dist(tube['props'][:3],top['model']) > TOL:
        return
    near = layer['model'][ix]
    far = ff[end]['code'][2][ix]
    box = tube['code'][2]
    if (abs(box[ix]-min(near,far)) > TOL or abs(box[ix+3]-max(near,far)) > TOL or
            abs(tube['code'][1]-pi*layer['diameter']*abs(near-far)) > .02):
        return
    if (ff[end]['props'][ix]*axis[ix] > -.99999 or
            ff[top['plane']]['props'][ix]*axis[ix] < .99999):
        return
    wall = round((tube['props'][ix]-far)*axis[ix],5)
    depth = approved.get(layer['feature'],w.get('ThreadDepth'))
    if wall <= 0 or (w.get('TapDrillDepth') or w.get('HoleDepth') or 0) < wall-TOL:
        return
    layer.update(wall=wall, bore_through=True, exit=end,
                 tap_through=depth>=wall-.00001 if depth else None)


def _mouth(view, layers, ff, wi, steps, bores, approved):
    # 同一投影圆心可能同时看见远处另一孔。只有起算点相同，或钻孔
    # 起算面确在前一层内，且轴线相符，才是此处的同轴加工层。
    top = layers[0]
    if top['plane'] is None:
        return
    origin = top['model']
    step = steps.get(top['face'])
    if step and (abs(origin[step['axis']]-step['start']) > TOL or
                 not eligible_face(ff[top['plane']],'holes')):
        step = None
    axis = _axis(ff[top['face']])
    if top['surface'] == CONE:
        axis = [-x for x in axis]
    parent = wi.get(top['plane'])
    origins = [origin]
    if parent:
        for i in parent['codes']:
            if i in ff and ff[i]['code'][0] == CYLINDER and _coaxial(ff[i], origin):
                origins.append(ff[i]['props'][:3])

    def belongs(r):
        if not _coaxial(ff[r['face']], origin):
            return False
        if r['surface'] == CYLINDER:
            if sum(a*b for a,b in zip(axis, _axis(ff[r['face']]))) < .99999:
                return False
            xyz = r['origin']
            # 仅凭背面露出的通孔，不能把钻出端当成进刀口。
            if not step and min(dist(xyz, p) for p in [*origins, r['model']]) > TOL:
                return False
        return True
    layers = [r for r in layers if (r is top or r['wizard']) and belongs(r)]
    if not layers or top is not layers[0]:
        return
    tools = [r for r in layers if r['wizard']]
    if not tools and (top['surface'] != CYLINDER or top['sweep'] < 359.999):
        return
    for previous, layer in zip(tools,tools[1:]):
        _inner_end(top, layer, previous, ff, bores, approved)
    ref = tools[0] if tools else top
    f = ff[ref['face']]
    w = ref['wizard'] or {}
    opening = None
    if not step and top is ref and len(layers) == 1 and w and top['surface'] == CYLINDER:
        j = ref['face']
        ends = bores.get(j, bores.get(str(j), ()))
        if ends:
            opening = bore_exit(j, top['plane'], ends, ff)
    depth = approved.get(ref['feature'], w.get('ThreadDepth')) or None
    wall = opening['length'] if opening else None
    tapped = depth >= wall-.00001 if wall and depth else None
    if opening:
        ref.update(wall=wall, exit=opening['exit'], bore_through=True, tap_through=tapped)
    # 部分沉孔在投影里只见孔底的环形平面。该面若属于上一级孔向导，
    # 必须按同轴关系和实测深度恢复上一级，而不是给内孔加一个偏移数。
    outer = []
    if parent and parent != w:
        for i in parent['codes']:
            if i not in ff or ff[i]['code'][0] != CYLINDER:
                continue
            p = ff[i]['props']
            if not _coaxial(ff[i], origin) or p[6]*2 <= top['diameter']:
                continue
            if abs(dist(p[:3], origin) - (parent.get('Depth') or 0)) <= TOL:
                outer.append(dict(face=i, diameter=p[6]*2, feature=parent['feature'], wizard=parent))
    if len(outer) > 1:
        return
    if outer and top['surface'] == CYLINDER:
        # 上级直孔的真实口边比只看到孔底的剖切投影可靠。
        for item in outer:
            item['model'] = ff[item['face']]['props'][:3]
    a = _axis(f)
    j = max(range(3), key=lambda i: abs(a[i]))
    box = f['code'][2]
    span = box[j+3]-box[j] if abs(a[j]) > .99999 else None
    return dict(view=view, edge=top['edge'], target=top['edge'], center=top['center'],
                model=origin, back_step=step, diameter=top['diameter'], depth=top['depth'], plane=top['plane'],
                face=ref['face'], host_feature=ff[top['plane']].get('ft'),
                feature=ref['feature'], wizard=w or None, layers=layers,
                tool_edge=ref['edge'], outer=outer, wall=wall, thread_depth=depth, tapped=tapped,
                signature=(ref['surface'], round(ref['diameter'], 4),
                           round(span, 4) if span is not None else None, round(f['code'][1], 3)))


def _mouths(view, edges, adj, ff, wi, steps, scale, bores, approved):
    rows = _circle_rows(edges, adj, ff, wi, scale)
    for xs in _bins(rows, lambda r: r['center'][0], TOL*scale):
        for same in _bins(xs, lambda r: r['center'][1], TOL*scale):
            mouth = _mouth(view, _stack(same, scale), ff, wi, steps, bores, approved)
            if mouth:
                yield mouth


def _anchors(centers, edges, adj, ff, wi, scale):
    """取实体轮廓中心，绝不读取既有分布圆半径或孔数。"""
    seen = set()
    for p in centers or ():
        xy = tuple(p[:2])
        if len(xy) == 2 and all(isfinite(x) for x in xy):
            seen.add(xy)
            yield xy, 'reference'
    for i, g in edges.items():
        if not _front(g, scale) or g[5] < 90:
            continue
        ids = adj.get(i, ())
        if len(ids) != 2 or any(z < 0 or z not in ff or z in wi for z in ids):
            continue
        if not any(ff[z]['code'][0] in (CYLINDER, CONE) for z in ids):
            continue
        p = tuple(g[2:4])
        if p not in seen:
            seen.add(p)
            yield p, 'contour'


def _fitted(items):
    # 无中心轮廓时，以分离最远的基线和最大弦高点定圆，再逐个核对。
    # 只对同一特征全组求解，避免枚举任意三孔组成的伪圆。
    pts = [m['center'] for m in items]
    a = max(pts, key=lambda p: dist(p, pts[0]))
    b = max(pts, key=lambda p: dist(p, a))
    u, v = b[0]-a[0], b[1]-a[1]
    c = max(pts, key=lambda p: abs(u*(p[1]-a[1])-v*(p[0]-a[0])))
    x, y = c[0]-a[0], c[1]-a[1]
    cross = 2*(u*y-v*x)
    if abs(cross) < .01*(u*u+v*v) or abs(cross) < 1.e-10:
        return
    ab, ac = u*u+v*v, x*x+y*y
    return (a[0]+(ab*y-ac*v)/cross, a[1]+(ac*u-ab*x)/cross)


def _summary(group):
    ref = min(group, key=lambda m: (not bool(m.get('wizard')), -m['layers'][0]['sweep'],
                                    m['center'][0], -m['center'][1]))
    return dict(view=ref['view'], members=[m['edge'] for m in group],
                count=len(group), target=ref['edge'])


def _ring(center, source, group, scale):
    if len(group) < 3:
        return
    # 阵列复制面可能不在 HoleWzd.codes 中。只有孔径、轴长、面积和同一
    # 圆上的种子工艺唯一匹配时才归组，不能把相邻结构圆当作螺钉孔。
    seeds = defaultdict(dict)
    for m in group:
        if m['wizard']:
            seeds[m['signature']][m['feature']] = m
    if not seeds:
        return
    clones = {}
    actual = []
    for m in group:
        if not m['wizard']:
            matches = seeds.get(m['signature'], {})
            if len(matches) != 1:
                continue
            clones[m['edge']] = next(iter(matches.values()))
        actual.append(m)
    if len(actual) < 3:
        return
    def angle(m):
        x, y = m['center']
        return degrees(atan2(y-center[1], x-center[0])) % 360
    actual.sort(key=angle)
    angles = [angle(m) for m in actual]
    gaps = [v-u for u, v in zip(angles, angles[1:]+[angles[0]+360])]
    if min(gaps) < .001:
        return
    diameters = [2*dist(m['center'], center)/scale for m in actual]
    d = median(diameters)
    if max(diameters)-min(diameters) > 2*TOL or max(m['diameter'] for m in actual) >= d:
        return
    even = max(gaps)-min(gaps) < .005
    if source == 'fitted':
        # 矩形四角和任意三点都能拟合圆。无外部中心时只接受完整的、
        # 均布的非四角孔系。四孔须有真实轮廓或给定参考中心。
        if not even or len(group) == 4:
            return
    # 有角向断口的局部阵列给出越过 0° 的最短索引范围。
    k = max(range(len(gaps)), key=gaps.__getitem__)
    start = angles[(k+1) % len(angles)]
    arc = [start, start+360-gaps[k]] if gaps[k] >= 180-.001 else None
    plan = dict(_summary(actual), center=list(center), diameter=round(d, 5),
                angles=[round(a, 5) % 360 for a in angles], even=even, source=source,
                arc=[round(a, 5) for a in arc] if arc else None,
                max_error=round(max(abs(v-d) for v in diameters), 7))
    return plan, actual, clones


def _patterns(mouths, centers, edges, adj, ff, wi, scale):
    hypotheses = {}
    groups = [g for g in _bins(mouths, lambda m: m['depth'], TOL*scale) if len(g) >= 3]

    def consider(p, src, group):
        result = _ring(p, src, group, scale)
        if result:
            key = frozenset(result[0]['members'])
            hypotheses.setdefault(key, result)
    for p, src in _anchors(centers, edges, adj, ff, wi, scale):
        for group in groups:
            for same in _bins(group, lambda m: dist(p, m['center']), TOL*scale):
                if len(same) >= 3:
                    consider(p, src, same)
    for group in groups:
        by_feature = defaultdict(list)
        for m in group:
            if m['wizard']:
                by_feature[m['feature']].append(m)
        for subset in by_feature.values():
            if len(subset) >= 3:
                p = _fitted(subset)
                if p:
                    consider(p, 'fitted', subset)
    # 多个等价候选争用同一孔时不自动选择。完整实测孔组优先于子集。
    candidates = {ids: result for ids, result in hypotheses.items()
                  if not any(ids < other for other in hypotheses)}
    results = []
    for ids, (plan, actual, clones) in candidates.items():
        if any(ids != other and ids & other for other in candidates):
            continue
        for m in actual:
            if m['edge'] in clones:
                seed = clones[m['edge']]
                m['pattern_seed'] = seed['edge']
                m['thread_depth'] = seed['thread_depth']
            m['pattern'] = plan['target']
        results.append(plan)
    return sorted(results, key=lambda x: (x['center'], x['diameter']))


def _spec(m):
    """不按特征名字拆解螺纹。孔向导同面有多层工艺时也要逐一核对。"""
    rows = list(m['outer']) + [r for r in m['layers'] if r['wizard']]
    return tuple((r['diameter'], *(r['wizard'].get(k) for k in (
        'Type', 'FastenerSize', 'ThreadClass', 'EndCondition', 'ThreadEndCondition',
        'TapDrillDiameter', 'TapDrillDepth', 'HoleDepth', 'Depth', 'ThreadDepth'))) for r in rows)


def _rows(items, scale):
    for axis in (0, 1):
        for chain in _bins(items, lambda r: r['center'][1-axis], TOL*scale):
            if len(chain) > 1:
                yield axis, sorted(chain, key=lambda r: r['center'][axis])


def _line(group, axis, scale):
    a, b = group[0], group[-1]
    u, v = a['center'][:], b['center'][:]
    u[axis] -= a['diameter']*scale/2+2.5
    v[axis] += b['diameter']*scale/2+2.5
    return dict(_summary(group), axis='hv'[axis], line=[*u, *v])


def _ordinary(group, scale):
    """完整矩形阵列、同特征的错列孔保留一组。长行与相邻孤孔分开。"""
    if len(group) < 3:
        yield group
        return
    rows = sorted(_rows(group, scale), key=lambda z: -len(z[1]))
    covered = {m['edge'] for _, row in rows if len(row) >= 3 for m in row}
    complete = len(covered) == len(group)
    features = {m['feature'] for m in group}
    if len(features) == 1 and (not rows or len(rows[0][1]) < 3 or complete):
        yield group
        return
    rest = {m['edge']: m for m in group}
    long_row = False
    for axis, row in rows:
        if len(row) < 3 or not all(m['edge'] in rest for m in row):
            continue
        yield row
        long_row = True
        for m in row:
            rest.pop(m['edge'])
    if long_row:
        for _, row in _rows(list(rest.values()), scale):
            if all(m['edge'] in rest for m in row):
                yield row
                for m in row:
                    rest.pop(m['edge'])
        for m in rest.values():
            yield [m]
    else:
        sub = defaultdict(list)
        for m in rest.values():
            sub[m['feature']].append(m)
        yield from sub.values()


def _families(mouths, patterns, scale):
    index = {m['edge']: m for m in mouths}
    families, lines = [], []

    def record(group, pattern=None):
        summary = _summary(group)
        ref = index[summary['target']]
        w = ref['wizard'] or {}
        verified = all(m['wall'] for m in group)
        local = [dict(edge=m['edge'], thread_depth=m['thread_depth'], wall=m['wall'])
                 for m in group if m['tapped'] is False]
        spec = w.get('FastenerSize') if w.get('ThreadDepth') else f"Ø{ref['diameter']:g}"
        summary.update(feature=ref['feature'], spec=spec,
                       diameter=ref['diameter'], tool_edge=ref['tool_edge'],
                       pattern=pattern, bore_through=True if verified else None,
                       tap_through=(all(m['tapped'] for m in group)
                                    if all(m['tapped'] is not None for m in group) else None),
                       exceptions=local)
        families.append(summary)
        if pattern is None:
            lines.extend(_line(row, axis, scale) for axis, row in _rows(group, scale))
        return summary

    for p in patterns:
        parts = defaultdict(list)
        for i in p['members']:
            m = index[i]
            seed = index[m.get('pattern_seed', i)]
            parts[_spec(seed)].append(m)
        p['families'] = [record(group, p['target']) for group in parts.values()]

    normal = [m for m in mouths if 'pattern' not in m and m['wizard']]
    for group in _bins(normal, lambda m: m['depth'], TOL*scale):
        # 共线、同一安装面、同规格且有完整出口证据才跨特征合并通孔。
        through, plain = defaultdict(list), defaultdict(list)
        for m in group:
            w = m['wizard']
            if m['wall']:
                through[(m['plane'], m['diameter'], w.get('FastenerSize'),
                         w.get('ThreadClass'), w.get('Type'))].append(m)
        used = set()
        steps = defaultdict(list)
        for m in group:
            step = m.get('back_step')
            if step:
                steps[m['host_feature'], m['diameter'], step['diameter'], step['depth']].append(m)
        for holes in steps.values():
            s = record(holes)
            step = holes[0]['back_step']
            s.update(back_step=dict(diameter=step['diameter'], depth=step['depth']), bore_through=True)
            used.update(m['edge'] for m in holes)
        for holes in through.values():
            for _, chain in sorted(_rows(holes, scale), key=lambda z: -len(z[1])):
                if any(m['edge'] in used for m in chain):
                    continue
                record(chain)
                used.update(m['edge'] for m in chain)
        for m in group:
            if m['edge'] not in used:
                plain[m['diameter'], _spec(m)].append(m)
        for part in plain.values():
            for family in _ordinary(part, scale):
                record(family)
    # 等位只表达位置，不取代工艺分组。通孔出口资料不足时可以共用
    # 一条中心线，但绝不能因此抹去不同的牙深、沉台或底孔要求。
    level = defaultdict(list)
    for m in normal:
        level[m['plane'], m['diameter'], m['wizard'].get('FastenerSize')].append(m)
    for aligned in level.values():
        for axis, row in _rows(aligned, scale):
            if len(row) < 3:
                continue
            ids = {m['edge'] for m in row}
            if any(ids <= set(l['members']) and l['axis'] == 'hv'[axis] for l in lines):
                continue
            lines = [l for l in lines if l['axis'] != 'hv'[axis] or not set(l['members']) < ids]
            lines.append(_line(row, axis, scale))
    return families, lines


def _analyze_view(view, edges, adjacent, ff, wi, steps, scale, section, centers, bores, approved):
    scale = float(scale)
    if not isfinite(scale) or scale <= 0:
        raise ValueError('需要正的视图比例')
    edges = ({int(i): g for i, g in edges.items()} if isinstance(edges, dict)
             else {g[0]: g for g in edges})
    adj = {int(i): ids for i, ids in adjacent.items()}
    mouths = list(_mouths(view, edges, adj, ff, wi, steps, scale, bores, approved))
    patterns = _patterns(mouths, centers, edges, adj, ff, wi, scale)
    mouths = [m for m in mouths if m['wizard'] or 'pattern' in m]
    families, lines = _families(mouths, patterns, scale)
    front = max((g[6] for g in edges.values() if g[1] in ('c', 'l')), default=0.)
    return dict(view=view, section=bool(section), scale=scale, front=front,
                patterns=patterns, families=families, centerlines=lines, mouths=mouths)


def analyze_view(view, edges, adjacent, faces, wizards, scale, *, section=False,
                 centers=None, bores=None, approved_depths=None):
    """单视图解析。centers 可传图纸毫米的参考中心序列，无须预先登记直径。"""
    ff, wi, steps = _index(faces, wizards)
    return _analyze_view(view, edges, adjacent, ff, wi, steps, scale, section, centers,
                         bores or {}, approved_depths or {})


def analyze(geo, adj, faces, wizards, scales, *, sections=(), centers=None,
            bores=None, approved_depths=None):
    """一次扫描。views 保留各视图的候选，顶层只保留消除跨视图重复的组。

    bores 为圆柱面号到其两端邻面列表的映射，approved_depths 为本件已批准
    的特征名到牙深的映射。缺少出口证据不删深度，缺少孔向导不推断规格。
    """
    ff, wi, steps = _index(faces, wizards)
    bores = _visible_ends(geo, adj, ff, wi, scales, bores or {})
    views = {}
    best = {}
    for k in geo:
        data = _analyze_view(k, geo[k], adj[k], ff, wi, steps, scales[k], k in sections,
                             (centers or {}).get(k), bores or {}, approved_depths or {})
        views[k] = data
        # 以实际圆柱面和孔口三维坐标识别同一孔。先保留完整孔系，再优先
        # 放大展示、入口处遮挡较少的视图。平分时优先非剖视图。
        counts = {i: p['count'] for p in data['patterns'] for i in p['members']}
        for m in data['mouths']:
            key = m['face'], tuple(m['model'])
            if m['outer'] and 'model' in m['outer'][0]:
                outer = m['outer'][0]
                key = outer['face'], tuple(outer['model'])
            if m['back_step']:
                step = m['back_step']
                end = list(m['model'])
                end[step['axis']] = step['end']
                key = step['face'], tuple(end)
            score = (counts.get(m['edge'], 0), bool(m['back_step']), not bool(m['outer']), data['scale'],
                     round((m['depth']-data['front'])/data['scale'], 4),
                     not data['section'], str(k))
            if key not in best or score > best[key][0]:
                best[key] = (score, m)
    result = dict(views=views, mouths=[], families=[], centerlines=[], patterns=[])
    chosen = defaultdict(set)
    for _, m in best.values():
        chosen[m['view']].add(m['edge'])
    for k, data in views.items():
        selected = chosen[k]
        members = [m for m in data['mouths'] if m['edge'] in selected]
        patterns = [dict(p) for p in data['patterns'] if set(p['members']) <= selected]
        families, lines = _families(members, patterns, data['scale'])
        result['mouths'].extend(members)
        result['patterns'].extend(patterns)
        result['families'].extend(families)
        result['centerlines'].extend(lines)
    return result
