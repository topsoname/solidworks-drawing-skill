"""Two contacting balls in one diametral plane of a straight bore, dimensions in mm."""
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval


def _ball(item, correction):
    fields(item, ('diameter', 'top_depth'))
    d = bounds(item['diameter'], True)
    h = bounds(item['top_depth'])
    center = tuple(x+y/2+z for x, y, z in zip(h, d, correction))
    return d, h, center


def infer(near, far, correction, wall):
    """Depth is positive into the bore. The same zero correction applies to both poles."""
    a, x, first = _ball(near, correction)
    b, y, second = _ball(far, correction)
    h0, h1 = y[0]-x[1], y[1]-x[0]
    z0, z1 = h0+(b[0]-a[1])/2, h1+(b[1]-a[0])/2
    require(h0 > 0 and h0+b[0]-a[1] > 0, '两球近端和远端次序不一致或无法分清')
    require(first[0] > 0 and second[1] < wall[0], '量球与孔壁的接点必须严格位于两端面之间')
    require(h1 < a[0], '两量球不能同时相切且抵住相对孔壁')

    # The horizontal offset squared is (a-h)(b+h), for DIAMETERS a, b.
    # Increasing either diameter increases the result. Increasing h decreases
    # it since the far centre is deeper. Do not vary the same radius twice.
    low = (a[0]+b[0])/2 + sqrt_interval((a[0]-h1)*(b[0]+h1))[0]
    high = (a[1]+b[1])/2 + sqrt_interval((a[1]-h0)*(b[1]+h0))[1]
    require(low > max(a[1], b[1]), '不能保证两只量球分别通过孔口')
    return dict(diameter=pair((low, high)), top_difference=pair((h0, h1)),
                center_difference=pair((z0, z1)), center_depths=[pair(first), pair(second)],
                zero_correction=pair(correction), balls=[pair(a), pair(b)])


def predict(diameter, balls, wall):
    """Ideal stack between outer poles for a specified diameter, independent of readings."""
    a, b = (bounds(d, True) for d in balls)
    d = number(diameter)
    require(max(a[1], b[1]) < d < a[0]+b[0], '模型孔径不支持量球通过及相切')
    z0 = sqrt_interval(d*(a[0]+b[0]-d))[0]
    z1 = sqrt_interval(d*(a[1]+b[1]-d))[1]
    require(z1 < wall, '模型孔壁长度不足以容纳两处球心高度')
    require(2*z0 > max(a[1]-b[0], b[1]-a[0]), '模型中两球的外端次序不能确定')
    return dict(diameter=fmt(d), wall=fmt(wall), center_difference=pair((z0, z1)),
                over_balls=pair(((a[0]+b[0])/2+z0, (a[1]+b[1])/2+z1)))


def seated(near, far, bottom_depth, correction, allowed):
    """A measured depth seats the far ball on a flat floor. Its top is not a new reading."""
    fields(far, ('diameter', 'seat'))
    require(far['seat'] == 'flat_bottom', '远球必须确认支承在实际平底上')
    a, top, first = _ball(near, correction)
    b = bounds(far['diameter'], True)
    base = bounds(bottom_depth)
    floor = tuple(x+y for x, y in zip(base, correction))
    require(allowed[0] <= floor[0] and floor[1] <= allowed[1], '修正后底面读数超出本序有效孔深')
    # H spans the outer poles. A larger H reduces D while larger balls increase it.
    h0, h1 = base[0]-top[1], base[1]-top[0]
    s0, s1 = (a[0]+b[0])/2, (a[1]+b[1])/2
    require(max(a[1], b[1]) < h0 and h1 < 2*s0, '底面与近球顶间距不支持两球有序相切')
    require(first[0] > 0, '近球与孔壁的接点越过入口')
    second = floor[0]-b[1]/2, floor[1]-b[0]/2
    low = s0+sqrt_interval(h1*(2*s0-h1))[0]
    high = s1+sqrt_interval(h0*(2*s1-h0))[1]
    require(low > max(a[1], b[1]), '不能保证两只量球分别通过孔口')
    return dict(diameter=pair((low, high)), over_balls=pair((h0, h1)), bottom_depth=pair(floor),
                center_difference=pair((h0-s1, h1-s0)), center_depths=[pair(first), pair(second)],
                zero_correction=pair(correction), balls=[pair(a), pair(b)])


def _ideal(record, diameter, length):
    balls = record['inferred']['balls']
    ideal = predict(diameter, balls, length)
    if record.get('seat') == 'flat_bottom':
        z = Fraction(ideal['center_difference'][1])
        require(z+bounds(balls[1], True)[1]/2 < length, '远球落底后近球接点超出模型孔口')
        small, large = map(Fraction, ideal['over_balls'])
        ideal['near_top_depth'] = pair((length-large, length-small))
    return ideal


def check(spec, state, controls, planes, inspect_from, spans):
    fields(spec, ('feature', 'from', 'contact', 'near', 'far'), ('zero_correction', 'bottom_depth'))
    name, datum = identifier(spec['feature']), identifier(spec['from'])
    require(spec['contact'] == 'opposed_in_diameter', '需确认两球相切且在同一轴截面抵住相对孔壁')
    obj = state.get(name, {})
    require(name in controls and obj.get('kind') == 'hole' and
            all(m in ('drill', 'ream', 'bore', 'grind_id') for m in controls[name]),
            '双球法仅核对本序钻、铰、镗或磨削的孔')
    require('counterbore' not in obj and 'thread' not in obj
            and not any(x.get('bore') == name for x in state.values()), '双球法需要完整单层圆柱孔')
    require(datum in inspect_from and datum in planes and obj['entry'] in planes and
            planes[datum][1] == planes[obj['entry']][1] and datum in spans,
            '双球读数需从已指定的检验端面起算并核对对面距离')
    correction = bounds(spec.get('zero_correction', [0, 0]))
    options = {}
    extent = spans[datum]
    if obj['end'] == 'blind':
        require('bottom_depth' in spec and 'point_angle' not in obj and datum == obj['entry'],
                '双球盲孔核对须从入口量到真实平底，不能用钻尖或背面起算')
        extent = bounds(obj['depth'], True)
        observed = seated(spec['near'], spec['far'], spec['bottom_depth'], correction, extent)
        options['seat'] = 'flat_bottom'
    else:
        require('bottom_depth' not in spec, '通孔不能指定孔底支承')
        observed = infer(spec['near'], spec['far'], correction, extent)
    limits = bounds(obj['diameter'], True)
    lo, hi = map(Fraction, observed['diameter'])
    require(limits[0] <= lo and hi <= limits[1],
            f'{name} 双球反算孔径 {fmt(lo)} 至 {fmt(hi)} mm 超出本序范围')
    return dict(feature=name, datum=datum, end=planes[datum], inferred=observed,
                limits=pair(limits), wall=pair(extent), contact=spec['contact'],
                contact_verified=False, released=False, **options)


def bind(record, measured, envelope):
    key = record['feature']
    axis = record['end'][1]
    extent = envelope[axis]
    length = number(extent[1])-number(extent[0])
    require(measured[key]['axis'] == axis, '量球检验方向与孔轴不一致')
    if 'seat' in record:
        flat = measured[key].get('flat_bottom')
        require(flat and flat['entry'] == record['end'], '实测未找到与检验面对应的完整平底')
        length = number(flat['depth'])
    ideal = _ideal(record, measured[key]['diameter'], length)
    return dict(record, model=ideal)


def on_paper(record, openings, depth_edges=None):
    """Associate depth origins with the correct model rim, including a rear reference."""
    from process_compare import AXES
    hits = [o for o in openings if o['feature'] == record['feature']]
    require(len(hits) == 1 and hits[0]['shared_cylinder'], '双球检验缺少唯一的完整孔壁证据')
    o = hits[0]
    direction = record['end']
    require(direction[1] == o['entry'][1], '检验方向与原生孔口轴向不符')
    front = direction == o['entry']
    origin = o['mouth_center' if front else 'exit_center']
    reference = number(origin[AXES.index(direction[1])])
    extra = {}
    if 'seat' in record:
        edge = (depth_edges or {}).get(record['feature'])
        require(front and edge and edge['form'] == 'flat_bottom' and edge['view'] != o['view']
                and edge['faces'] == o.get('floor_faces') and edge['depth_mm'] == o.get('depth_mm'),
                '孔底支承须与侧视图实际终止圆边一致')
        length = number(o['depth_mm'])
        extra.update(seat=record['seat'], depth_view=edge['view'], floor_center=o['floor_center'],
                     needs_review=edge['needs_review'])
    else:
        require('wall_mm' in o, '未找到直通孔另一端')
        length = number(o['wall_mm'])
    ideal = _ideal(record, o['diameter_mm'], length)
    require(ideal == record['model'], '实际孔口直径或轴向长度改变了量球核对结果')
    sign = -1 if direction[0] == '+' else 1
    stations = [pair(sorted(reference+sign*Fraction(v) for v in depths))
                for depths in record['inferred']['center_depths']]
    return dict(feature=record['feature'], datum=record['datum'], end=direction,
                reference_rim='mouth' if front else 'exit', origin=origin,
                center_stations=stations, view=o['view'], model=ideal,
                contact_verified=False, released=False, **extra)
