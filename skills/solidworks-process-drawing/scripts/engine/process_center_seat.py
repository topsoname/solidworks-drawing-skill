"""Ideal coaxial center seat and matching truncated cone after an end-face cut."""
from fractions import Fraction

from process_chain import bounds, fields, number, pair, require
from process_point import point_height_lower, point_height_upper


def _run(delta, angle):
    """Signed axial projection of a diameter difference, rounded outwards."""
    radius = abs(delta)/2
    lo, hi = point_height_lower(radius, angle), point_height_upper(radius, angle)
    return (lo, hi) if delta >= 0 else (-hi, -lo)


def _span(a, b, angle):
    return _run(a[0]-b[1], angle)[0], _run(a[1]-b[0], angle)[1]


def center_seat(spec):
    fields(spec, ('method', 'units', 'socket', 'center', 'trim', 'min_seat',
                  'min_tip_clearance', 'min_back_clearance'))
    require(spec['method'] == 'center_seat' and spec['units'] == 'mm', '中心孔核对仅支持毫米')
    hole, nose = spec['socket'], spec['center']
    fields(hole, ('mouth', 'pilot', 'full_depth', 'included_deg'))
    fields(nose, ('end', 'back', 'included_deg'))
    mouth = bounds(hole['mouth'], True)
    pilot = bounds(hole['pilot'], True)
    depth = bounds(hole['full_depth'], True)
    end, back = bounds(nose['end']), bounds(nose['back'], True)
    angle, other = number(hole['included_deg']), number(nose['included_deg'])
    require(0 < angle < 180 and 0 < other < 180, '中心孔与顶尖须分别给出有效的锥顶全角')
    require(mouth[0] > pilot[1], '原锥孔大径须大于底孔直径')
    require(end[0] >= 0 and end[1] < back[0], '顶尖端径非负，且须小于后端直径')
    trim = bounds(spec['trim'])
    require(trim[0] >= 0, '端面去量须从原孔口起算且非负')
    seat, tip_gap, back_gap = (number(spec[k]) for k in
                               ('min_seat', 'min_tip_clearance', 'min_back_clearance'))
    require(min(seat, tip_gap, back_gap) > 0, '贴合轴长和两端净空均需给出正的要求')
    result = dict(method='center_seat', scope='matched_simple_cones_only', units='mm',
                  approved=False, released=False, applied=False, trim_window=None)
    if angle != other:
        return dict(result, status='hold', issues=['angle_mismatch'],
                    reason='中心孔和顶尖全角不同，不能按整段锥面贴合核算')

    throat = _span(mouth, pilot, angle)
    tip_at = _span(mouth, end, angle)
    # Both the tip position and the full-diameter end use the ORIGINAL face.
    tip_clear = depth[0]-tip_at[1], depth[1]-tip_at[0]
    back_setback = _span(back, mouth, angle)
    back_clear = back_setback[0]+trim[0], back_setback[1]+trim[1]

    # The small end of the overlap is limited by either the throat or the tip.
    # Subtracting two positions involving the same mouth must cancel its size.
    stop = tuple(max(a, b) for a, b in zip(pilot, end))
    to_face = _span(mouth, stop, angle)
    to_back = _span(back, stop, angle)
    contact = (max(0, min(to_face[0]-trim[1], to_back[0])),
               max(0, min(to_face[1]-trim[0], to_back[1])))
    issues = []
    if depth[0] <= throat[1]:
        issues.append('pilot_length')
    if tip_clear[0] < tip_gap:
        issues.append('tip_clearance')
    low = max(Fraction(0), back_gap-back_setback[0])
    high = to_face[0]-seat
    if not issues and low <= high and to_back[0] >= seat:
        result['trim_window'] = pair((low, high))
    if back_clear[0] < back_gap:
        issues.append('back_clearance')
    if contact[0] < seat:
        issues.append('seat_length')

    labels = dict(pilot_length='不能保证锥面之后还有直孔',
                  tip_clearance='顶尖端部至底孔全径终点的轴向净空不足',
                  back_clearance='顶尖锥段后端至新端面的轴向净空不足',
                  seat_length='不能保证所需的锥面轴向重合长度')
    return dict(result, status='hold' if issues else 'review_only',
                issues=issues, reason='，'.join(labels[x] for x in issues),
                throat_at=pair(throat), tip_at=pair(tip_at),
                tip_clearance=pair(tip_clear), back_clearance=pair(back_clear),
                axial_overlap=pair(contact), trim=pair(trim))
