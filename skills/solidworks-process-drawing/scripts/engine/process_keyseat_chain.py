"""Close bound keyseat chains without counting the same floor or cylinder twice."""
from collections import defaultdict
from fractions import Fraction

from process_chain import bounds, fmt, number, pair, require, spread


def _cut(slot, k_d, k_f):
    """Contribution k_d*D0 + k_f*F0 at the instant the floor was made."""
    diam = bounds(slot['at_diameter'])
    if 'vee_setting' in slot:
        from process_vee import _centers
        v = slot['vee_setting']
        angles, height = bounds(v['included_deg']), bounds(v['height'])
        # For fixed angle the expression is linear in D. For fixed D it
        # is monotone in the angle. Enclose the sine at each corner.
        values = [k_d*d + k_f*(h-c) for d in diam for h in height
                  for c in _centers((d, d), angles)]
    else:
        # An internal slot is controlled across its bore. An external one
        # can be controlled from either tangent of its original shaft.
        sign = -1 if slot.get('original_measure') == 'depth' else 1
        values = [k_d*d + k_f*sign*(m-d/2)
                  for d in diam for m in bounds(slot['original'])]
    return min(values), max(values)


def _group(key, cylinder, names, coefficients, bind, before, after):
    slot = after[key]
    factors = defaultdict(Fraction)
    ranges = {'width': bounds(slot['width'])}
    for name in names:
        phase, feature, measure = bind[name]
        state = before if phase == 'incoming' else after
        diameter = state[cylinder]['diameter']
        # Every supported diameter change needs positive stock. Thus an
        # unchanged interval on this very cylinder denotes the same cut.
        if diameter == slot['at_diameter']:
            station = 'original'
        elif cylinder in before and diameter == before[cylinder]['diameter']:
            station = 'before'
        else:
            station = 'after'
        ranges[station] = bounds(diameter)
        k = coefficients[name]
        if feature == cylinder:
            factors[station] += k
        elif measure == 'width':
            factors['width'] += k
        else:
            require(measure in ('depth', 'across_shaft', 'across_bore', 'axis_to_floor'),
                    '槽尺寸引用无效')
            # Span = R + F for both. Shaft depth = R - F, bore depth = F - R.
            # All readings use the same displacement of the untouched floor.
            if measure != 'axis_to_floor':
                factors[station] += -k/2 if measure == 'depth' and 'bore' in slot else k/2
            factors[phase] += -k if measure == 'depth' and 'shaft' in slot else k

    old = factors.pop('incoming', Fraction(0))
    new = factors.pop('outgoing', Fraction(0))
    initial = factors.pop('original', Fraction(0))
    x, y = _cut(slot, initial, old+new)
    previous = number(before.get(key, {}).get('offset_sum', 0))
    extra = number(slot['offset_sum'])-previous
    require(extra >= 0, '累计槽底偏移不应减少')
    # Earlier errors move both readings together. Only this operation
    # contributes to a difference of the two axis-to-floor distances.
    movement = abs(old+new)*previous + abs(new)*extra
    lo, hi = spread(factors, ranges)
    total = x+lo-movement, y+hi+movement
    record = dict(cylinder=cylinder, links=names, cut_diameter_factor=fmt(initial),
                  original_floor_factor=fmt(old+new), new_shift_factor=fmt(new),
                  shift_allowance=fmt(movement), contribution=pair(total))
    return total, record


def evaluate(coefficients, ranges, bind, before, after, records):
    remaining = dict(coefficients)
    low = high = Fraction(0)
    for key, slot in after.items():
        if slot['kind'] != 'keyseat':
            continue
        cylinder = slot.get('shaft', slot.get('bore'))
        names = [name for name, (_, obj, measure) in bind.items()
                 if obj == key or (obj == cylinder and measure == 'diameter')]
        if len(names) < 2 or not any(bind[n][1] == key for n in names):
            continue
        (a, b), records[key] = _group(key, cylinder, names, coefficients, bind, before, after)
        for name in names:
            require(name in remaining, '多个槽共用同一圆柱，需要另核测量关系')
            del remaining[name]
        low, high = low+a, high+b
    lo, hi = spread(remaining, ranges)
    return low+lo, high+hi
