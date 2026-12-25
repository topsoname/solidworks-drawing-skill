"""Free circular diameters with user-specified mean linear expansion coefficients."""
from fractions import Fraction
from itertools import product
from math import ceil, floor

from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _temperatures(values):
    temperatures = bounds(values)
    require(temperatures[0] > number('-273.15'), '温度须高于绝对零度')
    return temperatures


def _allowed(rows):
    # Each row is a closed bound on a single diameter at the reference
    # temperature. The zero limit, if reached, is always excluded.
    lo, hi = max(a for a, b in rows), min(b for a, b in rows)
    if lo > hi or hi <= 0:
        return None
    # Give an inward grid illustration alongside the exact (often
    # non-terminating) bounds. It never enters the pass/fail check.
    first, last = max(1, ceil(lo*1000)), floor(hi*1000)
    grid = pair((Fraction(first, 1000), Fraction(last, 1000))) if first <= last else None
    return dict(min_mm=fmt(lo) if lo > 0 else None, max_mm=fmt(hi), whole_micron_limits_mm=grid)


def envelope(data, hole, shaft):
    """Use a common temperature or independent ranges; never mix the two."""
    fields(data, ('model', 'reference_c', 'hole', 'shaft', 'basis'), ('temperature_c', 'target_mm'))
    require(data['model'] == 'free_linear', '仅核对给定平均线膨胀系数的均匀自由变形')
    basis = identifier(data['basis'])
    ref = number(data['reference_c'])
    require(ref > number('-273.15'), '参考温度须高于绝对零度')
    require(hole[0] > 0 and shaft[0] > 0, '参考直径须为正数')
    shared = 'temperature_c' in data
    condition = dict(model='free_linear', basis=basis, reference_c=fmt(ref))
    if shared:
        common = _temperatures(data['temperature_c'])
        condition['temperature_c'] = pair(common)

    def member(role):
        row = data[role]
        fields(row, ('alpha_um_per_m_k',) if shared else ('alpha_um_per_m_k', 'temperature_c'))
        alpha = number(row['alpha_um_per_m_k'])
        condition[role] = dict(alpha_um_per_m_k=fmt(alpha))
        temps = common if shared else _temperatures(row['temperature_c'])
        if not shared:
            condition[role]['temperature_c'] = pair(temps)
        return [(t, 1+alpha*(t-ref)/1000000) for t in temps]

    h, s = member('hole'), member('shaft')
    target = None
    if 'target_mm' in data:
        target = bounds(data['target_mm'])
        condition['target_mm'] = pair(target)
    # At fixed temperature the signed difference is monotone in the
    # diameters. For a fixed pair of diameters it is affine in temperature.
    # The two shared endpoints or the four independent corners suffice.
    cases = []
    solve_h, solve_s = [], []
    for (ht, hf), (st, sf) in (zip(h, s) if shared else product(h, s)):
        require(min(hf, sf) > 0, '线膨胀后直径须为正，请核实温差及系数单位')
        h0, h1 = [x*hf for x in hole]
        s0, s1 = [x*sf for x in shaft]
        cases.append((h0-s1, h1-s0, ht, st, h0, h1, s0, s1))
        if target is not None:
            a, b = target
            solve_h.append(((a+s1)/hf, (b+s0)/hf))
            solve_s.append(((h1-b)/sf, (h0-a)/sf))

    def point(case, low):
        _, _, ht, st, h0, h1, s0, s1 = case
        return dict(hole_c=fmt(ht), shaft_c=fmt(st), hole_mm=fmt(h0 if low else h1),
                    shaft_mm=fmt(s1 if low else s0))

    low = min(cases, key=lambda c: c[0])
    high = max(cases, key=lambda c: c[1])
    result = dict(condition=condition, temperatures='shared' if shared else 'independent',
                  minimum=point(low, True), maximum=point(high, False), target_checked=target is not None,
                  scope='free_diameters_only', released=False)
    if target is not None:
        result['permitted_reference_diameter'] = dict(hole=_allowed(solve_h), shaft=_allowed(solve_s))
    return result, (low[0], high[1]), target
