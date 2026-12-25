"""A single fixed tool setting relative to a round locating pin, one coordinate at a time."""
from process_chain import bounds, fields, fmt, identifier, interval_sub, inverse, number, pair, require
from process_fixture import vector
from process_projection import DIRECTIONS


def _nominal(base, work, controls, after, planes, direction):
    require(after is not None and controls[work] == ['drill'], '对刀核对需本序单独钻制新孔')
    hole = after[work]
    require(hole['kind'] == 'hole' and 'xy' in hole and 'xy' in base, '须给定位孔和本序孔的轴心坐标')
    axis = planes.get(base['entry'], '')[1:]
    require(axis and axis == planes.get(hole['entry'], '')[1:], '两孔须明确入口且轴线平行')
    require(direction in DIRECTIONS and direction[1] != axis, '量取方向须沿孔口平面内的模型坐标轴')
    index = 'XYZ'.replace(axis, '').index(direction[1])
    origin, tool = (vector(obj['xy'], 2) for obj in (base, hole))
    distance_squared = sum((x-y)**2 for x, y in zip(origin, tool))
    radii_sum = sum(bounds(obj['diameter'], True)[1] for obj in (base, hole))/2
    require(distance_squared > radii_sum**2, '名义轴位下两孔最大轮廓不能相交或相切')
    return (tool[index]-origin[index]) * (1 if direction[0] == '+' else -1)


def setting(spec, base, work, controls, after, planes, displacement):
    fields(spec, ('direction', 'nominal', 'deviations', 'error'), ('value',))
    direction = identifier(spec['direction'])
    nominal = _nominal(base, work, controls, after, planes, direction)
    require(number(spec['nominal']) == nominal, '有向孔距与本序两孔在指定方向的坐标差不符')
    deviations, error = bounds(spec['deviations']), bounds(spec['error'])
    target = tuple(nominal+x for x in deviations)
    # x(work hole) - x(locating hole) = setting + cutter error - pin displacement.
    # A size check concerns the whole signed interval, not just its width.
    net = interval_sub(error, displacement)
    guaranteed, _ = inverse(1, net, target)
    excess = (net[1]-net[0])-(target[1]-target[0])
    require(guaranteed is not None, f'给定定位和对刀误差下无法保证全批孔距，超出公差宽度 {fmt(excess)} mm')
    lo, hi = guaranteed
    result = dict(direction=direction, nominal=fmt(nominal), deviations=pair(deviations),
                  error=pair(error), target=pair(target), net=pair(net), setting_window=pair(guaranteed),
                  scope='one_coordinate_only', released=False)
    if 'value' in spec:
        value = number(spec['value'])
        realized = tuple(value+x for x in net)
        require(lo <= value <= hi, f'对刀值 {fmt(value)} mm 得到孔距 {fmt(realized[0])}～{fmt(realized[1])} mm，'
                f'超出 {fmt(target[0])}～{fmt(target[1])} mm，允许设定 {fmt(lo)}～{fmt(hi)} mm')
        result.update(value=fmt(value), hole_spacing=pair(realized),
                      lower_margin=fmt(value-lo), upper_margin=fmt(hi-value))
    return result
