"""Static access and blind-hole geometry checks. No toolpath output."""
from itertools import product

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval
from process_drill_web import drill_web


def _offset(radius, lip, orbit, side, up):
    """Enclose the greatest separation along the major arc below the lip.

    The cutter centre travels on a circle of radius orbit. The farthest
    direction is opposite the pilot centre, unless the opening removes it.
    In that case the more distant lip endpoint governs instead.
    """
    norm2 = side**2+up**2
    h = lip/radius
    if up >= 0 or up**2 <= h*h*norm2:
        return tuple(orbit+v for v in sqrt_interval(norm2)), 'opposite'
    k = norm2+orbit**2-2*orbit*up*h
    lo, hi = sqrt_interval(1-h*h)
    factor = 2*orbit*abs(side)
    return (sqrt_interval(k+factor*lo)[0], sqrt_interval(k+factor*hi)[1]), 'lip'


def _sweep(radius, lip, cutter_radius, side, up):
    # A larger lip extends the arc. At fixed lip the greatest displacement
    # increases with R: even at an endpoint (R-r)h/R and
    # (R-r)sqrt(1-(h/R)^2) both increase. Distance is convex in the pilot
    # centre, hence it suffices to check the four corners of its rectangle.
    extent = radius[1]-cutter_radius[0]
    results = [_offset(radius[1], lip[1], extent, x, y) for x, y in product(side, up)]
    upper, at = max(results, key=lambda t: t[0][1])
    interval = max(v[0] for v, _ in results), upper[1]
    return interval, at


def _nonnegative(spec, key):
    n = number(spec.get(key, 0))
    require(n >= 0, '指定的最小净距不能小于零')
    return n


def _radial(value):
    lo, hi = bounds(value, True)
    return lo/2, hi/2


def undercut(spec):
    fields(spec, ('method', 'passage', 'arc', 'cutter'), ('min_radial_gap', 'min_axial_gap'))
    require(spec['method'] == 'undercut', '需要明确的圆弧侧铣方式')
    guide, arc, cutter = (spec[k] for k in ('passage', 'arc', 'cutter'))
    fields(guide, ('state', 'diameter', 'length', 'side', 'up'))
    state = identifier(guide['state'])
    require(state in ('plain', 'before_tap', 'threaded'), '需注明通道是光孔、攻丝前底孔还是已攻丝')
    fields(arc, ('radius', 'lip_height', 'first_face', 'tip_depth'))
    fields(cutter, ('head_diameter', 'head_width', 'neck_diameter', 'neck_length', 'shank_diameter'),
           ('stickout',))
    hole, head, neck, shank = [_radial(v) for v in (guide['diameter'], cutter['head_diameter'],
                                                  cutter['neck_diameter'], cutter['shank_diameter'])]
    reach = bounds(guide['length'], True)
    side, up = bounds(guide['side']), bounds(guide['up'])
    radius, lip, first, tip = (bounds(arc[k], True) for k in ('radius', 'lip_height', 'first_face', 'tip_depth'))
    width, relief = bounds(cutter['head_width'], True), bounds(cutter['neck_length'], True)
    extension = bounds(cutter['stickout'], True) if 'stickout' in cutter else None
    radial, axial = (_nonnegative(spec, k) for k in ('min_radial_gap', 'min_axial_gap'))
    require(lip[1] < radius[0], '槽口须在圆心上方且低于圆顶')
    require(neck[1] < min(head[0], shank[0]), '需给出小于刀头及刀柄的缩颈直径')
    require(first[1] <= tip[0], '最大深入位置必须达到第一加工面')
    require(not extension or extension[0] >= width[1]+relief[1], '悬伸长度未包含刀头和刀颈')
    result = dict(method='undercut', units='mm', released=False, scope='straight_passage_only',
                  status='hold', feasible=False, passage_state=state,
                  min_radial_gap=fmt(radial), min_axial_gap=fmt(axial), stickout_checked=False)
    if state == 'threaded':
        return dict(result, reason='已攻丝，需另核有效净空与牙面保护，不能用光孔代算')
    if head[1] > radius[0]:
        return dict(result, reason='刀头半径可能超过成形半径')
    offset, limit = _sweep(radius, lip, head, side, up)
    near_gap = first[0]-reach[1]-width[1]
    entry = hole[0]-head[1]
    neck_gap = hole[0]-neck[1]-offset[1]
    shank_gap = hole[0]-shank[1]-offset[1]
    # The front tip is the axial origin on the tool. The shank begins one
    # head width and one neck length behind it. Keep track of the air gap
    # before the shank as an alternative to clearing the orbit radially.
    shank_back = width[0]+relief[0]-tip[1]
    opening = (2*sqrt_interval(radius[0]**2-lip[1]**2)[0],
               2*sqrt_interval(radius[1]**2-lip[0]**2)[1])
    result.update(opening_width=pair(opening), entry_head_gap=fmt(entry),
                  shift_space=fmt(near_gap), centered_shift_gap=fmt(near_gap/2),
                  max_center_offset=pair(offset),
                  limiting_direction=limit, neck_gap_lower=fmt(neck_gap),
                  shank_setback=fmt(shank_back), shank_gap_if_engaged_lower=fmt(shank_gap),
                  neck_length_threshold=fmt(max(0, tip[1]+axial-width[0])),
                  threshold_inclusive=axial > 0)
    problems = []
    if entry <= 0 or entry < radial:
        problems.append('沿孔轴直进的刀头净距不足')
    if near_gap <= 0 or near_gap < 2*axial:
        problems.append('孔后空间不足以让刀头完全通过再横移')
    if neck_gap <= 0 or neck_gap < radial:
        problems.append('圆弧进给时未能保证刀颈净距')
    if (shank_back <= 0 or shank_back < axial) and (shank_gap <= 0 or shank_gap < radial):
        problems.append('刀柄可能进入孔口且横移净距不足')
    if extension:
        holder_gap = extension[0]-tip[1]
        result.update(stickout_checked=True, holder_setback=fmt(holder_gap))
        if holder_gap <= 0 or holder_gap < axial:
            problems.append('夹头至入口的轴向净距不足')
    if problems:
        return dict(result, reason='，'.join(problems))
    return dict(result, feasible=True, status='review_only')


def access(spec):
    require(isinstance(spec, dict), '需要刀具或测头通过性参数')
    if spec.get('method') == 'keyway_exit':
        from process_keyway_exit import keyway_exit
        return keyway_exit(spec)
    if spec.get('method') == 'thread_relief':
        from process_thread_relief import thread_relief
        return thread_relief(spec)
    if spec.get('method') == 'groove_probe':
        from process_groove_probe import groove_probe
        return groove_probe(spec)
    if spec.get('method') == 'radial_blind':
        from process_radial_blind import radial_blind
        return radial_blind(spec)
    if spec.get('method') == 'flange_exit':
        from process_flange_exit import flange_exit
        return flange_exit(spec)
    if spec.get('method') == 'center_seat':
        from process_center_seat import center_seat
        return center_seat(spec)
    if spec.get('method') == 'orbit_chamfer':
        from process_orbit_chamfer import orbit_chamfer
        return orbit_chamfer(spec)
    if spec.get('method') == 'step_depth':
        from process_step_depth import step_depth
        return step_depth(spec)
    if spec.get('method') == 'blind_stops':
        from process_blind_stops import blind_stops
        return blind_stops(spec)
    if spec.get('method') == 'drill_web':
        return drill_web(spec)
    return undercut(spec)
