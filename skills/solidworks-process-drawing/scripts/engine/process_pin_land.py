"""One-direction insertion of a relieved locator with two symmetric circular lands."""
from fractions import Fraction
from math import ceil, floor

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval


def land_contact(hole_min, pin_max, width, travel, round_allowance):
    """Test the endpoint x=±width/2 of the circular land, along the span axis."""
    remaining = max(Fraction(), travel-round_allowance)
    diameter2 = hole_min**2-4*remaining*(remaining+width)
    return remaining, diameter2, pin_max**2 <= diameter2


def _capacity(hole_min, pin_max, width, round_allowance):
    # Rationalize the root to retain relative precision for almost equal diameters.
    delta = hole_min**2-pin_max**2
    if not delta:
        return round_allowance, round_allowance
    roots = sqrt_interval(width**2+delta)
    lo, hi = (delta/(2*(root+width)) for root in reversed(roots))
    if lo == hi:
        return round_allowance+lo, round_allowance+hi
    scale = 10**max(19, 13+len(str(lo.denominator))-len(str(lo.numerator)))
    return (round_allowance+Fraction(floor(lo*scale), scale),
            round_allowance+Fraction(ceil(hi*scale), scale))


def _shift(mismatch, available, fits_centered):
    """Inner bounds for a uniform change to the fixture span, preserving its width."""
    if not fits_centered:
        return None
    lo, hi = mismatch
    # Even when the lower root enclosure is too tight, the exact squared
    # test at the minimax center still certifies this one point.
    center = (lo+hi)/2
    return pair((min(center, hi-available), max(center, lo+available)))


def pin_land(data):
    """Only the specified axial section and alignment, never a fixture approval."""
    fields(data, ('method', 'basis', 'units', 'reference', 'hole_pitch', 'pin_pitch',
                  'diamond_hole', 'diamond_diameter', 'land_width'),
           ('round_hole', 'round_diameter', 'pitch_reserve'))
    require(data['method'] == 'pin_land' and data['units'] == 'mm', '销距与直径须用 mm')
    ref = data['reference']
    require(ref in ('plane', 'round'), '须区分固定实面和自由圆销')
    require(all((k in data) == (ref == 'round') for k in ('round_hole', 'round_diameter')),
            '只有自由圆销定位时才需同时给圆销与圆孔的直径')
    hp, pp = (bounds(data[k], True) for k in ('hole_pitch', 'pin_pitch'))
    hole, pin = (bounds(data[k], True) for k in ('diamond_hole', 'diamond_diameter'))
    width = number(data['land_width'])
    reserve = number(data.get('pitch_reserve', 0))
    require(0 < width < pin[0], '削边销有效圆弧带宽无效')
    require(reserve >= 0, '沿距向的额外让位量不能为负')
    mismatch = hp[0]-pp[1], hp[1]-pp[0]
    worst = max(map(abs, mismatch))
    offset = worst+reserve
    gaps = dict(diamond=hole[0]-pin[1])
    if ref == 'round':
        first, locator = (bounds(data[k], True) for k in ('round_hole', 'round_diameter'))
        gaps['round'] = first[0]-locator[1]
    report = dict(method='pin_land', basis=identifier(data['basis']), units='mm',
                  reference=ref, status='hold', released=False, signed_mismatch=pair(mismatch),
                  worst_mismatch=fmt(worst), pitch_reserve=fmt(reserve), required=fmt(offset),
                  min_diametral_gaps={k: fmt(g) for k, g in gaps.items()},
                  scope='ideal_symmetric_circular_lands_along_span')
    if any(g < 0 for g in gaps.values()):
        return dict(report, finding='diametral_interference_possible')
    base = gaps.get('round', Fraction())/2
    args = hole[0], pin[1], width
    u, limit2, fits = land_contact(*args, offset, base)
    _, _, bare = land_contact(*args, worst, base)
    center = sum(mismatch)/2
    spread = (mismatch[1]-mismatch[0])/2
    _, _, centered = land_contact(*args, spread+reserve, base)
    capacity = _capacity(*args, base)
    limit = (hole[0]**2-pin[1]**2)/(4*u)-u if u else None
    tangency = pair(sqrt_interval(limit2)) if limit2 > width**2 else None
    # Keep decimal endpoints whose fit was proven by the exact contact test.
    certified = [t for t, ok in ((worst, bare), (offset, fits), (spread+reserve, centered)) if ok]
    capacity = max([capacity[0], *certified]), capacity[1]
    available = capacity[0]-reserve
    report.update(
        finding='fits_with_reserve' if fits else 'reserve_shortfall' if bare else 'land_interference_possible',
        status='review_only' if fits else 'hold', fits_without_reserve=bare,
        round_allowance=fmt(base), required_at_land=fmt(u), land_width=fmt(width),
        limit_width_by_pitch=fmt(limit) if u else None,
        tangency_diameter=tangency, capacity=pair(capacity),
        pitch_margin=pair((v-offset for v in capacity)),
        full_round_capacity=fmt(base+gaps['diamond']/2),
        center_shift=fmt(center), centered_mismatch=fmt(spread),
        shift_alone_sufficient=centered,
        guaranteed_pin_pitch_shift=_shift(mismatch, available, centered))
    return report
