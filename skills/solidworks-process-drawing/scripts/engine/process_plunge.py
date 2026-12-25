"""One radial form-tool stroke across cylindrical lands on the same blank."""
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from typing import Tuple

from process_chain import bounds, fields, fmt, identifier, interval_add, interval_sub, number, pair, require


Span = Tuple[Fraction, Fraction]


def _oriented(span, inside):
    # Increasing coordinates point AWAY from the stock, for both OD and ID.
    return (-span[1], -span[0]) if inside else span


def _radii(limits):
    lo, hi = bounds(limits, True)
    return lo/2, hi/2


def _shift(span, value):
    return span[0]+value, span[1]+value


def _fits(span, target):
    return target[0] <= span[0] and span[1] <= target[1]


@dataclass(frozen=True)
class _Land:
    name: str
    radius: Span
    cut: Span
    stock: Span
    required_cut: Span
    required_stock: Span

    def constraints(self):
        # cut grows with stroke, stock decreases. Never sort reversed bounds:
        # they mean even one requirement cannot cover its uncertainty.
        yield self.name, 'removal', self.required_cut[0]-self.cut[0], self.required_cut[1]-self.cut[1]
        yield self.name, 'stock', self.stock[1]-self.required_stock[1], self.stock[0]-self.required_stock[0]

    def review(self, stroke, inside):
        rough = _oriented(_shift(self.radius, -stroke), inside)
        cut, stock = _shift(self.cut, stroke), _shift(self.stock, -stroke)
        physical = rough[0] > 0 and cut[0] > 0
        result = dict(name=self.name, removal_mm=pair(cut), stock_mm=pair(stock),
                      removal_ok=_fits(cut, self.required_cut), stock_ok=_fits(stock, self.required_stock),
                      positive_radius_and_cut=physical)
        if physical:
            result['rough_diameter_mm'] = pair((2*rough[0], 2*rough[1]))
        return result


def _land(row, incoming, zero, follows, error, inside):
    fields(row, ('name', 'profile_mm', 'finish_diameter_mm', 'max_offset_mm', 'removal_mm', 'stock_mm'))
    name = identifier(row['name'])
    profile = _oriented(bounds(row['profile_mm']), inside)
    finish = _oriented(_radii(row['finish_diameter_mm']), inside)
    offset = number(row['max_offset_mm'])
    require(offset >= 0, '后序轴线的径向偏移上限不得为负')
    start = interval_add(zero, profile)
    require(_oriented(start, inside)[0] > 0, '零行程时各段刃口半径必须为正')
    radius = interval_sub(start, error)
    # With per-part touch-off the blank radius occurs twice in the cut
    # depth and cancels. It still propagates to the remaining stock.
    gap = (0, 0) if follows else interval_sub(incoming, zero)
    cut = interval_add(interval_sub(gap, profile), error)
    stock = interval_add(interval_sub(radius, finish), (-offset, offset))
    return _Land(name, radius, cut, stock, bounds(row['removal_mm'], True), bounds(row['stock_mm'], True))


def plunge(plan):
    fields(plan, ('kind', 'units', 'surface', 'blank_diameter_mm', 'zero', 'travel_mm',
                  'stroke_error_mm', 'step_mm', 'lands'), ('stroke_mm',))
    require(plan['kind'] == 'plunge' and plan['units'] == 'mm', '成形刀径向行程用 mm')
    require(plan['surface'] in ('outer', 'inner'), '明确外圆或内孔')
    inside = plan['surface'] == 'inner'
    incoming = _oriented(_radii(plan['blank_diameter_mm']), inside)
    follows = plan['zero'] == 'touch'
    if follows:
        zero = incoming
    else:
        fields(plan['zero'], ('radius_mm',))
        zero = _oriented(bounds(plan['zero']['radius_mm'], True), inside)
    travel = bounds(plan['travel_mm'])
    step = number(plan['step_mm'])
    require(travel[0] >= 0 and step > 0, '实际行程不得为负，设定步距须为正')
    error = bounds(plan['stroke_error_mm'])
    require(isinstance(plan['lands'], list) and plan['lands'], '至少需要一个实际切削的圆柱段')
    lands = [_land(row, incoming, zero, follows, error, inside) for row in plan['lands']]
    require(len(set(x.name for x in lands)) == len(lands), '切削段名称重复')
    limits = [(None, 'travel', max(0, travel[0]-error[0]), travel[1]-error[1])]
    for land in lands:
        limits.extend(land.constraints())
    low = max(a for _, _, a, _ in limits)
    high = min(b for _, _, _, b in limits)
    first, last = ceil(low/step), floor(high/step)
    feasible = first <= last
    result = dict(kind='plunge', units='mm', surface=plan['surface'], step_mm=fmt(step),
                  zero_basis='touch' if follows else 'fixed', feasible=feasible,
                  status='hold', approved=False, released=False,
                  constraints=[dict(land=name, kind=kind, at_least_mm=fmt(a), at_most_mm=fmt(b),
                                    limits_lower=a == low, limits_upper=b == high)
                               for name, kind, a, b in limits])
    if low <= high:
        result['continuous_mm'] = pair((low, high))
    if feasible:
        result['on_grid_mm'] = pair((first*step, last*step))
    else:
        result['reason'] = 'no_common_stroke' if low > high else 'no_grid_point'

    requested = 'stroke_mm' in plan
    if requested:
        stroke = number(plan['stroke_mm'])
        require(stroke >= 0, '待核对的行程不得为负')
    elif feasible:
        stroke = ((first+last)//2)*step
    else:
        return result

    actual = _shift(error, stroke)
    rows = [land.review(stroke, inside) for land in lands]
    on_grid = stroke % step == 0
    travel_ok = _fits(actual, travel)
    valid = on_grid and travel_ok and all(r['removal_ok'] and r['stock_ok']
                                          and r['positive_radius_and_cut'] for r in rows)
    require(valid == (on_grid and low <= stroke <= high), '成形刀行程回代不一致')
    result['trial'] = dict(basis='requested' if requested else 'example', applied=False,
                           stroke_mm=fmt(stroke), actual_mm=pair(actual), on_grid=on_grid,
                           travel_ok=travel_ok, lands=rows, within=valid)
    if valid:
        result['status'] = 'review_only'
    elif feasible:
        result['reason'] = 'requested_stroke_outside'
    return result
