"""Check hole positions in a directed work frame and in its actual paper view."""
from math import dist, hypot, sqrt

from process_chain import fields, identifier, number, pair, require, fmt
from process_fixture import vector
from process_projection import DIRECTIONS, vector as axis_vector


def _reference(name, state, controls, planes, entry):
    name = identifier(name)
    obj = state.get(name, {})
    axis = obj.get('axis')
    if obj.get('kind') == 'hole':
        axis = planes.get(obj['entry'], '')[1:]
        require(obj['end'] == 'through' and not {'counterbore', 'thread'}.intersection(obj),
                f'{name} 坐标基准孔需单层贯通')
    require(name not in controls and axis == entry[1] and 'xy' in obj,
            f'{name} 坐标基准须为本序未改动且与进刀方向平行的已有轴线')
    require(not any(v.get('shaft') == name or v.get('bore') == name for v in state.values()),
            f'{name} 带键槽的基准轮廓需另核')
    return vector(obj['xy'], 2)


def _frame(spec, entry, reference):
    origin = reference(spec['origin'])
    positive = spec['positive_x']
    if isinstance(positive, dict):
        fields(positive, ('toward',))
        other = reference(positive['toward'])
        dx, dy = (p-q for p, q in zip(other, origin))
        require(dx or dy, '两条基准轴重合，无法确定坐标正向')
        positive = dict(positive)
    else:
        require(isinstance(positive, str) and positive in DIRECTIONS and positive[1] != entry[1],
                '坐标 X 正向必须平行于孔口平面')
        dx, dy = (v for v, axis in zip(axis_vector(positive), 'XYZ') if axis != entry[1])
    # Coordinates are stored in ascending model-axis order. X cross Z is -Y.
    hand = (-1 if entry[1] == 'Y' else 1)*(-1 if entry[0] == '-' else 1)
    return origin, positive, dx, dy, hand


def _position(delta, target, dx, dy, hand, limit):
    x, y = delta
    q = dx*dx+dy*dy
    u, v = x*dx+y*dy, hand*(y*dx-x*dy)
    a, b = target
    # Compare the squared distance without rounding the unit-vector direction.
    # k*sqrt(q) <= m. Squaring requires separate branches for opposite signs.
    k = x*x+y*y+a*a+b*b-limit*limit
    m = 2*(u*a+v*b)
    inside = (m >= 0 or k*k*q >= m*m) if k <= 0 else (m >= 0 and k*k*q <= m*m)
    length = sqrt(q)
    here = [float(u)/length, float(v)/length]
    return inside, here, dist(here, (float(a), float(b)))


def check(spec, state, controls, planes):
    fields(spec, ('origin', 'positive_x', 'mode', 'max_radial_error', 'points'))
    mode, rows = spec['mode'], spec['points']
    require(mode in ('absolute', 'incremental'), '需明确坐标为绝对值还是逐点增量')
    require(isinstance(rows, list) and rows, '坐标核对需要有序的孔位')
    limit = number(spec['max_radial_error'])
    require(limit >= 0, '径向核对限值不能为负')
    seen, result = set(), []
    last, prior = (0, 0), [0, 0]
    for row in rows:
        fields(row, ('feature', 'xy'))
        name = identifier(row['feature'])
        hole = state.get(name, {})
        require(name in controls and name not in seen and hole.get('kind') == 'hole'
                and 'xy' in hole, f'{name} 需为本序唯一列出的受控孔')
        seen.add(name)
        direction = planes.get(hole['entry'])
        require(direction, '缺少工件坐标对应的进刀端')
        if not result:
            entry = direction
            origin, positive, dx, dy, hand = _frame(
                spec, entry, lambda key: _reference(key, state, controls, planes, entry))
        require(direction == entry, '同一组工件坐标必须从同一侧看向孔口')
        nominal = vector(row['xy'], 2)
        if mode == 'incremental':
            nominal = tuple(a+b for a, b in zip(last, nominal))
        delta = [x-y for x, y in zip(vector(hole['xy'], 2), origin)]
        ok, actual, error = _position(delta, nominal, dx, dy, hand, limit)
        require(ok, f'{name} 相对于指定基准的孔心径向差超限')
        step = [x-y for x, y in zip(nominal, last)]
        reverse = []
        for i, value in enumerate(step):
            if value*prior[i] < 0:
                reverse.append('XY'[i])
            if value:
                prior[i] = value
        last = nominal
        result.append(dict(feature=name, target=pair(nominal), increment=pair(step),
                           coordinate_mm=actual, deviation_mm=error, reversed_axes=reverse))
    return dict(entry=entry, origin=spec['origin'], positive_x=positive, mode=mode,
                max_radial_error=fmt(limit), points=result, released=False)


def bind(row, measured, result, envelope):
    from process_index_view import rim
    positive, entry = result['positive_x'], result['entry']
    names = [result['origin']]
    if isinstance(positive, dict):
        names.append(positive['toward'])
    names.extend(p['feature'] for p in result['points'])
    return [rim(row, measured, envelope, key, entry) for key in names]


def on_paper(spec, found, matrix, role):
    def read(name):
        key = (spec['entry'], name)
        require(key in found, f'{name} 缺少同视图内可核实的基准圆或孔口')
        return found[key]

    def native(name):
        xyz = vector(read(name)['model_center'], 3)
        return [v for v, axis in zip(xyz, 'XYZ') if axis != spec['entry'][1]]

    origin, _, nx, ny, hand = _frame(spec, spec['entry'], native)
    center = read(spec['origin'])
    x0, y0 = center['xy_mm']
    scale = matrix[12]
    require(scale > 0, '孔位投影比例无效')
    direction = spec['positive_x']
    ref = {}
    if isinstance(direction, dict):
        reference = read(direction['toward'])
        x, y = reference['xy_mm']
        dx, dy = x-x0, y-y0
        ref['toward'] = reference
    else:
        axis = axis_vector(direction)
        dx, dy = (sum(matrix[3*i+j]*axis[i] for i in range(3)) for j in (0, 1))
    length = hypot(dx, dy)
    require(length > 0, '图上无法区分坐标两个基准')
    a, b = dx/length, dy/length
    # Two paper centers round at 1e-6 mm. A direction between two circles
    # adds the normalized direction error multiplied by the distance to the point.
    rounding = 1.5e-6/scale
    direction_error = 3e-6/length if ref else 2e-7
    require(direction_error < 1, '两基准在纸面靠得太近，无法区分方向')
    rows = []
    for point in spec['points']:
        name = point['feature']
        circle = read(name)
        x, y = circle['xy_mm']
        u, v = (x-x0)/scale, (y-y0)/scale
        local = [a*u+b*v, a*v-b*u]
        # The scan rounds centers to 1e-4 mm. Check the native circle again
        # at 1e-9 mm without inflating the requested radial limit by matching EPS.
        delta = [x-y for x, y in zip(native(name), origin)]
        ok, measured, error = _position(delta, vector(point['target'], 2), nx, ny, hand,
                                        number(spec['max_radial_error']))
        require(ok, f'{name} 原生孔口相对于指定基准的径向差超限')
        require(dist(local, measured) <= rounding+direction_error*hypot(*measured),
                f'{name} 纸面两向坐标与实测孔口不一致')
        rows.append(dict(circle, coordinate_mm=[round(n, 8) for n in local],
                         native_mm=measured, deviation_mm=error))
    return dict(view=role, origin=center, x_unit=[round(a, 10), round(b, 10)], points=rows, **ref)
