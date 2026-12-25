"""单张原生工程图重开校核。仅访问实际挂接对象及视图中的作图中心线。

调用方负责重建和关闭文档。本模块不改图、不刷新、不查所有可见边，
也不把一张图的登记当作另一款零件的加工意图。
"""
from hashlib import sha256
import json
from math import isfinite, tau, hypot
from pathlib import Path
import re
from turret_scan import _Objects, face_bounds


class VerifyError(RuntimeError):
    """缺少关联依据，或本次读回与登记不一致。"""


def _require(ok, message):
    if not ok:
        raise VerifyError(message)


def _key(item):
    return json.dumps(item, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def _number(x, digits=9):
    n = float(x)
    _require(isfinite(n), '出现无效几何数值')
    return round(n, digits) or 0.0


def _mm(coords, count=3, digits=5):
    _require(coords is not None and len(coords) == count, '坐标或包围盒缺失')
    return [_number(x * 1000, digits) for x in coords]


def _model(path):
    path = Path(path).resolve(strict=True)
    _require(path.suffix.lower() == '.sldprt' and path.stat().st_size > 0, '需要原生零件')
    h = sha256()
    with path.open('rb') as f:
        for buf in iter(lambda: f.read(1024 * 1024), b''):
            h.update(buf)
    return path, dict(name=path.name, sha256=h.hexdigest())


def _member(obj, name, call):
    """只在实体不实现该接口时试下一个类型，不能吞掉已识别实体的读取失败。"""
    try:
        prop = getattr(obj, name)
    except AttributeError:
        return None
    except Exception as exc:
        if getattr(exc, 'hresult', None) in (-2147352570, -2147352573):
            return None
        raise
    return call(prop)


def _point(pt):
    return _mm((pt.X, pt.Y, pt.Z))


def _segment(seg, start):
    kind = int(seg.GetType)
    _require(kind in (0, 1), f'不支持的关联草图类型 {kind}')
    a, b = sorted([_point(start), _point(seg.GetEndPoint2)])
    result = ['sketch', kind, bool(seg.ConstructionGeometry), a, b]
    if kind == 1:
        result.extend([_point(seg.GetCenterPoint2), _number(seg.GetRadius * 1000, 5)])
    return result


def _face(face, surface):
    kind = int(surface.Identity)
    # 同一孔的两侧端面、同位置但深度不同的台阶由实体参数和三维范围判别。
    result = ['face', kind, _number(face.GetArea * 1e6, 3), _mm(face_bounds(face), 6, 3)]
    if kind == 4001:
        result.append([_number(x) for x in face.Normal])
    elif kind in (4002, 4003, 4004, 4005):
        params = {4002: 'CylinderParams', 4003: 'ConeParams',
                  4004: 'SphereParams', 4005: 'TorusParams'}[kind]
        result.append([_number(x) for x in getattr(surface, params)])
    else:
        raise VerifyError(f'不能唯一描述的关联曲面类型 {kind}')
    return result


def _adjacent(face, call, objects):
    cached = objects.find(face)
    if cached is None:
        cached = _face(face, call(face.GetSurface))
        objects.put(face, cached)
    return cached


def _edge(edge, cp, call, objects):
    curve = call(edge.GetCurve)
    _require(curve is not None, '边缺少曲线')
    a, b = _mm(cp.StartPoint), _mm(cp.EndPoint)
    from turret_scan import straight_section
    if curve.Identity == 3001 or (curve.Identity==3006 and straight_section(curve,cp,call)):
        _require(a != b, '实体直线边长度为零')
        geo = ['line', *sorted([a, b])]
    elif curve.Identity==3003 and call(curve.IsEllipse):
        params=call(curve.GetEllipseParams)
        _require(params and len(params)>=8,'椭圆缺少主轴或短轴')
        geo=['ellipse',[_number(z,8)for z in params],*sorted([a,b])]
    else:
        circle = curve.CircleParams
        _require(circle and len(circle) == 7, f'未识别的关联曲线类型 {curve.Identity}')
        sweep = abs(cp.UMaxValue - cp.UMinValue)
        axis = [_number(x) for x in circle[3:6]]
        _require(any(axis) and circle[-1] > 0 and sweep > 0, '无效圆弧')
        if next(v for v in axis if v) < 0:
            axis = [-x if x else 0.0 for x in axis]
            a, b = b, a
        geo = ['circle', _mm(circle[:3]), axis, _number(circle[-1] * 1000, 5), _number(sweep)]
        if abs(sweep - tau) > 1e-7:
            geo.extend([a, b])
    faces = [_adjacent(f, call, objects) for f in (call(edge.GetTwoAdjacentFaces2) or ())
             if f is not None]
    return ['edge', geo, sorted(faces, key=_key)]


def _target(entity, call, links, objects):
    _require(entity is not None, '关联实体为空')
    cached = objects.find(entity)
    if cached is not None:
        return cached
    cp = _member(entity, 'GetCurveParams3', call)
    if cp is not None:
        result = _edge(entity, cp, call, objects)
        objects.put(entity, result)
        return result
    start = _member(entity, 'GetStartPoint2', call)
    if start is not None:
        return _segment(entity, start)
    ann = _member(entity, 'GetAnnotation', call)
    if ann is not None:
        _require(ann.GetType == 4 and not ann.IsDangling, '关联尺寸缺失或悬空')
        links.append(ann)
        return ['dimension', ann.GetName]
    point = _member(entity, 'GetPoint', call)
    if point is not None:
        return ['vertex', _mm(point)]
    surface = _member(entity, 'GetSurface', call)
    if surface is not None:
        result = _face(entity, surface)
        objects.put(entity, result)
        return result
    if _member(entity, 'X', call) is not None:
        return ['sketch_point', _point(entity)]
    raise VerifyError('未知挂接实体，无法核对其真实几何')


def _linear_axis(dd,span=None,anchor=None,lines=None):
    """重开后 11/12 可能变成 2。按纸面实测跨距和尺寸所在直线识别，尾线顺序无关。"""
    if lines is None:
        if not dd:return 'unknown'
        lines=[]
        for i in range(dd.GetLineCount):
            row=dd.GetLineAtIndex3(i)
            lines.append(([x*1000 for x in row[4:6]],[x*1000 for x in row[7:9]]))
    choices=[]
    for (x,y),(u,v) in lines:
        dx,dy=u-x,v-y
        length=hypot(dx,dy)
        if length<.01:continue
        axis=('h' if abs(dy)<.0015 else 'v' if abs(dx)<.0015 else 'oblique')
        match=span is not None and abs(length-abs(span))<.005
        aligned=anchor is not None and abs((anchor[0]-x)*dy-(anchor[1]-y)*dx)<.015*length
        choices.append((match,aligned,axis))
    if choices:
        rank=max(p[:2] for p in choices)
        axes={p[2] for p in choices if p[:2]==rank}
        if len(axes)==1:return next(iter(axes))
        if rank[0] and axes=={'h','v'}:
            # A witness can be exactly as long as the dimension. Only the
            # dimension touches a perpendicular witness at BOTH endpoints.
            closed=set()
            for a,b in lines:
                if abs(hypot(a[0]-b[0],a[1]-b[1])-abs(span))>=.005:continue
                axis=0 if abs(a[1]-b[1])<.0015 else 1
                j=1-axis
                if abs(a[j]-b[j])>.0015:continue
                def meets(p):
                    return any(abs(u[axis]-v[axis])<.0015 and abs(p[axis]-u[axis])<.003
                               and abs(u[j]-v[j])>.01 and min(u[j],v[j])-.003<=p[j]<=max(u[j],v[j])+.003
                               for u,v in lines)
                if meets(a) and meets(b):closed.add('hv'[axis])
            if len(closed)==1:return next(iter(closed))
    return 'unknown'


def _dimension(di, dd, *, scale=None, anchor=None, lines=None):
    dm = di.GetDimension2(0)
    _require(dm is not None and not di.GetOverride, '尺寸未量取或使用了覆盖值')
    typ, hole = int(di.Type2), bool(di.IsHoleCallout)
    tol = dm.Tolerance
    tc = int(tol.Type)
    result = dict(type=typ, hole=hole, value=_number(dm.SystemValue),
                  precision=di.GetPrimaryPrecision2, par=bool(di.ShowParenthesis),
                  arc=[dm.GetArcEndCondition(1), dm.GetArcEndCondition(2)],
                  fields=[di.GetText(j) or '' for j in range(1, 9 if hole else 5)],
                  tolerance=dict(type=tc))
    if typ in (2, 11, 12) and not hole:
        span=None if scale is None else scale*1000*result['value']
        result.update(type=2, axis={11: 'h', 12: 'v'}.get(typ) or _linear_axis(dd,span,anchor,lines))
    if typ in (2, 3, 6, 11, 12):
        result['side'] = di.ArrowSide
    if typ == 5:
        result['diametric'] = bool(di.Diametric)
    if typ == 6:
        result['solid'] = bool(di.SolidLeader)
    if tc >= 2:
        result['tolerance'].update(low=_number(tol.GetMinValue), high=_number(tol.GetMaxValue))
        if tc in (7, 8, 9):
            from size_limits import read_fit
            result['tolerance']['fit'] = list(read_fit(tol))
        if tc in (2, 4, 8):
            result['tolerance']['follow'] = bool(tol.GetFontUseDimension)
    if hole:
        fields = ''.join(result['fields'][4:]).lower()
        required = set(re.findall(r'<(hw-[^<>]+)>', fields))
        # With an opposing drill already through, a pipe tap can have only
        # its Rc designation. SW 2021 can raise RPC_E_SERVERFAULT when
        # enumerating an empty list. Both fields must agree on this case.
        label = ''.join(result['fields'][:4]).strip().lower()
        bare_pipe = (not required and fields.strip() == label
                     and re.fullmatch(r'(?:\d+-)?rc\s*\d+(?:/\d+)?', label))
        raw = () if bare_pipe else (di.GetHoleCalloutVariables or ())
        _require(not isinstance(raw, int), '孔向导变量列表无效')
        variables = sorted([v.VariableName, int(v.VariableType)] for v in raw)
        _require(required <= {name.lower() for name, _ in variables}, '孔向导表达缺少对应变量')
        result.update(variables=variables, lower=di.GetLowerText or '', linked=di.GetLinkedText or '')
    return result


def _annotation(a, name, view, sheet, call, links, objects, scale=None):
    kind = int(a.GetType)
    _require(not a.IsDangling, '标注悬空')
    _require(kind in (1, 2, 4, 5, 6, 7, 13, 15), f'未支持标注类型 {kind}')
    entities = a.GetAttachedEntities3 or ()
    _require(len(entities) == a.GetAttachedEntityCount3, '附着数量与实体读回不一致')
    targets = sorted((_target(e, call, links, objects) for e in entities), key=_key)
    row = dict(view=view, name=name, kind=kind, targets=targets)
    if kind in (1, 13, 15):
        # 原生中心符号、中心线及装饰螺纹线的名称可以重复。
        return row
    row['position'] = _mm(a.GetPosition[:2], 2, 3)
    obj = a.GetSpecificAnnotation if kind in (4, 6, 7) else None
    if kind in (2, 5, 6, 7):
        count = a.GetLeaderCount
        if count:
            row['style'] = a.GetLeaderStyle
            row['tips'] = sorted(_mm(a.GetLeaderPointsAtIndex(i)[-3:-1], 2, 3)
                                 for i in range(count))
    if kind in (2, 4, 5) or (not sheet and (kind != 6 or row.get('tips'))):
        _require(targets, '缺少对应的已挂接对象')
    if kind == 6:
        row.update(text=obj.GetText, linked=obj.PropertyLinkedText)
        return row
    dd = call(a.GetDisplayData)
    row['text'] = [] if not dd else [[dd.GetTextAtIndex(i),
                                     _number(dd.GetTextHeightAtIndex(i) * 1000, 3)]
                                    for i in range(dd.GetTextCount)]
    if kind in (2, 4, 5):
        _require(row['text'], '未能读回尺寸、基准或公差框的显示内容')
    if kind == 4:
        row['dimension'] = _dimension(obj, dd, scale=scale, anchor=row['position'])
    elif kind == 7:
        from surface_process import capture, verify_display
        row['process'] = capture(obj)
        verify_display(row['process'],[text for text,_ in row['text']])
        row['symbol'] = row['process'].pop('symbol')
    return row


def _view(v, model, call):
    doc = v.ReferencedDocument
    _require(doc is not None and Path(doc.GetPathName).resolve(strict=True) == model,
             '视图没有引用本次指定的零件')
    matrix = v.ModelToViewTransform.ArrayData
    _require(len(matrix) >= 13 and matrix[12] > 0, '缺少有效视图变换')
    sketch = call(v.GetSketch)
    lines = []
    if sketch is not None:
        for seg in sketch.GetSketchSegments or ():
            if seg.ConstructionGeometry:
                lines.append(_segment(seg, seg.GetStartPoint2))
    return dict(type=int(v.Type), config=v.ReferencedConfiguration,
                transform=[_number(x, 8) for x in matrix[:13]],
                sketch=sorted(lines, key=_key))


def snapshot(m, model_path, call):
    """由已打开的工作副本或重开件读回。call 使用 runner.call，结果可直接存 JSON。"""
    where = '工程图'
    try:
        path, model = _model(model_path)
        sheet = m.GetCurrentSheet
        _require(list(m.GetSheetNames) == [sheet.GetName], '需要激活唯一一张工程图')
        metadata = dict(name=sheet.GetName, properties=[_number(x) for x in sheet.GetProperties2])
        views, records, auxiliary = {}, [], []
        view = m.GetFirstView
        on_sheet = True
        while view is not None:
            name = '' if on_sheet else view.GetName2
            where = name or '图纸格式'
            if not on_sheet:
                _require(name and name not in views, '实际视图缺名或重名')
                views[name] = _view(view, path, call)
            # 同一轮同一视图的多条尺寸常共用一条边或一个面。代理身份只在这里复用。
            objects = _Objects()
            dimensions, links, seen = {}, [], set()
            for ann in view.GetAnnotations or ():
                label = ann.GetName
                where = f'{name or "图纸格式"}/{label}'
                row = _annotation(ann, label, name, on_sheet, call, links, objects,
                                  None if on_sheet else views[name]['transform'][12])
                if row['kind'] == 4:
                    dimensions[row['name']] = ann
                if not on_sheet and row['kind'] in (2, 4, 5, 6, 7) and row['targets']:
                    _require(row['name'] and row['name'] not in seen, '已挂接标注重名')
                    seen.add(row['name'])
                    records.append(row)
                else:
                    auxiliary.append(row)
            for linked in links:
                where = f'{name}/{linked.GetName}'
                _require(dimensions.get(linked.GetName) == linked, '指向其他视图或缺失的尺寸')
            view, on_sheet = view.GetNextView, False
        _require(views and records, '未找到实际视图和可验证的关联标注')
        result = dict(version=1, model=model, sheet=metadata, views=views,
                      records=sorted(records, key=lambda x: (x['view'], x['name'])),
                      auxiliary=sorted(auxiliary, key=_key))
        _key(result)
        return result
    except Exception as exc:
        raise VerifyError(f'{where} 关联签名读取失败，{exc}') from exc


def compare(reference, result):
    """忽略 COM 枚举顺序，返回确认的实际挂接项数。任一失配立即给出所在标注。"""
    def indexed(data):
        _require(isinstance(data, dict) and data.get('version') == 1
                 and all(data.get(k) for k in ('model', 'sheet', 'views', 'records'))
                 and isinstance(data.get('auxiliary'), list), '缺少完整的本件关联登记')
        by_name = {}
        for row in data['records']:
            pair = row['view'], row['name']
            _require(pair not in by_name and pair[0] in data['views'] and row.get('targets'),
                     f'{pair} 关联不唯一或缺少目标')
            by_name[pair] = row
        return by_name

    try:
        old, new = indexed(reference), indexed(result)
        for k in ('model', 'sheet'):
            _require(_key(reference[k]) == _key(result[k]), f'{k} 模型或图幅已改变')
        for view in sorted(set(reference['views']) | set(result['views'])):
            _require(_key(reference['views'].get(view)) == _key(result['views'].get(view)),
                     f'{view} 视图、投影、配置或中心线草图已改变')
        for pair in sorted(old.keys() | new.keys()):
            where = '/'.join(pair)
            _require(pair in old and pair in new, f'{where} 未找到一一对应的标注')
            for field in sorted(old[pair].keys() | new[pair].keys()):
                _require(_key(old[pair].get(field)) == _key(new[pair].get(field)),
                         f'{where} 的 {field} 已改变')
        _require(_key(reference['auxiliary']) == _key(result['auxiliary']),
                 '中心符号、装饰螺纹、图框或其他辅助标注已改变')
        return len(old)
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise VerifyError(f'无效的关联记录，{exc}') from exc
