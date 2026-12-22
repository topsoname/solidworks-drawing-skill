"""Check parallel straight slots with true semicircular ends in a common frame."""
from fractions import Fraction
from itertools import product
from typing import NamedTuple

from process_chain import (bounds, fields, interval_add, interval_sub, pair,
                           require, sqrt_interval)


class _Slot(NamedTuple):
    a: Fraction  # abscissa of first center
    b: Fraction  # abscissa of last center
    r: Fraction


def _range(values):
    values = list(values)
    return min(values), max(values)


def _read(row):
    fields(row, ('start_mm', 'start_at', 'length_mm', 'length_basis',
                 'width_mm', 'axis_y_mm', 'depth_mm'))
    ref = row['start_at']
    require(ref in ('tip', 'center', 'midpoint', 'last_center', 'end_tip'),
            '明确定位点是槽中点、哪端圆心或哪端极点')
    ends = ('centers', 'center_to_tip', 'overall')
    require(row['length_basis'] in ends, '明确长度是圆心距、左圆心至右极点或全长')
    n = ends.index(row['length_basis'])
    samples = []
    xs = set(bounds(row['start_mm']))
    lengths = set(bounds(row['length_mm'], True))
    widths = set(bounds(row['width_mm'], True))
    for x, length, width in product(xs, lengths, widths):
        r = width/2
        distance = length - n*r
        require(distance > 0, '两圆心须始终有正间距')
        # Length and width occur on both sides of a midpoint. Keep one
        # realization for both ends, including when the right end is located.
        offset = dict(tip=-r, center=0, midpoint=distance/2,
                      last_center=distance, end_tip=distance+r)[ref]
        a = x-offset
        samples.append(_Slot(a, a+distance, r))
    return samples, bounds(row['axis_y_mm']), bounds(row['depth_mm'], True)


def _geometry(points):
    def span(fn):
        return pair(_range(fn(p) for p in points))

    return dict(start_tip_mm=span(lambda p: p.a-p.r),
                first_center_mm=span(lambda p: p.a),
                midpoint_mm=span(lambda p: (p.a+p.b)/2),
                last_center_mm=span(lambda p: p.b),
                end_tip_mm=span(lambda p: p.b+p.r),
                center_distance_mm=span(lambda p: p.b-p.a),
                overall_mm=span(lambda p: p.b-p.a+2*p.r))


def _ends(combos, dy, first):
    """Range of differences of supporting lines over one half-circle.

    For fixed outward unit normal, support is linear in the input dimensions.
    Evaluate the box corners with each repeated radius intact. On a half-circle
    the normal either aligns with the displacement or stops at a side normal.
    """
    axial, all_angles = [], []
    for rough, final in combos:
        dr = final.r-rough.r
        dx = rough.a-final.a if first else final.b-rough.b
        axial.append(dr+dx)
        all_angles.extend((dr-sqrt_interval(min(0, dx)**2+dy**2)[1],
                           dr+sqrt_interval(max(0, dx)**2+dy**2)[1]))
    return _range(axial), _range(all_angles)


def _band(value):
    lo, hi = bounds(value)
    require(lo >= 0, '留量范围不能为负')
    return lo, hi


def _depths(plan, depth, final, issues):
    if 'through' in plan:
        data = plan['through']
        fields(data, ('thickness_mm', 'rough_exit_mm', 'finish_exit_mm'))
        plate = bounds(data['thickness_mm'], True)
        stages = {}
        for key, cut in (('rough', depth), ('finish', final)):
            lo, hi = _band(data[key+'_exit_mm'])
            actual = interval_sub(cut, plate)
            a, b = plate[1]+lo, plate[0]+hi
            stages[key] = dict(exit_mm=pair(actual),
                               common_depth_mm=pair((a, b)) if a <= b else None)
            if actual[0] < lo:
                issues.append(key+'_exit_min')
            if actual[1] > hi:
                issues.append(key+'_exit_max')
        return dict(scope='plan_envelope_and_exit', through=stages)
    remaining = interval_sub(depth, _band(plan['entry_stock_mm']))
    bottom = interval_sub(final, remaining)
    lo, hi = _band(plan['bottom_stock_mm'])
    if remaining[0] <= 0:
        issues.append('slot_lost')
    if bottom[0] < lo or bottom[1] > hi:
        issues.append('bottom')
    return dict(scope='plan_envelope_and_floor', bottom_stock_mm=pair(bottom),
                depth_after_facing_mm=pair(remaining))


def round_slot(plan):
    extra = ('through',) if 'through' in plan else ('entry_stock_mm', 'bottom_stock_mm')
    fields(plan, ('kind', 'units', 'rough', 'finish', 'wall_stock_mm') + extra,
           ('side_stock_mm', 'start_stock_mm', 'end_stock_mm'))
    require(plan['kind'] == 'round_slot' and plan['units'] == 'mm', '圆头直槽使用毫米')
    r, y, depth = _read(plan['rough'])
    f, Y, final = _read(plan['finish'])
    require(max(p.a for p in r+f) < min(p.b for p in r+f),
            '粗精两序直边须有确定的公共区段')
    dy = interval_sub(Y, y)
    offset = max(map(abs, dy))
    combos = list(product(r, f))
    step = _range(q.r-p.r for p, q in combos)
    minus, plus = interval_sub(step, dy), interval_add(step, dy)
    left, start = _ends(combos, offset, True)
    right, end = _ends(combos, offset, False)
    walls = _range(start+end)

    issues = []
    lo, hi = _band(plan['wall_stock_mm'])
    if walls[0] < lo:
        issues.append('wall_min')
    if walls[1] > hi:
        issues.append('wall_max')
    heights = _depths(plan, depth, final, issues)
    for key, span in (('start', left), ('end', right), ('side', _range(minus+plus))):
        field = key+'_stock_mm'
        if field in plan:
            lo, hi = _band(plan[field])
            if span[0] < lo or span[1] > hi:
                issues.append(key)
    return dict(kind='round_slot', units='mm', **heights,
                rough=_geometry(r), finish=_geometry(f),
                start_stock_mm=pair(left), end_stock_mm=pair(right),
                minus_y_stock_mm=pair(minus), plus_y_stock_mm=pair(plus),
                start_bounds_mm=pair(start), end_bounds_mm=pair(end),
                wall_bounds_mm=pair(walls), feasible=not issues,
                status='hold' if issues else 'review_only', issues=issues,
                applied=False, approved=False, released=False)
