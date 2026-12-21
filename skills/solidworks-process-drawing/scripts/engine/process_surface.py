"""Checks on supplied face measurements, kept separate from nominal CAD geometry."""
from fractions import Fraction

from process_chain import fields, fmt, identifier, number, pair, require
from process_fixture import vector
from process_zone import minimum, referenced


def _series(values):
    require(isinstance(values, list) and len(values) >= 2, '至少需要两个相接测段的读数')
    return [number(v) for v in values]


def _level(spec, axes):
    fields(spec, ('method', 'feature', 'start', 'travel', 'pitch', 'mm_per_m',
                  'sense', 'forward'), ('zero', 'return_pass', 'limits'))
    start = vector(spec['start'], 2)
    travel = identifier(spec['travel'])
    require(len(travel) == 2 and travel[0] in '+-' and travel[1] in axes,
            '桥板移动方向须平行被测面')
    pitch = number(spec['pitch'])
    scale = number(spec['mm_per_m'])
    require(pitch > 0 and scale > 0, '桥板跨距和每格分度值应为正')
    require(spec['sense'] in ('rise', 'fall'), '须说明读数增大代表沿去程方向上升还是下降')
    step = pitch*scale/1000 * (1 if spec['sense'] == 'rise' else -1)
    zero = number(spec.get('zero', 0))
    readings = _series(spec['forward'])
    extra = dict(forward=[fmt(x) for x in readings], zero=fmt(zero), pitch=fmt(pitch),
                 mm_per_m=fmt(scale), sense=spec['sense'], travel=travel)
    if 'return_pass' in spec:
        other = spec['return_pass']
        fields(other, ('same_orientation', 'readings'), ('max_difference_div',))
        require(other['same_orientation'] is True, '回测时桥板和水平仪须保持朝向')
        back = _series(other['readings'])
        require(len(back) == len(readings), '往返测段数不一致')
        pairs = list(zip(readings, reversed(back)))
        diff = [abs(x-y) for x, y in pairs]
        extra.update(return_in_time_order=[fmt(x) for x in back], differences_div=[fmt(x) for x in diff])
        if 'max_difference_div' in other:
            limit = number(other['max_difference_div'])
            require(limit >= 0, '往返读数差限值不能为负')
            extra['max_difference_div'] = fmt(limit)
            for i, value in enumerate(diff, 1):
                require(value <= limit, f'第 {i} 段往返读数差 {fmt(value)} 格，需复测')
        readings = [(x+y)/2 for x, y in pairs]
    heights = [Fraction(0)]
    for reading in readings:
        heights.append(heights[-1]+(reading-zero)*step)
    sign = 1 if travel[0] == '+' else -1
    stations = [i*pitch for i in range(len(heights))]
    coords = [[v+sign*x if axis == travel[1] else v for v, axis in zip(start, axes)]
              for x in stations]
    endpoint = [z-x*heights[-1]/stations[-1] for x, z in zip(stations, heights)]
    width, support = minimum(list(zip(stations, heights)))
    metrics = dict(minimum_span=width, endpoint_span=max(endpoint)-min(endpoint))
    extra.update(segment_divisions=[fmt(x) for x in readings],
                 endpoint_residuals=[fmt(x) for x in endpoint])
    return coords, heights, metrics, support, extra


def _heights(spec, normal, planes, inspect_from):
    fields(spec, ('method', 'feature', 'basis', 'points'),
           ('datum', 'basic_height', 'limits', 'three_points', 'diagonals'))
    require(spec['basis'] in ('distance', 'indicator'), '须区分基准高度和相对表读数')
    absolute = spec['basis'] == 'distance'
    require(isinstance(spec['points'], list) and spec['points'], '缺少面测点')
    samples = [vector(point, 3) for point in spec['points']]
    coords, heights = [p[:2] for p in samples], [p[2] for p in samples]
    width, support = minimum(samples)
    low, high = min(heights), max(heights)
    metrics = dict(minimum_span=width)
    extra = dict(basis=spec['basis'], height_range=pair((low, high)))
    if 'datum' in spec or absolute:
        datum = identifier(spec.get('datum'))
        require(datum in inspect_from and planes.get(datum) ==
                ('-' if normal[0] == '+' else '+')+normal[1], '高度测量须明确相对端面为检验基准')
        extra['datum'] = datum
        metrics['parallel_span'] = high-low
    require(not absolute or low > 0, '面测点高度须为从基准面沿法向的正距离')
    if 'basic_height' in spec:
        require(absolute, '相对表读数不能确定理论正确高度的偏差')
        center = number(spec['basic_height'])
        require(center > 0, '理论正确高度须为正')
        extra.update(basic_height=fmt(center), height_deviations=pair((low-center, high-center)))
        metrics['centered_span'] = 2*max(abs(high-center), abs(low-center))
    for key, field in (('three_points', 'three_point_span'), ('diagonals', 'diagonal_span')):
        if key in spec:
            metrics[field], extra[key] = referenced(samples, spec[key], key == 'diagonals')
    return coords, heights, metrics, support, extra


def plan(items, controls, planes, inspect_from):
    require(isinstance(items, dict) and items, '请按测量记录编号提供面测量数据')
    result = {}
    for key, spec in items.items():
        key = identifier(key)
        try:
            require(isinstance(spec, dict), '缺少测量设置')
            name = identifier(spec.get('feature'))
            normal = planes.get(name)
            require(normal and 'face' in controls.get(name, []), '测点须对应本序加工的指定端面')
            axes = [k for k in 'XYZ' if k != normal[1]]
            if spec.get('method') == 'level':
                xy, z, metrics, zone, extra = _level(spec, axes)
            else:
                require(spec.get('method') == 'heights', '测量方法须指定 level 或 heights')
                xy, z, metrics, zone, extra = _heights(spec, normal, planes, inspect_from)
            limits = {}
            if 'limits' in spec:
                fields(spec['limits'], (), tuple(metrics))
                require(spec['limits'], '未给出要检查的测量限值')
                for field, limit in spec['limits'].items():
                    value = number(limit)
                    require(value >= 0, '测量限值不能为负')
                    require(metrics[field] <= value, f'{field} 为 {fmt(metrics[field])} mm，'
                            f'超过 {fmt(value)} mm')
                    limits[field] = fmt(value)
            result[key] = dict(feature=name, method=spec['method'], normal=normal, axes=axes,
                               coordinates=[pair(p) for p in xy], heights=[fmt(h) for h in z],
                               spans={k: fmt(v) for k, v in metrics.items()}, minimum_zone=zone,
                               limits=limits, units='mm', scope='sampled_heights_along_normal',
                               inspection_verified=False, **extra)
        except ValueError as err:
            raise ValueError(f'{key} · {err}') from err
    return result


def bind(row, after, envelope, readings):
    """Prove locations on the finished rectangular faces, never invent gauge readings."""
    from process_milling import _corner, _support
    out = {}
    for key, item in row['fixture']['surface_measurements'].items():
        targets = [item['feature']]
        if 'datum' in item:
            targets.append(item['datum'])
        for name in targets:
            direction = readings[name]['end']
            corner = _corner(envelope, {direction[1]: int(direction[0] == '+')})
            require(sum(_support(face, direction, corner) for face in after['faces']) == 1,
                    f'{key} · {name} 不是可核实的完整矩形端面')
        for i, xy in enumerate(item['coordinates']):
            for a, x in zip(item['axes'], xy):
                lo, hi = map(number, envelope[a])
                require(lo <= Fraction(x) <= hi, f'{key} · 测点 {i} 超出 {a} 向实体边界')
        out[key] = dict(item, model_locations_checked=True,
                        model_planes={name: readings[name] for name in targets})
    return out
