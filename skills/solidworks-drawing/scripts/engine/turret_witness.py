"""面公差单独指向投影延长线。纸面坐标 mm，写入时换算到所属视图的草图。"""
from math import cos, dist, hypot, sin
from association_guard import project, shape, require


def extension(a, b, tip, reach=2.0):
    """返回靠箭头的真实端点及其向外共线段。轮廓上的点不加延长线。"""
    span = dist(a, b)
    require(span > .001, '被测投影退化为一点')
    u, v = ((q-p)/span for p, q in zip(a, b))
    x, y = tip[0]-a[0], tip[1]-a[1]
    require(abs(x*v-y*u) <= .005, '公差箭头不在投影线上')
    t = x*u+y*v
    if -.005 <= t <= span+.005:
        return None
    start, sign, gap = (b, 1, t-span) if t > span else (a, -1, -t)
    length = min(reach, gap*.5)
    require(length >= .3, '落点太靠近交角')
    return tuple(start), (start[0]+sign*u*length, start[1]+sign*v*length)


def local(view, xy):
    x, y = view.Position[:2]
    dx, dy = ((p*.001-q)/view.ScaleDecimal for p, q in zip(xy, (x, y)))
    a = view.Angle
    return (cos(a)*dx+sin(a)*dy, -sin(a)*dx+cos(a)*dy, 0.)


def _same_line(a, b):
    # 同一条线从 SelectionMgr、约束或标注读回时可能是不同的 COM 包装。
    return (a.GetSketch == b.GetSketch and tuple(a.GetID) == tuple(b.GetID)
            and a.GetType == b.GetType == 0 and not a.ConstructionGeometry
            and not b.ConstructionGeometry)


def _edge(view, old, alternate):
    original, = old.GetAttachedEntities3
    line = shape(view, original)
    require(old.GetType == 5 and not old.IsDangling and line and line[0] == 'line',
            '只延长独立挂接的实际直边')
    if alternate is None:
        return original
    alt = shape(view, alternate)
    require(alt and alt[0] == 'line', '备选投影不是直线')
    # 同一被测平面可分多段。两段必须共享唯一且正投影成线的平面。
    shared = [f for f in original.GetTwoAdjacentFaces2 or () if f is not None
              and f in (alternate.GetTwoAdjacentFaces2 or ())]
    require(len(shared) == 1 and shared[0].GetSurface.IsPlane, '两边不属于同一被测面')
    tr = view.ModelToViewTransform.ArrayData
    normal = shared[0].GetSurface.PlaneParams[:3]
    require(abs(sum(normal[i]*tr[i*3+2] for i in range(3))) < 1.e-6,
            '公共面不是侧立的被测面')
    for p in alt[1:]:
        extension(*line[1:], p)
    return alternate


def _segment(doc, view, edge, tip, vecd, call):
    _, a, b = shape(view, edge)
    pts = extension(a, b, tip)
    require(pts is not None, '落点在轮廓上，应直接标注')
    vertices = [v for v in (call(edge.GetStartVertex), call(edge.GetEndVertex))
                if v is not None and dist(project(view, call(v.GetPoint))[:2], pts[0]) < .002]
    require(len(vertices) == 1, '找不到唯一的模型端点')
    manager = doc.SketchManager
    prev = manager.AddToDB
    try:
        manager.AddToDB = True
        line = manager.CreateLine(*local(view, pts[0]), *local(view, pts[1]))
    finally:
        manager.AddToDB = prev
    require(line is not None and line.GetSketch == call(view.GetSketch), '延长线所属视图有误')
    if line.Width != 0:
        line.Width = 0
    if line.Style != 0:
        line.Style = 0
    relations = call(view.GetSketch).RelationManager
    # swConstraintType_COLINEAR / COINCIDENT，两个原生约束均指向模型。
    require(relations.AddRelation(vecd([line, edge]), 27) is not None, '未能约束到被测投影')
    point = call(line.GetStartPoint2)
    require(relations.AddRelation(vecd([point, vertices[0]]), 9) is not None, '未锁定外伸端点')
    return line


def _select(doc, view, line, tip):
    sel = doc.SelectionManager
    sd = sel.CreateSelectData
    sd.View = view
    sd.X, sd.Y, sd.Z = local(view, tip)
    require(line.Select4(False, sd) and sel.GetSelectedObjectCount2(-1) == 1 and
            sel.GetSelectedObjectsDrawingView2(1, -1).GetName2 == view.GetName2 and
            _same_line(sel.GetSelectedObject6(1, -1), line), '延长线选择错误')


def place(api, doc, view, old, frames, frame_xy, tip, alternate=None):
    """先建新公差，确认文字、落点和实际引用。调用者须在整批验证后再移除旧公差。"""
    from geometric_frames import normalize,capture,expected
    call = api['call']
    prepared = normalize(frames,'edge')
    require(capture(call(old.GetSpecificAnnotation),call)==expected(prepared),
            '旧公差与移位计划内容不同，不能仅靠显示文字替换')
    require(any(a == old for a in view.GetAnnotations or ()), '公差不在目标视图')
    attached, = old.GetAttachedEntities3
    if not shape(view, attached):
        require(hasattr(attached, "GetStartPoint2"), "面公差不能挂在尺寸上")
        # 重跑同一已核准的排版时，只复核，不重建。
        require(dist(tuple(t*.001 for t in frame_xy), old.GetPosition[:2]) < .00002
                and old.GetLeaderCount == 1
                and dist(tuple(t*.001 for t in tip), old.GetLeaderPointsAtIndex(0)[-3:-1]) < .00002,
                '现有挂接不是本次面投影方案')
        source(view, old, call)
        return old
    edge = _edge(view, old, alternate)
    return insert(api, doc, view, edge, frames, frame_xy, tip, previous=old)


def insert(api, doc, view, edge, frames, frame_xy, tip, *, previous=None):
    """Build directly on an approved model edge, without a temporary tolerance."""
    from geometric_frames import normalize, write, capture, expected
    call = api['call']
    prepared = normalize(frames, 'edge')
    vecd = api.get('vecd')
    if vecd is None:
        from runner import vecd
    doc.ClearSelection2(True)
    require(doc.ActivateView(view.GetName2), '无法激活面公差所属视图')
    locked = view.FocusLocked
    try:
        view.FocusLocked = True
        line = _segment(doc, view, edge, tip, vecd, call)
        _select(doc, view, line, tip)
        gt = call(doc.InsertGtol)
        doc.ClearSelection2(True)
        require(gt is not None, '形位公差创建失败')
        write(gt,prepared,call)
        new = gt.GetAnnotation
        new.SetLeader3(1, 0, True, False, False, False)
        api['move'](new, *frame_xy)
        require(not new.IsDangling and capture(gt,call) == expected(prepared)
                and any(a == new for a in view.GetAnnotations or ()), '面公差内容或所属视图不符')
        if previous is not None:
            require(api['ddtext'](new) == api['ddtext'](previous), '面公差内容改变')
        actual, = new.GetAttachedEntities3
        require(_same_line(actual, line) and new.GetLeaderCount == 1, '面公差关联对象不正确')
        coords = new.GetLeaderPointsAtIndex(0)
        require(dist([p*1000 for p in coords[-3:-1]], tip) < .02 and
                dist([p*1000 for p in new.GetPosition[:2]], frame_xy) < .02, '面公差落点改变')
        return new
    finally:
        view.FocusLocked = locked
        doc.ClearSelection2(True)
        doc.ActivateView('')

def _definition(item, relation):
    active = [r for r in item.GetRelations or () if r.GetRelationType == relation and not r.Suppressed]
    require(len(active) == 1, '延长线的共线或端点约束丢失或不唯一')
    pair = active[0].GetDefinitionEntities2
    require(pair is not None and len(pair) == 2 and all(x is not None for x in pair),
            '延长线约束中存在无效对象')
    return pair


def source(view, ann, call):
    """只从工程图中实际存在的约束追溯边和端点，重开时重新取对象。"""
    line, = ann.GetAttachedEntities3
    require(line.GetType == 0 and not line.ConstructionGeometry and
            line.GetSketch == call(view.GetSketch) and line.Style == 0 and line.Width == 0,
            '面公差延长线应为本视图细实线')
    pair = _definition(line, 27)
    edges = [o for o in pair if shape(view, o)]
    require(len(edges) == 1 and shape(view, edges[0])[0] == 'line', '共线约束没有唯一的真实投影边')
    edge = edges[0]
    other = pair[1] if pair[0] is edge else pair[0]
    require(_same_line(line, other), '共线约束所指线段不符')
    p, q = call(line.GetStartPoint2), call(line.GetEndPoint2)
    links = _definition(p, 9)
    verts = [v for v in (call(edge.GetStartVertex), call(edge.GetEndVertex)) if v is not None and v in links]
    require(len(verts) == 1, '延长线没有起自该模型边端点')
    start = project(view, call(verts[0].GetPoint))[:2]
    def paper(pt):
        x, y = view.Position[:2]
        u, v = pt.X*view.ScaleDecimal, pt.Y*view.ScaleDecimal
        a = view.Angle
        return [1000*(x+cos(a)*u-sin(a)*v), 1000*(y+sin(a)*u+cos(a)*v)]
    require(dist(start, paper(p)) < .005, '延长线起点偏离模型端点')
    native = call(ann.GetSpecificAnnotation.GetWitnessLine)
    require(native and len(native) >= 6, '缺少原生公差延长线')
    return edge, [[round(x, 5) for x in pt] for pt in (paper(p), paper(q))], [
        [round(1000*x, 5) for x in native[i:i+2]] for i in (0, 3)]


def evidence(view, ann, geometry):
    edge, root, stroke = source(view, ann, geometry.call)
    return dict(edge=geometry.target(edge), root=root, stroke=stroke)


def real_target(row):
    """取得可核验的原始几何。无实际约束证据的草图不能成为面公差的依据。"""
    target, = row['targets']
    if target[0] != 'sketch':
        return target
    data = row.get('witness')
    if (not data or target[1:3] != [0, False] or data['edge'][0] != 'edge'
            or data['edge'][1][0] != 'line'):
        raise ValueError('面公差延长线缺少真实边或端点约束')
    return data['edge']


def check_path(row, a, b, tip):
    """投影端点到箭头之间必须有连续的细实线，并在箭头外保留出头。"""
    expected = extension(a, b, tip)
    data = row.get('witness')
    if not data:
        if expected:
            # 直接挂接模型边的原生外伸，也须有实际显示的线段，不能只验共线。
            for p, q in row.get('lines', ()):
                if (min(dist(p, expected[0]), dist(q, expected[0])) < .03 and
                        abs(dist(p, tip) + dist(q, tip) - dist(p, q)) < .001):
                    return
            raise ValueError('面公差箭头离开轮廓且缺少显示的延长线')
        return
    if expected is None:
        raise ValueError('延长线箭头反向落回轮廓')
    p, q = data['root']
    u, v = data['stroke']
    # 起点来自本视图内实际约束，短段与原生延长线必须首尾相接。
    if (dist(p, expected[0]) > .03 or dist(q, u) > .01 or dist(p, q) < .2
            or dist(v, tip) < .2 or dist(p, q)+dist(q, tip)-dist(p, tip) > .005
            or dist(u, tip)+dist(v, tip)-dist(u, v) > .005):
        raise ValueError('面公差延长线断开、出头不足或方向错误')
    unit = [(t-s)/dist(p, tip) for s, t in zip(p, tip)]
    if any(abs((s[0]-p[0])*unit[1]-(s[1]-p[1])*unit[0]) > .02 for s in (q, u, v)):
        raise ValueError('延长线偏离了被测面的投影线')
    if not any(max(dist(x,y) for x,y in zip(sorted([u,v]), sorted(line))) <= .01
               for line in row.get('lines', ())):
        raise ValueError('面公差的原生延长线未实际显示')

def _flat_lines(row):
    for a, b in row.get('lines', ()):
        if a != b:
            yield (*a, *b)


def _labels(row):
    from sheet_layout import bounds
    for (s, h), (p, angle) in zip(row.get('text', ()), row.get('placement', ())):
        if s.strip() and angle is not None:
            yield bounds((s, *p, 0., h, angle), row['kind'], pad=.12)


def _frame(row):
    """由显示的格线确定框外缘。避开公差自身的引线、折点和延长线。"""
    coords = row['leaders'][0]
    omit = [(*coords[i:i+2], *coords[i+3:i+5]) for i in range(0, len(coords)-3, 3)]
    skip = [tuple(t*1000 for t in line) for line in omit]
    if 'witness' in row:
        a, b = row['witness']['stroke']
        skip.append((*a, *b))
    pts = []
    for line in _flat_lines(row):
        if not any(min(dist(line,z), dist(line,z[2:]+z[:2])) < .02 for z in skip):
            pts.extend((line[:2], line[2:]))
    if not pts:
        raise ValueError('公差框缺少原生框线')
    xx, yy = zip(*pts)
    return min(xx), min(yy), max(xx), max(yy)


def verify_spacing(proof):
    """允许局部线线相交，禁止尺寸界线穿过框体、箭头合并及引线压字。"""
    from sheet_layout import inside, overlap
    rows = proof['records']
    marks = [z for z in rows if z['kind'] == 5 and z.get('witness')]
    if not marks:
        return 0
    shapes = [(other, list(_flat_lines(other)), list(_labels(other))) for other in rows]
    for row in marks:
        frame = _frame(row)
        lead = tuple(1000*p for i,p in enumerate(row['leaders'][0][-6:]) if i%3 != 2)
        x, y = lead[2:]
        n = hypot(x-lead[0],y-lead[1])
        if n < 3.5:
            raise ValueError('面公差末段不足以独立放置箭头')
        for other, lines, labels in shapes:
            if other is row:
                continue
            if any(overlap(frame,b) or inside(lead,b) for b in labels) or any(inside(q,frame) for q in lines):
                raise ValueError((row['name'], other['name'], '框内穿线或引线压字'))
            if other['kind'] == 4:
                # 允许同一轮廓的细实线重合，不能与尺寸箭头、尺寸线混在一起。
                for a,b,c,d in lines:
                    if (inside((a,b,c,d),(x-1.1,y-1.1,x+1.1,y+1.1)) and
                        abs((c-a)*(x-lead[0])+(d-b)*(y-lead[1])) > .99*n*hypot(c-a,d-b)):
                        raise ValueError((row['name'], other['name'], '箭头与尺寸线没有分开'))
    return len(marks)

def apply_plans(batch, plans):
    """批量执行本件已选定的面公差方案。视图和名称定位原生框，边和端点从实物核实。"""
    if not plans:
        return 0
    api, views = batch.api, batch.b.V
    changed = []
    seen = set()
    batch.read()
    for plan in plans:
        k, name = plan['view'], plan['name']
        require((k,name) not in seen, '同一公差有重复方案')
        seen.add((k,name))
        old, vw = batch.ob[k][name], views[k]
        require(old.GetType == 5 and not old.IsDangling and old.GetAttachedEntityCount3 == 1,
                '面公差原始关联不唯一')
        alt = batch.verify_edge(k, plan['outer']) if 'outer' in plan else None
        new = place(api, batch.m, vw, old, plan['frames'], plan['frame'], plan['tip'], alt)
        if new == old:
            continue
        edge, _, _ = source(vw, new, api['call'])
        require(edge == (old.GetAttachedEntities3[0] if alt is None else alt), '面公差延长线追溯错误')
        pts = new.GetLeaderPointsAtIndex(0)
        _, a, b = shape(vw, edge)
        dx, dy = pts[-3]-pts[-6], pts[-2]-pts[-5]
        u, v = b[0]-a[0], b[1]-a[1]
        require(hypot(dx,dy) > .0035 and abs(dx*u+dy*v) <= .002*hypot(dx,dy)*hypot(u,v),
                '面公差箭头应独立且垂直于投影')
        changed.append((plan, old, new))
    for plan, old, new in changed:
        require(api['remove'](batch.m, old), '旧公差未能移除')
        batch.record('面投影延长线', plan['view'], plan['name'], new.GetName)
        plan['name'] = new.GetName
    if changed:
        batch.read()
    return len(changed)
