"""Read the native bend definition and its line, without changing suppression or selection."""
from math import dist, isfinite, pi

from process_chain import require
from process_compare import AXES, EPS, _vector


def _children(feature, call):
    child = call(feature.GetFirstSubFeature)
    while child:
        yield child
        child = call(child.GetNextSubFeature)


def line_in_model(segment, call):
    """Invert the sketch transformation, preserving the fixed face in model mm."""
    require(call(segment.IsBendLine) and call(segment.GetType) == 0, '未取得原生直折弯线')
    sketch = call(segment.GetSketch)
    matrix = list(sketch.ModelToSketchTransform.ArrayData)
    require(len(matrix) >= 13 and all(isfinite(x) for x in matrix[:13]) and matrix[12] > 0,
            '折弯线草图变换无效')
    points = []
    for point in (call(segment.GetStartPoint2), call(segment.GetEndPoint2)):
        u = [v-t for v, t in zip((point.X, point.Y, point.Z), matrix[9:12])]
        xyz = [sum(x*y for x, y in zip(matrix[k:k+3], u)) for k in (0, 3, 6)]
        points.append([round(x*1000/matrix[12], 7) for x in xyz])
    require(dist(*points) > EPS, '折弯线退化')
    return sorted(points)


def _model_lines(flat, call):
    for child in _children(flat, call):
        if child.GetTypeName2 == 'ProfileFeature':
            obj = call(child.GetSpecificFeature2)
            for seg in call(obj.GetSketchSegments) or ():
                if call(seg.IsBendLine):
                    yield line_in_model(seg, call)


def _parameters(data, call):
    value = call(data.GetCustomBendAllowance)
    kind = int(value.Type)
    if kind == 2:
        return 'k_factor', float(value.KFactor)
    if kind == 3:
        return 'bend_allowance', float(value.BendAllowance)*1000
    if kind == 4:
        return 'bend_deduction', float(value.BendDeduction)*1000
    raise ValueError('展开表或方程需要另核所用行和参数')


def _read_native(features, call):
    root, base, flat = [[f for f in features if f.GetTypeName2 == kind]
                        for kind in ('SheetMetal', 'SMBaseFlange', 'FlatPattern')]
    require(len(root) == len(base) == len(flat) == 1, '只支持单个原生基体法兰和单一展开特征')
    bends = [f for f in _children(base[0], call) if f.GetTypeName2 == 'SketchBend']
    expanded = not call(flat[0].IsSuppressed)
    lines = list(_model_lines(flat[0], call)) if expanded else []
    if not bends and not lines:
        return dict(state='plain')
    require(len(bends) == 1 and len(lines) == int(expanded), '需要一道折弯，展开时须有一条完整折弯线')
    default = call(root[0].GetDefinition)
    bend = call(bends[0].GetDefinition)
    inherit = bool(bend.UseDefaultBendAllowance)
    source = default if inherit else bend
    method, value = _parameters(source, call)
    radius = default.BendRadius if bend.UseDefaultBendRadius else bend.BendRadius
    return dict(state='flat' if expanded else 'formed', lines=lines, inherited=inherit,
                radius_mm=round(radius*1000, 9), thickness_mm=round(default.Thickness*1000, 9),
                angle_deg=round(abs(bend.BendAngle)*180/pi, 8),
                method=method, value=round(value, 12))


def native(api, doc):
    features = [f for f in api.feat(doc) if f.GetTypeName2 in ('SheetMetal', 'SMBaseFlange', 'FlatPattern')]
    if not features:
        return {}
    try:
        item = _read_native(features, api.call)
    except Exception as exc:
        # Unrelated profiles can still be scanned. Never approve an unknown bend.
        item = dict(state='unverified', reason=str(exc))
    return dict(sheet_native=item)


def evidence(report, shape, env):
    """The narrow end planes provide the model-coordinate limits for the bend line."""
    data = report.get('sheet_native')
    if data is None:
        return None
    require(isinstance(data, dict), '原生折弯信息格式不符')
    if data.get('state') == 'plain':
        require(not shape['bend'], '平板特征与折弯实体冲突')
        return None
    state = 'formed' if shape['bend'] else 'flat'
    require(data.get('state') == state, '需核实单道折弯特征、展开状态与实体')
    r, t, angle, value = _vector([data.get(k) for k in ('radius_mm', 'thickness_mm', 'angle_deg', 'value')], 4)
    method = data.get('method')
    require(method in ('k_factor', 'bend_allowance', 'bend_deduction')
            and type(data.get('inherited')) is bool, '展开依据不明确')
    require(r > 0 and abs(angle-90) <= 1e-6 and abs(t-float(shape['legs'][shape['fixed']]['thickness'])) <= EPS,
            '原生折弯角度、板厚或半径不符')
    if method == 'k_factor':
        allowance = pi/2*(r+t*value)
    elif method == 'bend_allowance':
        allowance = value
    else:
        allowance = 2*(r+t)-value
    require(pi*r/2 <= allowance <= pi*(r+t)/2, '原生展开方法与等厚折弯不相容')
    output = dict(method=method, inherited=data['inherited'], value=value,
                  radius_mm=r, thickness_mm=t, allowance_mm=round(allowance, 9))
    lines = data.get('lines')
    require(isinstance(lines, list) and len(lines) == int(not shape['bend']), '原生折弯线数量不符')
    if shape['bend']:
        require(abs(r-shape['bend'][0]) <= EPS, '折弯特征与内弧半径不符')
        return output
    require(isinstance(lines[0], list) and len(lines[0]) == 2, '折弯线需有两个端点')
    f, m, w = [AXES.index(shape[k]) for k in ('fixed', 'moving', 'width_axis')]
    p, q = sorted((_vector(v, 3) for v in lines[0]), key=lambda v: v[w])
    require(all(abs(a-b) <= EPS for a, b in zip((p[w], q[w]), env[AXES[w]]))
            and abs(p[f]-q[f]) <= EPS and min(abs(p[f]-b) for b in env[AXES[f]]) <= EPS
            and abs(p[m]-q[m]) <= EPS, '折弯线未沿板宽贯通或偏离板面')
    lo, hi = env[AXES[m]]
    x = (p[m]+q[m])/2
    require(lo+allowance/2 < x < hi-allowance/2, '折弯线未在平板上保留两侧直段')
    end = shape['legs'][shape['fixed']]['end']
    return dict(output, line_mm=[p, q], from_fixed_mm=round(abs(end-x), 7))
