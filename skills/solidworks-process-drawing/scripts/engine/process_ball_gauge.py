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


def check(spec, state, controls, planes, inspect_from, spans):
    fields(spec, ('feature', 'from', 'contact', 'near', 'far'), ('zero_correction',))
    name, datum = identifier(spec['feature']), identifier(spec['from'])
    require(spec['contact'] == 'opposed_in_diameter', '需确认两球相切且在同一轴截面抵住相对孔壁')
    obj = state.get(name, {})
    require(name in controls and obj.get('kind') == 'hole' and
            all(m in ('drill', 'ream', 'bore', 'grind_id') for m in controls[name]),
            '双球法仅核对本序钻、铰、镗或磨削的孔')
    require(obj['end'] == 'through' and 'counterbore' not in obj and 'thread' not in obj
            and not any(x.get('bore') == name for x in state.values()), '双球法需要完整单层直通孔')
    require(datum in inspect_from and datum in planes and obj['entry'] in planes and
            planes[datum][1] == planes[obj['entry']][1] and datum in spans,
            '双球读数需从已指定的检验端面起算并核对对面距离')
    correction = bounds(spec.get('zero_correction', [0, 0]))
    observed = infer(spec['near'], spec['far'], correction, spans[datum])
    limits = bounds(obj['diameter'], True)
    lo, hi = map(Fraction, observed['diameter'])
    require(limits[0] <= lo and hi <= limits[1],
            f'{name} 双球反算孔径 {fmt(lo)} 至 {fmt(hi)} mm 超出本序范围')
    return dict(feature=name, datum=datum, end=planes[datum], inferred=observed,
                limits=pair(limits), wall=pair(spans[datum]), contact=spec['contact'],
                contact_verified=False, released=False)


def bind(record, measured, envelope):
    key = record['feature']
    axis = record['end'][1]
    extent = envelope[axis]
    length = number(extent[1])-number(extent[0])
    require(measured[key]['axis'] == axis, '量球检验方向与孔轴不一致')
    ideal = predict(measured[key]['diameter'], record['inferred']['balls'], length)
    return dict(record, model=ideal)


def on_paper(record, openings):
    """Associate depth origins with the correct model rim, including a rear reference."""
    from process_compare import AXES
    hits = [o for o in openings if o['feature'] == record['feature']]
    require(len(hits) == 1 and hits[0]['shared_cylinder'], '双球检验缺少唯一的贯通孔壁证据')
    o = hits[0]
    direction = record['end']
    require(direction[1] == o['entry'][1], '检验方向与原生孔口轴向不符')
    front = direction == o['entry']
    origin = o['mouth_center' if front else 'exit_center']
    reference = number(origin[AXES.index(direction[1])])
    ideal = predict(o['diameter_mm'], record['inferred']['balls'], number(o['wall_mm']))
    require(ideal == record['model'], '实际孔口直径或轴向长度改变了量球核对结果')
    sign = -1 if direction[0] == '+' else 1
    stations = [pair(sorted(reference+sign*Fraction(v) for v in depths))
                for depths in record['inferred']['center_depths']]
    return dict(feature=record['feature'], datum=record['datum'], end=direction,
                reference_rim='mouth' if front else 'exit', origin=origin,
                center_stations=stations, view=o['view'], model=ideal,
                contact_verified=False, released=False)
