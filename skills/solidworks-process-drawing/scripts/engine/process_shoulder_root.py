"""Straight seat and shoulder joined by one tangent concave quarter circle, in mm."""
from process_chain import (bounds, fields, fmt, identifier, interval_sub, number,
                           pair, require, sqrt_interval)


def _profile(row, sign):
    fields(row, ('seat_mm', 'shoulder_mm', 'face_z_mm', 'length_mm', 'radius_mm'))
    seat = bounds(row['seat_mm'], True)
    end = bounds(row['shoulder_mm'], True)
    z = bounds(row['face_z_mm'])
    length = bounds(row['length_mm'], True)
    r = bounds(row['radius_mm'])
    require(r[0] >= 0, '圆角半径不能为负')
    # Both coordinates increase into the free quadrant, for a shaft or a bore.
    base, rim = (sorted(sign*d/2 for d in values) for values in (seat, end))
    require(rim[0] > base[1], '台肩与配合圆的直径未按内外方向分开')
    return dict(base=base, rim=rim, z=z, length=length, radius=r, end=end)


def _overlap(first, last, axial, shift):
    """Each straight land must extend beyond both possible tangencies."""
    r1, r2 = first['radius'][1], last['radius'][1]
    l1, l2 = first['length'][0], last['length'][0]
    a = min(l1-r1, l2-r2, l1+axial[0]-r2, l2-axial[1]-r1)
    h1, h2 = first['rim'][0], last['rim'][0]
    b1, b2 = first['base'][1], last['base'][1]
    b = min(h1-b1-r1, h2-b2-r2, h1-b2-shift-r2, h2-b1-shift-r1)
    return a, b


def _signed_square(x):
    return x*abs(x)


def _extreme(a, b, delta, bound, side):
    """Extremize (a+delta)cos + (b+delta)sin - delta over the first quadrant."""
    x, y = a+delta, b+delta
    if side*x > 0 and side*y > 0:
        square = x*x+y*y
        values = sorted(side*v-delta for v in sqrt_interval(square))
        normal = abs(x), abs(y)
        # Decide against the exact limit, not the displayed square-root enclosure.
        within = side*(side*square-_signed_square(bound+delta)) <= 0
        region = 'arc'
    else:
        k = a if side*a >= side*b else b
        region = 'face' if k == a else 'seat'
        normal = (1, 0) if k == a else (0, 1)
        values = (k, k)
        within = side*(k-bound) <= 0
    return dict(stock_mm=pair(values), meets=within, region=region,
                normal_ratio=pair(normal), limit_mm=fmt(bound),
                axial_mm=fmt(a), radial_mm=fmt(b), radius_change_mm=fmt(delta))


def _catalog(spec, final, external):
    """Only the finished profile is checked against an explicit abutment table."""
    primary = 'shoulder_min_mm' if external else 'shoulder_max_mm'
    fields(spec, ('maker', 'designation', 'basis', 'radius_max_mm', primary),
           ('shoulder_min_mm', 'shoulder_max_mm'))
    info = {k: identifier(spec[k]) for k in ('maker', 'designation', 'basis')}
    limit = number(spec['radius_max_mm'])
    require(limit >= 0, '目录圆角上限不能为负')
    lo = number(spec['shoulder_min_mm']) if 'shoulder_min_mm' in spec else None
    hi = number(spec['shoulder_max_mm']) if 'shoulder_max_mm' in spec else None
    require((lo is None or lo > 0) and (hi is None or hi > 0)
            and (lo is None or hi is None or lo <= hi), '目录台肩直径极限无效')
    margins = dict(radius_max=limit-final['radius'][1])
    if lo is not None:
        margins['shoulder_min'] = final['end'][0]-lo
    if hi is not None:
        margins['shoulder_max'] = hi-final['end'][1]
    return dict(info, margins_mm={k: fmt(v) for k, v in margins.items()},
                issues=[k for k, v in margins.items() if v < 0])


def shoulder_root(plan):
    fields(plan, ('kind', 'units', 'basis', 'surface', 'face_normal', 'rough', 'finish',
                  'max_axis_shift_mm', 'stock_mm'), ('catalog',))
    require(plan['kind'] == 'shoulder_root' and plan['units'] == 'mm', '轴肩根部按毫米核对')
    require(plan['surface'] in ('outer', 'inner'), '明确外圆或内孔')
    require(plan['face_normal'] in ('+Z', '-Z'), '须给台肩指向配合段的轴向')
    external = plan['surface'] == 'outer'
    into_free = 1 if external else -1
    rough, finish = (_profile(plan[k], into_free) for k in ('rough', 'finish'))
    shift = number(plan['max_axis_shift_mm'])
    require(0 <= shift < min(abs(x) for x in rough['base']+rough['rim']),
            '轴线偏移须非负且小于粗件局部最小半径')
    stock = bounds(plan['stock_mm'])
    require(stock[0] >= 0, '最小留量不能为负')
    before, after = rough['z'], finish['z']
    axial = (interval_sub(before, after) if plan['face_normal'] == '+Z'
             else interval_sub(after, before))
    radial = interval_sub(interval_sub(rough['base'], finish['base']), (-shift, shift))
    delta = interval_sub(rough['radius'], finish['radius'])
    a, b = _overlap(rough, finish, axial, shift)
    issues = []
    out = dict(kind='shoulder_root', units='mm', basis=identifier(plan['basis']),
               scope='local_tangent_planes', surface=plan['surface'],
               face_normal=plan['face_normal'], axial_mm=pair(axial), radial_mm=pair(radial),
               common_axial_min_mm=fmt(a), common_radial_min_mm=fmt(b), issues=issues,
               status='hold', released=False, approved=False, applied=False)
    if 'catalog' in plan:
        out['catalog'] = _catalog(plan['catalog'], finish, external)
        if out['catalog']['issues']:
            issues.append('catalog')
    if a <= 0 or b <= 0:
        issues.append('tangent_extent')
    else:
        # c+s-1 >= 0: lower (upper) data jointly minimize (maximize) every gap.
        for i, key in enumerate(('minimum', 'maximum')):
            out[key] = _extreme(axial[i], radial[i], delta[i], stock[i], 2*i-1)
            if not out[key]['meets']:
                issues.append('stock_min' if i == 0 else 'stock_max')
    if not issues:
        out['status'] = 'review_only'
    return out
