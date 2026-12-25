"""Clock equally spaced operations from a real axis, as seen from the tool entry."""
from fractions import Fraction
from math import atan2, degrees, dist, hypot

from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_projection import DIRECTIONS


def _integer(value, minimum, label):
    require(type(value) is int and value >= minimum, f'{label}需为不小于 {minimum} 的整数')
    return value


def moves(machine, count, start):
    """Pure kinematics. No implied machine ratio, backlash, handedness or approval."""
    _integer(count, 2, '等分数')
    fields(machine, ('zeroed_at',), ('direct', 'ratio', 'circles'))
    require(machine['zeroed_at'] in ('first', 'zero'), '需明确分度起始位置')
    initial = Fraction(start)/360 if machine['zeroed_at'] == 'zero' else Fraction(0)
    require(0 <= initial < 1, '初始转角需在一周内')
    step = Fraction(1, count)
    if 'direct' in machine:
        require(not {'ratio', 'circles'}.intersection(machine), '直接分度与蜗杆分度不能混用')
        n = _integer(machine['direct'], 2, '直接分度盘孔数')
        first, delta = initial*n, step*n
        require(first.denominator == delta.denominator == 1, '直接分度盘没有整孔距解')
        return dict(method='direct', zeroed_at=machine['zeroed_at'], circle=n,
                    first_spaces=int(first), step_spaces=int(delta))
    fields(machine, ('zeroed_at', 'ratio', 'circles'))
    ratio = _integer(machine['ratio'], 1, '工件每转所需手柄转数')
    circles = machine['circles']
    require(isinstance(circles, list), '需提供可用孔圈列表')
    sizes = [_integer(n, 2, '孔圈孔数') for n in circles]
    require(len(sizes) == len(set(sizes)), '可用孔圈重复')
    start_turns, first = divmod(initial*ratio, 1)
    step_turns, delta = divmod(step*ratio, 1)
    choices = [dict(circle=n, first_spaces=int(first*n), step_spaces=int(delta*n))
               for n in sorted(sizes) if n % first.denominator == n % delta.denominator == 0]
    needs_plate = bool(first or delta)
    require(not needs_plate or choices, '起始角与重复分度在同一孔圈没有整孔距解')
    return dict(method='simple', zeroed_at=machine['zeroed_at'], ratio=ratio,
                first_turns=start_turns, step_turns=step_turns, step_fraction=fmt(delta),
                first_fraction=fmt(first), choices=choices if needs_plate else [])


def _directions(entry, zero):
    """Return zero and positive angular axes in the measured two-coordinate plane."""
    require(isinstance(entry, str) and entry in DIRECTIONS, '分度需要明确进刀端')
    require(isinstance(zero, str) and zero in DIRECTIONS and zero[1] != entry[1],
            '角向零位须为垂直于轴线的带符号模型方向')
    axes = 'XYZ'.replace(entry[1], '')
    i = axes.index(zero[1])
    # X cross Z points to -Y. For +/-Y views the sorted X,Z order is left handed.
    sign = (-1 if entry[1] == 'Y' else 1) * (-1 if entry[0] == '-' else 1)
    sign *= -1 if zero[0] == '-' else 1
    return i, (-1 if zero[0] == '-' else 1), sign * (-1 if i else 1)


def stations(spec, members, state, axis, entry):
    """Each named hole must occupy one distinct station. Angles are in degrees."""
    fields(spec, ('count', 'first', 'zero', 'start_deg', 'sense', 'diameter', 'max_error_deg'),
           ('order', 'machine'))
    count = _integer(spec['count'], 2, '等分数')
    require(count == len(members), '圆周孔数量与指定等分数不符')
    first = identifier(spec['first'])
    require(first in members, '起始孔不属于本组')
    require(spec['sense'] in ('cw', 'ccw'), '分度方向需为 cw 或 ccw')
    i, along, cross = _directions(entry, spec['zero'])
    if spec['sense'] == 'cw':
        cross = -cross
    diameter = bounds(spec['diameter'], True)
    angle, allowed = number(spec['start_deg']), number(spec['max_error_deg'])
    pitch = Fraction(360, count)
    require(0 <= angle < 360 and 0 < allowed < pitch/2,
            '起始角须在一周内，角差限值须大于零且小于半个分度')
    center = [number(v) for v in state[axis]['xy']]
    found = {}
    for name in members:
        xy = [number(x) - c for x, c in zip(state[name]['xy'], center)]
        d2 = 4*sum(x*x for x in xy)
        require(diameter[0]**2 <= d2 <= diameter[1]**2, f'{name} 偏离指定分布圆直径范围')
        actual = degrees(atan2(cross*xy[1-i], along*xy[i])) % 360
        index = round((actual-float(angle))/float(pitch)) % count
        nominal = (angle+index*pitch) % 360
        error = (actual-float(nominal)+180) % 360 - 180
        require(abs(error) <= float(allowed), f'{name} 角位置超限')
        require(index not in found, '分度位置重合或缺少孔位')
        found[index] = dict(feature=name, nominal_deg=fmt(nominal), actual_deg=actual,
                            error_deg=error, diameter=2*hypot(*xy))
    rows = [found[j] for j in range(count)]
    order = [r['feature'] for r in rows]
    require(first == order[0], '指定起始孔不在起始角')
    if 'order' in spec:
        require(spec['order'] == order, '实测分度顺序与指定孔序不符')
    for j, row in enumerate(rows):
        a, b = row['feature'], order[(j+1) % count]
        row['chord_to_next'] = dist(list(map(float, state[a]['xy'])), list(map(float, state[b]['xy'])))
    result = dict(entry=entry, axis=axis, zero=spec['zero'], sense=spec['sense'],
                  pitch_deg=fmt(pitch), diameter=pair(diameter), max_error_deg=fmt(allowed),
                  stations=rows)
    if 'machine' in spec:
        result['moves'] = moves(spec['machine'], count, angle)
    return result
