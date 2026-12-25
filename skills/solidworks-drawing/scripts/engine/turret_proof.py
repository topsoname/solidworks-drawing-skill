"""单页多视图的原生挂接凭证。只读 SW 已打开的文件，重建和双目录试开由调用方完成。

仅访问注解、作图草图和已挂接的几何，保留实际模型深度和邻接面。
一次 take 内的代理索引按视图隔离，换目录或重建后不会继续使用。
"""
from collections import Counter
from hashlib import sha256
from math import tau
from pathlib import Path
import re
from types import SimpleNamespace

from turret_scan import _Objects, face_bounds
from turret_verify import (VerifyError, _dimension, _face, _key, _member, _mm,
                           _model, _number, _require)


VERSION = 2
PRIMARY = (2, 4, 5, 6, 7, 8)
AUX = (1, 13, 15)


class ProofError(VerifyError):
    """所有读回失败原因可从异常的 reasons 获取，异常正文只显示前几项。"""
    def __init__(self, reasons):
        self.reasons = list(reasons)
        super().__init__(f'工程图核验有 {len(self.reasons)} 项不符合要求，' +
                         '；'.join(self.reasons[:8]))


def _rotation(angle):
    # 同一文字方向在保存前后有时分别读到 0 和一整圈。只规范周期，不放宽几何比较。
    value = angle % tau
    return 0.0 if min(value, tau-value) < 1.e-7 else _number(value, 7)


def _numbers(items, digits=9):
    return [_number(v, digits) for v in items]


def _point(p, call):
    if isinstance(p, (list, tuple)):
        return _mm(p)
    xyz = _member(p, 'ArrayData', call)
    return _mm(xyz if xyz is not None else (p.X, p.Y, p.Z))


def _method(obj, name):
    # 多参数方法不能当作无参数的 COM 属性调用。
    return _member(obj, name, lambda x: x)


def _segment(s, start, call):
    kind = int(s.GetType)
    a, b = _point(start, call), _point(call(s.GetEndPoint2), call)
    result = ['sketch', kind, bool(s.ConstructionGeometry), *sorted([a, b])]
    if kind == 0:
        _require(a != b, '零长度草图直线')
    elif kind == 1:
        result.extend([_point(call(s.GetCenterPoint2), call), _number(s.GetRadius * 1000, 5)])
        if a != b:
            result.extend([a, _member(s, 'GetRotationDir', call)])
    elif kind == 2:
        result.extend(_point(call(getattr(s, method)), call) for method in
                      ('GetCenterPoint2', 'GetMajorPoint2', 'GetMinorPoint2'))
    else:
        raise VerifyError(f'草图类型 {kind} 不能由两个端点唯一确认')
    return result


def _surface(face, surface, call):
    kind = int(surface.Identity)
    if kind in (4001, 4002, 4003, 4004, 4005):
        return _face(face, surface)
    # 非解析面不能仅凭面积及包围盒认定。使用模型坐标中的位置、法向和裁剪边界。
    bounds = _member(face, 'GetUVBounds', call)
    evaluate = _method(surface, 'Evaluate')
    _require(bounds and len(bounds) == 4 and evaluate is not None,
             f'曲面 {kind} 缺少 GetUVBounds 或 Evaluate，不能确认真实表面')
    u0, u1, v0, v1 = bounds
    _require(u0 < u1 and v0 < v1, f'曲面 {kind} 的参数范围无效')
    grid = []
    for f in (.2, .5, .8):
        for g in (.2, .5, .8):
            vals = evaluate(u0 + (u1-u0)*f, v0 + (v1-v0)*g, 0, 0)
            _require(vals is not None and len(vals) >= 6 and any(vals[3:6]),
                     f'曲面 {kind} 在归一化参数 ({f},{g}) 没有有效位置和法向')
            grid.append([_mm(vals[:3]), _numbers(vals[3:6], 8)])
    boundary = []
    for edge in _member(face, 'GetEdges', call) or ():
        cp = _curve_params(edge, call)
        _require(cp is not None, f'曲面 {kind} 的边界缺少曲线参数')
        boundary.append(_curve(call(edge.GetCurve), cp, call,edge))
    return ['face', kind, _number(face.GetArea * 1e6, 3), _mm(face_bounds(face), 6, 3),
            _numbers(bounds), grid, sorted(boundary, key=_key),
            _member(face, 'FaceInSurfaceSense', call)]


def _curve_params(edge, call):
    cp = _member(edge, 'GetCurveParams3', call)
    if cp is not None:
        return cp
    old = _member(edge, 'GetCurveParams2', call)
    if old is not None:
        _require(len(old) >= 8, '剖切边 GetCurveParams2 没有完整端点和参数区间')
        return SimpleNamespace(StartPoint=old[:3], EndPoint=old[3:6],
                               UMinValue=old[6], UMaxValue=old[7])
    return None


def _curve(curve, cp, call,edge=None):
    _require(curve is not None, '边没有可读取的曲线')
    a, b = _point(cp.StartPoint, call), _point(cp.EndPoint, call)
    kind = int(curve.Identity)
    from turret_scan import straight_section
    if kind == 3001 or (kind==3006 and straight_section(curve,cp,call)):
        _require(a != b, '实体直线边长度为零')
        return ['line', *sorted([a, b])]
    if kind == 3003:
        params = _member(curve, 'GetEllipseParams', call)
        _require(params and len(params) >= 8, '剖切椭圆缺少主轴或短轴')
        return ['ellipse', _numbers(params), a, b, _number(cp.UMinValue), _number(cp.UMaxValue)]
    params = _member(curve, 'CircleParams', call)
    if params:
        _require(len(params) == 7 and params[-1] > 0, '孔口或圆弧参数无效')
        axis = _numbers(params[3:6])
        _require(any(axis), '圆弧法向为空')
        if next(v for v in axis if v) < 0:
            axis = [-x if x else 0. for x in axis]
            a, b = b, a
        sweep = abs(cp.UMaxValue - cp.UMinValue)
        _require(sweep > 0, '圆弧角度无效')
        result = ['circle', _mm(params[:3]), axis, _number(params[-1] * 1000, 5), _number(sweep)]
        if edge is not None and abs(sweep - tau*.5) < 1.e-5:
            from trimmed_arc import middle,positive
            mid=middle(edge,params,call(cp.StartPoint),call(cp.EndPoint),sweep)
            _require(mid is not None,'不能唯一确认所附着的半圆方向')
            if not positive(result[1],axis,a,_mm(mid)):a,b=b,a
        if abs(sweep - tau) > 1.e-7:
            result.extend([a, b])
        return result
    evaluate = _method(curve, 'Evaluate2')
    _require(evaluate is not None and cp.UMinValue < cp.UMaxValue,
             f'曲线 {kind} 缺少有效参数或 Evaluate2，无法辨认关联边')
    points = []
    from turret_scan import curve_interval
    lo,hi=curve_interval(curve,cp,call) if kind==3004 else (cp.UMinValue,cp.UMaxValue)
    for i in range(9):
        coords = evaluate(lo + (hi-lo) * i / 8., 0)
        _require(coords and len(coords) >= 3, f'曲线 {kind} 未返回求值点 {i}')
        points.append(_mm(coords[:3]))
    _require(len(set(map(tuple, points))) >= 3, f'曲线 {kind} 无有效采样范围')
    return ['curve', kind, *sorted([a, b]), min(points, points[::-1])]


class _Geometry:
    def __init__(self, view, call):
        self.view, self.call = view, call
        self.objects, self.links = _Objects(), []

    def face(self, f):
        row = self.objects.find(f)
        if row is None:
            row = _surface(f, self.call(f.GetSurface), self.call)
            self.objects.put(f, row)
        return row

    def target(self, obj, depth=0):
        _require(obj is not None, '实体返回 NULL，可能悬空或不受当前 SW 接口支持')
        _require(depth < 3, '实体包装对象循环引用')
        saved = self.objects.find(obj)
        if saved is not None:
            return saved
        call = self.call
        cp = _curve_params(obj, call)
        if cp is not None:
            geo = _curve(call(obj.GetCurve), cp, call,obj)
            try:
                adj = call(obj.GetTwoAdjacentFaces2)
            except AttributeError:
                adj = call(obj.GetTwoAdjacentFaces)
            faces = [self.face(f) for f in (adj or ()) if f is not None]
            result = ['edge', geo, sorted(faces, key=_key)]
        elif (start := _member(obj, 'GetStartPoint2', call)) is not None:
            result = _segment(obj, start, call)
        elif (ann := _member(obj, 'GetAnnotation', call)) is not None:
            kind = int(ann.GetType)
            _require(kind in PRIMARY + AUX and not ann.IsDangling, '指向无效的标注或已悬空尺寸')
            self.links.append(ann)
            return ['dimension', ann.GetName] if kind == 4 else ['annotation', kind, ann.GetName]
        elif (vertex := _member(obj, 'GetPoint', call)) is not None:
            result = ['vertex', _point(vertex, call)]
        elif (surface := _member(obj, 'GetSurface', call)) is not None:
            result = _surface(obj, surface, call)
        elif _member(obj, 'X', call) is not None:
            result = ['sketch_point', _point(obj, call)]
            # A view sketch point can denote a native model-edge midpoint.
            # Retain the defining edge, including both faces and real depth.
            links = [r for r in (_member(obj, 'GetRelations', call) or ())
                     if not r.Suppressed]
            if len(links)==1 and links[0].GetRelationType==12:
                from association_guard import midpoint_edge
                edges=[e for e in (links[0].GetDefinitionEntities2 or ())
                       if hasattr(e,'GetCurveParams3')]
                if len(edges)==1:
                    result.append(self.target(midpoint_edge(obj),depth+1))
        elif (start := _member(obj, 'GetStartPoint', call)) is not None:
            # 轮廓边不具有普通拓扑边的参数接口，须确认所属视图、支承面和实际曲线。
            silhouette_view = _member(obj, 'GetView', call)
            _require(silhouette_view is not None and silhouette_view.GetName2 == self.view,
                     '轮廓边不属于当前视图')
            a, b = _point(start, call), _point(call(obj.GetEndPoint), call)
            curve = call(obj.GetCurve)
            _require(curve is not None, '轮廓边缺少几何')
            face = call(obj.GetFace)
            _require(face is not None, '轮廓边缺少支承面')
            params = _member(curve, 'CircleParams', call)
            if int(curve.Identity) == 3003:
                params = _member(curve, 'GetEllipseParams', call)
            _require((int(curve.Identity) == 3001 and a != b) or params,
                     f'轮廓曲线 {curve.Identity} 缺少足够参数')
            result = ['silhouette', int(curve.Identity), a, b, _numbers(params or ()), self.face(face)]
        elif (axis := _member(obj, 'GetRefAxisParams', call)) is not None:
            result = ['axis', _mm(axis, 6)]
        elif (ref := _member(obj, 'GetRefPoint', call)) is not None:
            result = ['ref_point', _point(ref, call)]
        elif (specific := _member(obj, 'GetSpecificFeature2', call)) is not None:
            return ['feature', obj.Name, obj.GetTypeName2, self.target(specific, depth + 1)]
        else:
            raise VerifyError('无法辨认实体的曲线、草图、点、面、尺寸或基准接口')
        self.objects.put(obj, result)
        return result


def _deleted_centers(ann, raw, call):
    """中心符号集合可能保留已删除成员的空槽。只有原生删除标志能够证明这一点。"""
    missing = [i for i, obj in enumerate(raw) if obj is None]
    if not missing or ann.GetType != 13:
        return None
    mark = _member(ann, 'GetSpecificAnnotation', call)
    _require(mark is not None and _member(mark, 'IsGrouped', call)
             and _member(mark, 'GroupCount', call) == len(raw),
             f'中心符号空槽 {missing} 缺少对应的原生组及总数')
    _require(_member(mark, 'HasDetachCenterMark', call) in (False, 0),
             '中心符号组存在脱离项或未能证实组关联')
    types = _member(ann, 'GetAttachedEntityTypes', call)
    if types is not None:
        _require(len(types) == len(raw) and [i for i, t in enumerate(types) if t == 0] == missing,
                 '中心符号组的空附着类型与空槽不相符')
    deleted, active = [], []
    for i in range(len(raw)):
        state = mark.IsDeleted(i)
        _require(state is not None, f'中心符号槽 {i} 删除状态不明')
        if state:
            deleted.append(i)
        else:
            _require(mark.IsDetached(i) in (False, 0), f'中心符号槽 {i} 已脱离或状态不明')
            active.append([i, _point(mark.GetPosition(i), call)])
    _require(missing == deleted and active, f'中心符号空槽 {missing} 与已删除项 {deleted} 不一致')
    return dict(group_count=len(raw), deleted=deleted, active=active)


def _targets(ann, geometry, evidence=None):
    raw = ann.GetAttachedEntities3 or ()
    _require(len(raw) == ann.GetAttachedEntityCount3, '挂接实体数量与声称数量不同')
    centers = _deleted_centers(ann, raw, geometry.call)
    result = []
    for index, entity in enumerate(raw):
        if centers and index in centers['deleted']:
            continue
        try:
            result.append(geometry.target(entity))
        except Exception as exc:
            desc = [f'挂接对象 {index + 1}/{len(raw)}']
            for obj, member in ((ann, 'GetAttachedEntityTypes'), (entity, 'GetTypeName2'),
                                (entity, 'GetType'), (entity, 'GetName')):
                try:
                    value = _member(obj, member, geometry.call)
                    if value is not None:
                        desc.append(f'{member}={str(value)[:90]}')
                except Exception:
                    continue  # 只补充诊断，原始异常始终保留。
            raise VerifyError(' '.join(desc) + f'，{exc}') from exc
    if centers is not None:
        _require(evidence is not None and len(result) == len(centers['active']),
                 '缺少中心符号组实际槽位记录')
        for slot, target in zip(centers['active'], result):
            _require(target[0] in ('edge', 'sketch', 'silhouette'),
                     f'中心符号槽 {slot[0]} 未关联实体边或草图')
            slot.append(sha256(_key(target).encode('utf8')).hexdigest())
        evidence['center_set'] = centers
    return result


def _display(ann, row, call):
    data = call(ann.GetDisplayData)
    row['text'] = []
    if not data:
        _require(row['kind'] == 7, '无法读回显示数据')
        return None
    texts = []
    position = _method(data, 'GetTextPositionAtIndex')
    angle = _method(data, 'GetTextAngleAtIndex')
    for i in range(data.GetTextCount):
        text = [data.GetTextAtIndex(i), _number(data.GetTextHeightAtIndex(i)*1000, 3)]
        row['text'].append(text)
        if position is not None:
            xy = _mm(position(i)[:2], 2, 3)
            texts.append([xy, _rotation(angle(i)) if angle is not None else None])
    if texts:
        row['placement'] = texts
    _require(row['text'] or row['kind'] == 7, '缺少尺寸、基准或公差框的实际显示内容')
    lines = []
    for j in range(_member(data, 'GetLineCount', call) or 0):
        line = data.GetLineAtIndex3(j)
        _require(line and len(line) >= 9, f'第 {j + 1} 条显示线缺少坐标')
        lines.append(sorted([_mm(line[4:6], 2, 3), _mm(line[7:9], 2, 3)]))
    if lines:
        row['lines'] = sorted(lines)
    return data


def _annotation(ann, name, geom):
    call, kind = geom.call, int(ann.GetType)
    _require(not ann.IsDangling, '存在悬空标注')
    _require(kind in PRIMARY + AUX, f'标注原生类型 {kind} 未支持，须单独确定校验规则')
    row = dict(view=geom.view, kind=kind, name=name)
    attached = _targets(ann, geom, row)
    row['targets'] = sorted(attached, key=_key)
    if kind == 5 and len(attached) == 1 and attached[0][0] == 'sketch':
        from turret_witness import evidence
        row['witness'] = evidence(geom.owner, ann, geom)
    visible = _member(ann, 'Visible', call)
    if visible is not None:
        row['visible'] = int(visible)
    if kind in (13,15):
        from turret_sw_centers import capture
        row['native_center'] = capture(ann, call)
    if kind in AUX:
        return row
    if kind == 5:
        from geometric_frames import capture
        gt = _member(ann, 'GetSpecificAnnotation', call)
        if gt is not None:
            row['frames'] = capture(gt,call)
        elif hasattr(ann,'_oleobj_'):
            _require(False,'无法读取原生几何公差内容')
        # 在读位置和箭头前生成本轮格线。SW 按实际字形刷新公差框宽度，
        # 此前的 GetPosition 和引线起点可能仍对应上一次显示比例。
        frame_data = _member(ann, 'GetDisplayData', call)
        if frame_data is not None:
            _member(frame_data, 'GetLineCount', call)
    row['position'] = _mm(ann.GetPosition[:2], 2, 3)
    if kind != 4:
        leaders = []
        for index in range(ann.GetLeaderCount):
            coords = ann.GetLeaderPointsAtIndex(index)
            _require(coords and len(coords) >= 3, f'引线 {index + 1} 缺少落点')
            leaders.append(_numbers(coords, 8))
        if leaders:
            row['style'] = ann.GetLeaderStyle
            row['leaders'] = sorted(leaders)
            row['tips'] = sorted(_mm(coords[-3:-1], 2, 3) for coords in leaders)
    if kind in (2, 4, 5) or (geom.view and (kind != 6 or row.get('leaders'))):
        _require(attached, '缺少关联对象')
    if kind == 6 or (_member(ann, 'GetTextFormatCount', call) or 0) > 0:
        fmt = _method(ann, 'GetTextFormat')
        font = fmt(0) if fmt is not None else None
        if font is not None:
            row['font'] = [font.TypeFaceName, _number(font.CharHeight * 1000, 4),
                           _number(font.WidthFactor, 6), _member(font, 'Bold', call),
                           _member(font, 'Italic', call)]
    if kind == 6:
        note = ann.GetSpecificAnnotation
        row.update(text=note.GetText, linked=note.PropertyLinkedText)
        _require('#REF!' not in (row['text'] or '').upper(), '图签或注释存在失效的属性链接')
        return row
    data = _display(ann, row, call)
    if kind == 8:
        from native_weld import capture
        row['weld']=capture(ann,call,ink=[t for t,h in row['text']])
    if kind == 4:
        di = ann.GetSpecificAnnotation
        if 24 in (_member(ann, 'GetAttachedEntityTypes', call) or ()):
            row['center_reference'] = True
        elif di.Type2==6 and len(attached)==1 and list(attached[0][:3])==['sketch',1,True]:
            curve=ann.GetAttachedEntities3[0]
            row['pitch_constraints']=sorted(r.GetRelationType for r in curve.GetRelations or ())
        dim = _dimension(di, data, scale=getattr(geom,'scale',None),
                         anchor=row['position'], lines=row.get('lines'))
        if dim['type']==3 and data is not None and getattr(data,'GetArcCount',0):
            from turret_polar import native_sector,carried_by_edges
            pair=(getattr(geom,'matrix',None) and len(attached)==2 and
                  all(t[0]=='edge' and t[1][0]=='line' for t in attached))
            actual=native_sector(data,di.GetDimension2(0).SystemValue,row['position'],with_tips=bool(pair))
            if pair:
                _require(carried_by_edges(actual,attached,geom.matrix),
                         '角度箭尖与当前视图的两条实测边或延长线不对应')
            if actual:
                row['sector']=dict(center=_numbers(actual['c'],4),radius=_number(actual['r'],4),
                                   start=_rotation(actual['start']),span=_number(actual['span'],7))
        if dim['type'] == 10:
            # 倒角显示尺寸含两个独立的量取值，0 号常为角度，不能据显示 C 值推断长度。
            secondary = di.GetDimension2(1)
            _require(secondary is not None, '倒角缺少第二个实际量取尺寸')
            tolerance = secondary.Tolerance
            tc = int(tolerance.Type)
            values = dict(type=tc)
            if tc >= 2:
                values.update(low=_number(tolerance.GetMinValue), high=_number(tolerance.GetMaxValue))
                if tc in (7, 8, 9):
                    from size_limits import read_fit
                    values['fit'] = list(read_fit(tolerance))
                if tc in (2, 4, 8):
                    values['follow'] = bool(tolerance.GetFontUseDimension)
            dim['secondary'] = dict(value=_number(secondary.SystemValue), tolerance=values)
        # 弧端条件必须跟着对应的量取对象，不能因 COM 返回顺序变化而对调。
        if len(attached) == 2:
            dim['arc'] = [condition for _, condition in sorted(
                zip(attached, dim['arc']), key=lambda item: _key(item[0]))]
        witness = _member(di, 'WitnessVisibility', call)
        if witness is not None:
            dim['witness'] = int(witness)
        row['dimension'] = dim
    elif kind == 7:
        symbol = ann.GetSpecificAnnotation
        from surface_process import capture, verify_display
        row['process'] = capture(symbol)
        verify_display(row['process'],[text for text,_ in row['text']])
        row['symbol'] = row['process'].pop('symbol')
        angle = _member(symbol,'GetAngle',call)
        if angle is not None:
            row['angle'] = _rotation(angle)
    return row


def _circle_count(view):
    count = _method(view, 'GetDetailCircleCount2')
    if count is None:
        return None
    if not callable(count):
        return int(count)
    if hasattr(view, '_oleobj_'):
        # SW 2021 要求传入一个 I4 byref 来接收数组长度，返回值才是局部圆数量。
        from win32com.client import VARIANT
        from pythoncom import VT_BYREF, VT_I4
        return int(count(VARIANT(VT_BYREF | VT_I4, 0)))
    return int(count())


def _circle_identity(item, call):
    owner = _member(item, 'GetView', call)
    return dict(name=_member(item, 'GetName', call) or '',
                label=_member(item, 'GetLabel', call) or '',
                owner=owner.GetName2 if owner is not None else '')


def _details(view, call, metadata=None):
    count = _circle_count(view)
    raw = _member(view, 'GetDetailCircles', call) or ()
    data, empty = [], 0
    for item in raw:
        row = _circle_identity(item, call)
        child = _member(item, 'GetDetailView', call)
        row.update(child=child.GetName2 if child is not None else '',
                   style=_member(item, 'GetStyle', call), display=_member(item, 'GetDisplay', call))
        for field in ('GetLeaderInfo', 'GetArrowInfo'):
            info = _member(item, field, call)
            if info:
                row[field] = _numbers(info, 8)
        if not row['child']:
            row['profile_count'] = _member(item, 'GetProfileItemsCount', call)
            # SW 2021 的裁剪轮廓也占一个 DetailCircle，Display=2。
            # 必须有真实的封闭轮廓与活动裁剪状态，且没有索引字母或放大视图。
            if (metadata is not None and _member(view, 'IsCropped', call)
                    and not row['label'] and row['display']==2 and row['profile_count']
                    and row.get('owner') in ('',view.GetName2) and not row.get('GetLeaderInfo')):
                profile=[]
                for edge in _member(item,'GetProfileItems',call) or ():
                    profile.append(_segment(edge,call(edge.GetStartPoint2),call))
                _require(len(profile)==row['profile_count'],'视图裁剪线数与实际轮廓不符')
                _require('crop' not in metadata,'视图存在重复的局部裁剪轮廓')
                metadata['crop']=dict(profile=sorted(profile,key=_key),name=row['name'])
                continue
            # 数组中的空槽不是活动索引，必须同时得到原生总数和无图形/标识的证据。
            if not any(row.get(k) for k in ('name', 'label', 'GetLeaderInfo', 'GetArrowInfo',
                                             'profile_count')) and count is not None:
                empty += 1
                continue
            row['evidence'] = 'require_reverse_link'
        data.append(row)
    if count is not None:
        crop=int(metadata is not None and 'crop' in metadata)
        local = sum(not d['owner'] or d['owner'] == view.GetName2 for d in data)
        _require(count in (local+crop, len(data)+crop), f'原生局部圆计数 {count} 与有效索引 {len(data)} 不一致')
        if metadata is not None:
            metadata['detail_count'] = count
            if empty:
                metadata['empty_detail_slots'] = empty
    return sorted(data, key=_key)


def _view(view, path, call):
    doc = view.ReferencedDocument
    _require(doc is not None and Path(doc.GetPathName).resolve(strict=True) == path,
             '实际引用不是本目录指定的零件')
    matrix = view.ModelToViewTransform.ArrayData
    _require(len(matrix) >= 13 and matrix[12] > 0, '投影或比例无效')
    parent = _member(view, 'GetBaseView', call)
    data = dict(type=int(view.Type), config=view.ReferencedConfiguration,
                parent=parent.GetName2 if parent is not None else '',
                transform=_numbers(matrix[:13], 8), sketch=[])
    data['details'] = _details(view, call, data)
    if data['type'] == 3:
        inverse = _member(view, 'GetDetail', call)
        if inverse is not None:
            data['detail_source'] = _circle_identity(inverse, call)
    section = _member(view, 'GetSectionLineInfo2', call)
    if section:
        data['section_lines'] = _numbers(section, 8)
    sketch = call(view.GetSketch)
    if sketch is not None:
        for seg in sketch.GetSketchSegments or ():
            if seg.ConstructionGeometry:
                data['sketch'].append(_segment(seg, call(seg.GetStartPoint2), call))
        data['sketch'].sort(key=_key)
    return data


def _hierarchy(views):
    def matches(a, b):
        return bool(a.get('name') and a['name'] == b.get('name')
                    and a.get('label') == b.get('label'))

    for parent, view in views.items():
        for detail in view['details']:
            owner = detail.get('owner') or parent
            if owner != parent:
                candidates = [x for x in views.get(owner, {}).get('details', ())
                              if matches(detail, x) and x.get('child')
                              and (not detail['child'] or x['child'] == detail['child'])
                              and (x.get('owner') or owner) == owner]
                _require(len(candidates) == 1,
                         f'{parent} 的外来局部圆 {detail["name"]} 未在实际所有者 {owner} 找到唯一对应')
                detail.update(child=candidates[0]['child'], evidence='verified_other_owner')
                continue
            if not detail['child']:
                candidates = [k for k, v in views.items() if v['type'] == 3 and v['parent'] == parent
                              and matches(detail, v.get('detail_source', {}))
                              and v['detail_source'].get('owner') in ('', parent)]
                _require(len(candidates) == 1,
                         f'{parent} 局部圆 {detail["name"]!r}/{detail["label"]!r} 没有唯一的原生反向索引，'
                         f'匹配数 {len(candidates)}，轮廓数 {detail.get("profile_count")}')
                detail.update(child=candidates[0], evidence='verified_reverse_link')
            name = detail['child']
            _require(name in views and views[name]['type'] == 3 and views[name]['parent'] in ('', parent),
                     f'{parent} 的局部索引没有唯一对应的放大视图 {name}')
            inverse = views[name].get('detail_source')
            if inverse is not None:
                _require(matches(detail, inverse) and inverse['owner'] in ('', parent),
                         f'{parent} 到 {name} 的正反局部索引不一致')
            views[name]['parent'] = parent
        view['details'].sort(key=_key)
    for name, view in views.items():
        if view['type'] in (2, 3):
            _require(view['parent'], f'{name} 的剖视或局部视图没有母视图依据')
        if view['type'] == 3:
            circles = views.get(view['parent'], {}).get('details', ())
            _require(sum(row['child'] == name for row in circles) == 1,
                     f'{name} 在母视图 {view["parent"]} 缺少对应局部圆或存在重名')
        seen, target = {name}, view['parent']
        while target:
            _require(target in views and target not in seen,
                     f'{name} 的父视图 {target} 不存在或存在循环引用')
            seen.add(target)
            target = views[target]['parent']


def _anchors(name, rows):
    """公差框可指向尺寸，但链的末端必须落到实际几何。"""
    references, done = {}, set()
    for row in rows:
        key = row['kind'], row['name']
        references.setdefault(key, []).append(row['targets'])

    def visit(key, trail):
        if key in done:
            return
        where = f'{name}/{key[1]}'
        _require(key not in trail, f'{where} 关联标注循环引用')
        matches = references.get(key, ())
        _require(len(matches) == 1 and matches[0], f'{where} 关联链没有唯一的实物落点')
        for target in matches[0]:
            if target[0] == 'dimension':
                visit((4, target[1]), trail | {key})
            elif target[0] == 'annotation':
                visit((target[1], target[2]), trail | {key})
        done.add(key)

    for row in rows:
        if row['kind'] in PRIMARY and row['targets']:
            visit((row['kind'], row['name']), set())


def deviation_issues(rows):
    """兼容校核签名和原生显示数据，忽略空白占位、直径符号及独立配合代号。"""
    issues = []
    for row in rows:
        if row.get('kind', row.get('t')) != 4:
            continue
        dim = row.get('dimension', {})
        active = [t for t in (dim.get('tolerance', dict(type=row.get('tol'), follow=row.get('follow'))),
                              dim.get('secondary', {}).get('tolerance', {}))
                  if t.get('type') in (2, 4, 8)]
        if not active:
            continue
        mark = f'{row.get("view", "视图")}/{row.get("name", row.get("n", "尺寸"))}'
        pieces = []
        for part in row.get('text') or ():
            if not isinstance(part, (list, tuple)) or not (len(part) == 2 or len(part) >= 5):
                issues.append(f'{mark} 无法读取字高字段')
                break
            token, height = part[0], _number(part[1] if len(part) == 2 else part[4], 4)
            text = re.sub(r'<[^>]*>|\s+', '', token or '')
            if (any(t['type'] == 8 for t in active) and pieces and
                    re.fullmatch(r'[a-zA-Z]{1,3}\d+(?:/[a-zA-Z]{1,3}\d+)?', text)):
                continue
            if text:
                pieces.append((text, height))
        start = next((i for i, (text, _) in enumerate(pieces) if re.search(r'\d', text)), None)
        if start is None or pieces[start][1] <= 0:
            issues.append(f'{mark} 无法确认主尺寸的显示字高')
            continue
        nominal, height = pieces[start]
        offsets = [(token, h) for token, h in pieces[start + 1:]
                   if re.search(r'[\d+±−-]', token)]
        if '±' in nominal:
            offsets.append((nominal.split('±', 1)[1] or '±', height))
        if not any(re.search(r'\d', token) for token, _ in offsets):
            issues.append(f'{mark} 无法核实实际显示的偏差数值')
            continue
        wrong = sorted({h for _, h in offsets if h <= 0 or abs(h - height) >= .005})
        if wrong:
            issues.append(f'{mark} 主尺寸字高 {height:g} mm，偏差字高 {wrong} mm')
        elif any(t.get('follow') is False for t in active):
            issues.append(f'{mark} 偏差字体没有随主尺寸设置')
    return issues


def _capture(m, model_path, call):
    path, model = _model(model_path)
    sheet = m.GetCurrentSheet
    _require(list(m.GetSheetNames) == [sheet.GetName], '要求单页且已激活本页')
    meta = dict(name=sheet.GetName, properties=_numbers(sheet.GetProperties2),
                template=_member(sheet, 'GetTemplateName', call))
    views, records, aux, errors = {}, [], [], []
    view, on_sheet = m.GetFirstView, True
    while view is not None:
        name = '' if on_sheet else view.GetName2
        if not on_sheet:
            _require(name and name not in views, f'视图无名称或重名 {name}')
            try:
                views[name] = _view(view, path, call)
            except Exception as exc:
                raise VerifyError(f'{name} 读取视图失败，{exc}') from exc
        geom = _Geometry(name, call)
        geom.owner = view
        geom.matrix = None if on_sheet else views[name]['transform']
        geom.scale = None if on_sheet else geom.matrix[12]
        names, seen, local = {}, set(), []
        for ann in view.GetAnnotations or ():
            label = ann.GetName
            try:
                row = _annotation(ann, label, geom)
                if not on_sheet and row['kind']==2 and row.get('visible',1)!=0:
                    _require(len(row['targets'])==1,'视图基准未关联唯一实物要素或尺寸')
                names.setdefault((row['kind'], label), []).append(ann)
                local.append(row)
                if not on_sheet and row['kind'] in PRIMARY and row['targets']:
                    _require(label and label not in seen, '已挂接标注缺名或重名')
                    seen.add(label)
                    records.append(row)
                else:
                    aux.append(row)
            except Exception as exc:
                errors.append(f'{name or "图纸格式"}/{label}，{exc}')
        for linked in geom.links:
            key = (int(linked.GetType), linked.GetName)
            candidates = names.get(key, ())
            if len(candidates) != 1 or candidates[0] != linked:
                errors.append(f'{name}/{key[1]} 指向异视图、缺失或重名的标注')
        if geom.links and not errors:
            _anchors(name or '图纸格式', local)
        if not on_sheet and name in views:
            from turret_sw_centers import resolve_center_references
            resolve_center_references(local,views[name]['sketch'])
            from native_center_links import support
            support(local,views[name]['sketch'],view)
        view, on_sheet = view.GetNextView, False
    errors.extend(deviation_issues(records))
    if errors:
        raise ProofError(errors)
    _require(views and records, '未找到实际视图及已挂接标注')
    _hierarchy(views)
    return dict(version=VERSION, model=model, sheet=meta, views=views,
                records=sorted(records, key=lambda row: (row['view'], row['name'])),
                auxiliary=sorted(aux, key=_key))


def take(m, model_path, call):
    """取得一次可保存 JSON 的原生签名，不操作活动窗口或选择集。"""
    try:
        extension = _member(m, 'Extension', call)
        if extension is not None:
            _require(_member(extension, 'NeedsRebuild2', call) in (None, 0), '仍需重建，不能登记当前画面')
        result = _capture(m, model_path, call)
        _key(result)
        return result
    except VerifyError:
        raise
    except Exception as exc:
        raise VerifyError(f'读取工程图凭证失败，{exc}') from exc


snapshot = take


def _index(data):
    _require(data.get('version') == VERSION and all(data.get(k) for k in (
        'model', 'sheet', 'views', 'records')) and isinstance(data.get('auxiliary'), list),
        '缺少同版本的完整工程图凭证')
    _require(len(data['model']['sha256']) == 64 and data['model']['name']
             and data['sheet']['name'] and data['sheet']['properties'], '模型或图幅凭证不完整')
    indexed = {}
    for row in data['records']:
        pair = row['view'], row['name']
        _require(pair[0] in data['views'] and pair[1] and pair not in indexed
                 and row['kind'] in PRIMARY and row.get('targets'), f'{pair} 挂接标注不完整或重名')
        _require(all(t and t[0] in ('edge', 'face', 'vertex', 'silhouette', 'sketch',
                 'sketch_point', 'ref_point', 'axis', 'feature', 'dimension', 'annotation')
                     for t in row['targets']), f'{pair} 挂接对象未经确认')
        if row['kind'] == 4:
            _require({'type', 'value', 'tolerance', 'fields', 'hole'} <= row['dimension'].keys(),
                     f'{pair} 原生尺寸记录不完整')
        indexed[pair] = row
    issues = deviation_issues(data['records'])
    if issues:
        raise ProofError(issues)
    return indexed


def _difference(a, b, path):
    if type(a) is type(b) is dict:
        for k in sorted(a.keys() | b.keys()):
            field = f'{path}/{k}'
            if k not in a or k not in b:
                return f'{field} 字段缺失'
            if a[k] != b[k] or type(a[k]) is not type(b[k]):
                return _difference(a[k], b[k], field)
    elif type(a) is type(b) is list:
        if len(a) != len(b):
            return f'{path} 数量由 {len(a)} 变为 {len(b)}'
        for i, (old, new) in enumerate(zip(a, b)):
            if old != new or type(old) is not type(new):
                return _difference(old, new, f'{path}[{i}]')
    return f'{path} 改变，{str(a)[:65]} → {str(b)[:65]}'


def compare(a, b):
    """成功返回挂接项数供 Delivery.check_copy 使用。拒绝缺失及额外项目。"""
    try:
        left, right = _index(a), _index(b)
        errors = []
        for key in ('model', 'sheet', 'views'):
            if _key(a[key]) != _key(b[key]):
                errors.append(_difference(a[key], b[key], key))
        for pair in sorted(left.keys() | right.keys()):
            label = '/'.join(pair)
            if pair not in left or pair not in right:
                errors.append(f'{label} 缺少一一对应的标注')
            elif _key(left[pair]) != _key(right[pair]):
                errors.append(_difference(left[pair], right[pair], label))
        if Counter(map(_key, a['auxiliary'])) != Counter(map(_key, b['auxiliary'])):
            old, new = [sorted(s['auxiliary'], key=lambda x: (
                x['view'], x['kind'], x['name'] or '', _key(x))) for s in (a, b)]
            errors.append(_difference(old, new, '图签或辅助标注'))
        if errors:
            raise ProofError(errors)
        return len(left)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise VerifyError(f'关联凭证格式不完整，{exc}') from exc


def compare_written(before,saved,repairs=()):
    """SW 首次落盘可清掉已压制装饰线留下的隐藏空项。其余签名严格逐项比较。"""
    if not repairs:return compare(before,saved)
    names={r['source']for r in repairs}
    old=Counter(map(_key,before['auxiliary']))
    new=Counter(map(_key,saved['auxiliary']))
    if old==new or new-old:return compare(before,saved)
    remove=old-new
    keep=[]
    for row in before['auxiliary']:
        key=_key(row)
        if remove[key]:
            _require(row['kind']==1 and row['visible']==3 and not row['targets'] and
                     row['name'] in names|{'装饰螺纹线'},'保存时有未授权的辅助标注消失')
            remove[key]-=1
        else:keep.append(row)
    return compare(dict(before,auxiliary=keep),saved)
