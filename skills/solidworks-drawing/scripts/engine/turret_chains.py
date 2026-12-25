"""纯几何生成 SOLIDWORKS 水平、竖直定位尺寸链。无 CAD、无旧图号依赖。

plan 的每一项可送 n14.dn(b, view, edges, *xy, axis, value, prec=precision)。
edges 是当前视图可选的真实模型边，圆按中心量取，不使用切点或改写尺寸。
"""
from collections import defaultdict
from math import dist, isfinite
from drawing_rules import eligible_face

TOL = .001


def _overlap(a, b, gap=0.):
    return not (a[2]+gap <= b[0] or b[2]+gap <= a[0]
                or a[3]+gap <= b[1] or b[3]+gap <= a[1])


def _extent(faces):
    boxes = [f['code'][2] for f in faces.values() if len(f.get('code', ())) >= 3]
    if not boxes:
        raise ValueError('缺少实体包围盒')
    return [(min(b[i] for b in boxes), max(b[i+3] for b in boxes)) for i in range(3)]


def _projection(meta, model):
    mat = meta.get('mat', meta.get('ar'))
    if not mat:
        return
    scale = float(meta.get('scale', mat[12]))
    if not isfinite(scale) or scale <= 0 or abs(scale-mat[12]) > 1.e-6:
        raise ValueError('视图比例与变换矩阵不一致')
    box, directions = [0.]*4, []
    for i in (0, 1):
        col = mat[i:9:3]
        j = max(range(3), key=lambda j: abs(col[j]))
        if abs(abs(col[j])-1.) > 1.e-7 or any(abs(col[t]) > 1.e-6 for t in range(3) if t != j):
            return
        directions.append(j)
        box[i], box[i+2] = sorted(mat[9+i]*1000+v*col[j]*scale for v in model[j])
    if directions[0] == directions[1]:
        return
    return dict(box=box, directions=directions, scale=scale, mat=mat)


def _axes(patterns, edges, adjacent, faces):
    # 螺钉分布圆只定位轴线。外部给定的参考中心若没有实体支撑则不选。
    for pattern in patterns:
        center = pattern['center']
        alternatives = []
        for i, g in edges.items():
            if g[1] != 'c' or g[5] < 180 or dist(g[2:4], center) > .0005:
                continue
            pair = adjacent.get(i, ())
            if len(pair) != 2 or not all(z >= 0 and z in faces for z in pair):
                continue
            if not any(faces[z]['code'][0] == 4002 for z in pair):
                continue
            alternatives.append((g[5], g[4], g[6], i))
        if alternatives:
            yield max(alternatives)[-1]


def _supports(view, ix, faces):
    """只取法向投影的正交轮廓边，按确认的适用范围筛选起算面。"""
    axis = view['directions'][ix]
    mat, scale = view['mat'], view['scale']
    for i, g in view['edges'].items():
        if g[1] != 'l' or abs(g[2+ix]-g[4+ix]) > TOL*scale:
            continue
        lo, hi = sorted((g[3-ix], g[5-ix]))
        if hi-lo < .5 or len(g) < 10 or not g[8] or not g[9]:
            continue
        a = g[2+ix]
        coord = g[8][axis]
        if abs(coord-g[9][axis]) > TOL:
            continue
        if abs(mat[ix+9]*1000+mat[3*axis+ix]*coord*scale-a) > TOL*scale:
            continue
        ids = [z for z in view['adj'].get(i, ()) if z >= 0 and z in faces
               and faces[z]['code'][0] == 4001 and abs(faces[z]['props'][axis]) > .999999
               and abs(faces[z]['code'][2][axis]-coord) < TOL]
        if len(ids) != 1:
            continue
        f = faces[ids[0]]
        yield dict(edge=i, x=a, lo=lo, hi=hi, eligible=eligible_face(f,'location'),
                   role='datum', model=coord, node=('plane',ids[0]))


def _in_view(view, g, source):
    """Check both sheet coordinates and viewing depth, even for a 1-D dimension."""
    if len(g)<10 or g[1]!='c' or not g[9] or len(g[9])!=3:
        return False
    m, scale = view['mat'], view['scale']
    center = g[9]
    observed = (g[2],g[3],g[6])
    projected = [m[9+i]*1000 + scale*sum(x*y for x,y in zip(center,m[i:9:3])) for i in range(3)]
    if not all(isfinite(v) for v in (*center,*observed,*projected)):
        return False
    if dist(projected,observed)>TOL*scale+2.e-6:
        return False
    # A re-bound circle at the same station can still be the back rim.
    if source:
        if source.get('model') is not None and not dist(source['model'],center)<=TOL:
            return False
        if source.get('depth') is not None and not abs(source['depth']-g[6])<=TOL*scale:
            return False
        if source.get('center') is not None and not dist(source['center'][:2],observed[:2])<=TOL*scale:
            return False
        if source.get('diameter') is not None and not abs(source['diameter']-g[4])<=TOL:
            return False
    return True


def _normal_rim(view, g, adjacent, faces, source, role):
    """True for a proved front-on rim, False for a conflict, None for incomplete data.

    A single point of an inclined circle can satisfy a radius test. Use its real
    support and axis, even when the projection happens to have a round value.
    """
    if len(adjacent) != 2 or any(j not in faces for j in adjacent):
        return None
    plane_id = next((j for j in adjacent if faces[j]['code'][0] == 4001), None)
    wall_id = next((j for j in adjacent if faces[j]['code'][0] in (4002,4003)), None)
    if wall_id is None:
        return None
    wall = faces[wall_id]
    p = wall.get('props') or ()
    if len(p) < 7 or not all(map(isfinite,p[:7])):
        return None
    normal = view['mat'][2:9:3]
    def parallel(v):
        size = sum(x*x for x in v)**.5
        return size>0 and abs(sum(a*b for a,b in zip(normal,v))) >= size*(1.-1.e-9)
    if not parallel(p[3:6]):
        return False
    # Basic views are orthogonal. Compare only the two transverse model coordinates.
    if any(abs(g[9][j]-p[j])>TOL for j in view['directions']):
        return False
    if wall['code'][0]==4002 and abs(g[4]-p[6]*2)>TOL:
        return False
    if plane_id is None:
        return None
    plane=faces[plane_id]
    n=plane.get('props') or ()
    if len(n)<3:
        return None
    if not parallel(n[:3]):
        return False
    if role == 'pitch':
        if not source or source.get('plane') is None:
            return None
        if source['plane'] != plane_id or wall.get('rev') is False:
            return False
        # In a counterbore the tool diameter can refer to an inner layer.
        layers=source.get('layers') or ()
        if layers and layers[0].get('face')!=wall_id:
            return False
        if wall.get('rev') is None or source.get('model') is None:
            return None
    return True


def _points(view, ix):
    """投影与三维中心必须符合当前视图的变换。等位只占一个起算站。"""
    axis = view['directions'][ix]
    mat = view['mat']
    for i, role in view['centers'].items():
        g = view['edges'][i]
        if g[1] != 'c' or len(g) < 10 or len(g[9]) != 3:
            continue
        if role == 'pitch' and abs(g[5]-360.) > .005:
            continue
        x, y = g[2+ix], g[3-ix]
        coord = g[9][axis]
        if abs(mat[ix+9]*1000+mat[3*axis+ix]*coord*view['scale']-x) > TOL*view['scale']:
            continue
        yield dict(edge=i, x=x, lo=y, hi=y, role=role, model=coord,
                   node=view['nodes'].get(i, ('edge',view['key'],i)))


def _nearest(nodes, side):
    return min(nodes, key=lambda n: (-n['hi'] if side > 0 else n['lo'], n['lo']-n['hi'], n['x']))


def _lines_for_view(view, ix, faces, datum):
    support = list(_supports(view, ix, faces))
    lo, hi = view['box'][ix::2]
    tol = TOL*view['scale']
    ends = [[p for p in support if abs(p['x']-v) <= tol] for v in (lo, hi)]
    if datum is None:
        # 仅取符合本件条件且位于最大外形处的平面作为尺寸起算线。
        # 这是尺寸定位依据，不是形位公差基准，也不据此生成基准代号。
        refs = [p for end in ends for p in end if p['eligible']]
    else:
        refs = [p for p in support if p['eligible'] and p['edge'] == datum]
        if not refs:
            raise ValueError('登记的起算边不符合本件条件或不是本视图正交投影')
    return refs, ends


def _chains(view, ix, refs):
    """优先沿真实孔排连线，避免把不同行的邻近坐标串成很小的尺寸。"""
    pts = {p['edge']: p for p in _points(view, ix)}
    box = view['box']
    # 三维轴线、入口及定位面均已确认时，保留真实模型站位。稀疏的
    # 旧数据没有法向证据时，单个非常规值仍需登记起算面或同排依据。
    if refs and not view['explicit']:
        aligned=set()
        for family in view['chains'][ix]:
            row=[pts[e] for e in family if e in pts]
            if (len(row)>=2 and max(p['lo'] for p in row)-min(p['lo'] for p in row)<=TOL*view['scale']
                    and max(p['x'] for p in row)-min(p['x'] for p in row)>TOL*view['scale']):
                aligned.update(p['edge'] for p in row)
        def supported(p):
            if p['edge'] in aligned or p['edge'] in view.get('verified',()):
                return True
            return any(abs((d := p['model']-r['model']) - round(d, 2)) < .0001 for r in refs)
        for key in [k for k,p in pts.items() if not supported(p)]:
            if view.get('review') is not None:
                view['review'].append([view['key'],'定位依据待核实','hv'[ix],key])
            del pts[key]
    at = {}
    stations = []
    for p in sorted(pts.values(), key=lambda p: p['x']):
        if not stations or abs(p['model']-stations[-1][0]['model']) >= TOL:
            stations.append([])
        stations[-1].append(p)
        at[p['edge']] = len(stations)-1
    parent = list(range(len(stations)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def travel(p, side):
        return box[3-ix]-p['hi'] if side > 0 else p['lo']-box[1-ix]

    def common(parts):
        def cost(side):
            return sum(travel(_nearest(items, side), side) for items in parts)
        side = min((-1, 1), key=cost)
        return side, [_nearest(items, side) for items in parts]

    for family in view['chains'][ix]:
        slots = defaultdict(list)
        for edge in family:
            if edge in pts:
                slots[at[edge]].append(pts[edge])
        if len(slots) < 2:
            continue
        side, row = common([slots[i] for i in sorted(slots)])
        batch = []
        for a,b in zip(row, row[1:]):
            i, j = root(at[a['edge']]), root(at[b['edge']])
            if i != j:
                parent[j] = i
                batch.append((a,b))
        if batch:
            yield side, batch

    # 每个独立孔系仅一条起算尺寸。已有一条尺寸贯穿的孔排不另建闭环。
    if not refs:
        return
    components = defaultdict(list)
    for i, station in enumerate(stations):
        components[root(i)].extend(station)
    links = []
    for group in components.values():
        if any(abs(p['model']-r['model']) < TOL for p in group for r in refs):
            continue
        options = []
        for side in (-1,1):
            for p in group:
                for ref in refs:
                    d = abs(p['x']-ref['x'])
                    cost = d + travel(ref, side) + travel(p, side)
                    options.append((cost, side, ref, p))
        if options:
            _, side, a, b = min(options, key=lambda r: r[0])
            links.append((abs(a['x']-b['x']), side, sorted((a, b), key=lambda p:p['x'])))
    for _, side, pair in sorted(links, key=lambda z: z[0]):
        yield side, [tuple(pair)]


def _family_rows(k, recognized):
    """先锁定同排中心线，再处理整组、等位孔和同一面内的零散孔。"""
    groups = []
    singles = defaultdict(list)
    by_edge = {m['edge']:m for m in recognized['mouths'] if m['view'] == k}
    for family in recognized['families']:
        if family['view'] != k or family.get('pattern') is not None:
            continue
        ids = family['members']
        if len(ids) == 1:
            m = by_edge[ids[0]]
            singles[m['plane'], family.get('spec')].append(m['edge'])
        else:
            groups.append(ids)
    groups.extend(s for s in singles.values() if len(s) >= 2)
    result = []
    for axis in 'hv':
        rows = [r['members'] for r in recognized['centerlines']
                if r['view'] == k and r['axis'] == axis]
        ordered = sorted(rows, key=lambda r: -len(r)) + sorted(groups, key=lambda r: -len(r))
        result.append(ordered)
    return result


def _task(k, view, ix, a, b, side, overall=False):
    v = round(abs(a['model']-b['model']), 4)
    if v <= TOL or abs(abs(a['x']-b['x'])/view['scale']-v) > TOL:
        return
    role = ('overall' if overall else 'axis' if 'axis' in (a['role'], b['role'])
            else 'datum' if 'datum' in (a['role'], b['role']) else 'pitch')
    precision = len(f'{v:.4f}'.rstrip('0').partition('.')[2])
    return dict(view=k, edges=[a['edge'], b['edge']], axis='hv'[ix], value=v,
                precision=precision, role=role, side=side, span=sorted((a['x'], b['x'])),
                _link=dict(axis=view['directions'][ix],start=a['node'],end=b['node'],
                           sign=1 if a['model']<b['model'] else -1,
                           measured=abs(a['model']-b['model'])))




def _width(task):
    # 现行模板的 3.5 mm 字高，按数字实际字宽及两边留白计算。
    s = f"{task['value']:.{task['precision']}f}"
    return 2.1*len(s)+1.7


def _avoid_witnesses(result, data, bounds, boxes, labels):
    """尺寸线排齐后再沿线移动文字，优先用线内空档，短尺寸允许两端外置。"""
    rays = []
    for task in result:
        a = 'hv'.index(task['axis'])
        y = task['xy'][1-a]
        for i in task['edges']:
            g = data[task['view']]['edges'][i]
            u = g[a+2]
            v = g[3-a] if g[1]=='c' else min((g[3-a],g[5-a]), key=lambda z: abs(y-z))
            lo, hi = (v,y+2) if y>v else (y-2,v)
            rays.append((u-.2,lo,u+.2,hi) if not a else (lo,u-.2,hi,u+.2))

    for pos, (rect, line) in enumerate(labels):
        if not any(_overlap(rect, ray) for ray in rays):
            continue
        task = result[pos]
        a = 'hv'.index(task['axis'])
        x = task['xy'][a]
        half = _width(task)/2
        lower, upper = bounds[a]+half, bounds[a+2]-half
        # 排除邻近视图、界线和已有线段上的字框中心区间。求差集后仅需
        # 比较少量区间端点，不必逐步尝试或反复操作 CAD。
        forbidden = []
        def block(box):
            if rect[1-a] < box[3-a]+.4 and rect[3-a]+.4 > box[1-a]:
                forbidden.append((box[a]-half-.4, box[a+2]+half+.4))
        for r in rays:
            block(r)
        for b in boxes:
            block(b)
        for j, (label, segment) in enumerate(labels):
            if pos != j:
                block(label)
                block(segment)
        lo, hi = line[a], line[a+2]
        lower, upper = max(lower,lo-18.), min(upper,hi+18.)
        valid = []
        for u,v in sorted(forbidden):
            if u > lower and lower <= upper:
                valid.append((lower,min(u,upper)))
            lower = max(lower,v)
            if lower > upper:
                break
        if lower < upper:
            valid.append((lower,upper))
        def cost(y):
            return abs(y-x) + (0 if lo < y < hi else 20.)
        if not valid:
            continue
        t = min((max(u,min(x,v)) for u,v in valid), key=cost)
        labels[pos][0][a] += t-x
        labels[pos][0][a+2] += t-x
        task['xy'][a] = round(t,5)


def _place(task, view, bounds, boxes, labels, lanes, overall=False, first=0):
    ix = 'hv'.index(task['axis'])
    lo, hi = task['span']
    side = task['side']
    n = 3-ix if side > 0 else 1-ix
    base = view['box'][n]
    width = _width(task)
    t = (lo+hi)/2
    first = lanes[task['view'], ix, side]+1 if overall else first
    for level in range(first, 10):
        lane = base+side*(10+8*level)
        if side*(bounds[n]-lane) < 4.:
            break
        label = [t-width/2, lane-3.5, t+width/2, lane+3.5]
        line = [lo, lane-.5, hi, lane+.5]
        if ix:
            label = [label[1], label[0], label[3], label[2]]
            line = [line[1], line[0], line[3], line[2]]
        if any(label[i]<bounds[i] or label[i+2]>bounds[i+2] for i in (0,1)):
            continue
        if any(_overlap(line, r, 3.) or _overlap(label, r, 2.) for r in boxes):
            continue
        if any(_overlap(label, rect, 1.) or _overlap(line, rect, .2)
               or _overlap(label, segment, .2) or _overlap(line, segment) for rect, segment in labels):
            continue
        result = {k:v for k,v in task.items() if k not in ('side', 'span')}
        result['xy'] = [round(c, 5) for c in ((t, lane) if ix == 0 else (lane, t))]
        return level, (label, line), result




def _aligned(batch, view, bounds, boxes, labels, lanes):
    """若能统一坐标安放整条尺寸链，就不将末端短尺寸挤回内排。"""
    if len(batch) < 2:
        return
    level = 0
    for _ in range(10):
        picks = []
        shadow = labels[:]
        for task in batch:
            result = _place(task, view, bounds, boxes, shadow, lanes, first=level)
            if not result:
                return
            if result[0] != level:
                level = result[0]
                break
            picks.append(result)
            shadow.append(result[1])
        if len(picks) == len(batch):
            return picks


def plan(geo, adj, faces, views, recognized, *, datums=None, bounds=None, review=None, blocked=()):
    """输入当前件的视图元数据、turret_patterns.analyze 的识别结果。

    datums 可给 {视图: {'h': 起算边号, 'v': 起算边号}}。缺乏适用的外形基面、
    又没有登记起算线时，只输出可确定的孔心相对尺寸。bounds 为图纸毫米
    [左、下、右、上]。放不下、不满足投影或无实体支撑的尺寸均不硬套。
    """
    faces = ({int(i): f for i,f in faces.items()} if isinstance(faces, dict) else
             {f.get('j', i): f for i,f in enumerate(faces) if f})
    model = _extent(faces)
    bounds = bounds or [-float('inf'), -float('inf'), float('inf'), float('inf')]
    datums = datums or {}
    data = {}
    boxes = []
    for k, raw in geo.items():
        if k not in views:
            continue
        meta = views[k]
        # 剖视、局部放大与辅助视图只占据实际图幅。按整件包围盒乘局部比例，
        # 会把相邻投影乃至整张纸误判成禁排区，也不能据此取整件外形尺寸。
        if meta.get('type') in (2,3,5):
            outline = meta.get('outline')
            if outline and len(outline)==4 and all(isfinite(x) for x in outline):
                boxes.append(outline)
            continue
        v = _projection(meta, model)
        if not v:
            continue
        edges = ({int(i): g for i,g in raw.items()} if isinstance(raw, dict)
                 else {g[0]:g for g in raw})
        pairs = {int(i): a for i,a in adj[k].items()}
        pcd = [p for p in recognized.get('patterns', ()) if p['view'] == k]
        centers = {m['edge']: 'pitch' for m in recognized.get('mouths', ())
                   if m['view'] == k and 'pattern' not in m and m['edge'] in edges}
        centers.update({i: 'axis' for i in _axes(pcd, edges, pairs, faces)})
        sources={m['edge']:m for m in recognized.get('mouths',()) if m['view']==k}
        verified=set()
        nodes={}
        for i in list(centers):
            rim = _normal_rim(v,edges[i],pairs.get(i,()),faces,sources.get(i),centers[i]) if _in_view(v,edges[i],sources.get(i)) else False
            if rim is True:
                verified.add(i)
                wall=next(z for z in pairs[i] if faces[z]['code'][0] in (4002,4003))
                nodes[i]=('axis',wall)
            elif rim is False:
                del centers[i]
                if review is not None:
                    review.append([k,'孔心投影、轴向或深度与模型不符',i])
        v.update(edges=edges, adj=pairs, centers=centers, chains=_family_rows(k, recognized),
                 verified=verified,nodes=nodes,review=review,key=k)
        data[k] = v
    boxes.extend(v['box'] for v in data.values())
    boxes.extend(blocked)
    lanes = defaultdict(lambda: -1)
    result, labels = [], []
    overall = defaultdict(list)
    for k, v in data.items():
        for ix, axis in enumerate('hv'):
            refs, ends = _lines_for_view(v, ix, faces, datums.get(k, {}).get(axis))
            v['explicit'] = axis in datums.get(k, {})
            for side, chain in _chains(v, ix, refs):
                batch = [task for a,b in chain if (task := _task(k, v, ix, a, b, side))]
                aligned = _aligned(batch, v, bounds, boxes, labels, lanes)
                for idx, task in enumerate(batch):
                    side = task['side']
                    best = aligned[idx] if aligned else _place(task, v, bounds, boxes, labels, lanes)
                    if not best:
                        side = -side
                        task['side'] = side
                        best = _place(task, v, bounds, boxes, labels, lanes)
                        if not best:
                            if review is not None:
                                review.append([k,'定位尺寸缺少位置',axis,task['edges']])
                            continue
                    level, pair, item = best
                    labels.append(pair)
                    result.append(item)
                    lanes[k, ix, side] = max(level, lanes[k, ix, side])
            if all(ends):
                for side in (-1, 1):
                    a, b = (_nearest(end, side) for end in ends)
                    task = _task(k, v, ix, a, b, side, overall=True)
                    if task:
                        # 优先界线短、外形支撑线长的投影视图。
                        border = v['box'][3-ix if side > 0 else 1-ix]
                        d = sum(min(abs(p['lo']-border), abs(p['hi']-border))
                                -.05*(p['hi']-p['lo']) for p in (a,b))
                        overall[v['directions'][ix]].append((d, task))
    for axis, choices in sorted(overall.items()):
        options = []
        for d, task in choices:
            option = _place(task, data[task['view']], bounds, boxes, labels, lanes, overall=True)
            if option:
                options.append((d + 10*option[0], option))
        if options:
            _, (_, pair, item) = min(options, key=lambda r: r[0])
            result.append(item)
            labels.append(pair)
    _avoid_witnesses(result, data, bounds, boxes, labels)
    from chain_constraints import reconcile
    return reconcile(result,review)
