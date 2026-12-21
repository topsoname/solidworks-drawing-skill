"""Xbar-S limits for equal subgroups of independent normal measurements."""
from fractions import Fraction
from functools import lru_cache
from math import ceil, floor

from process_chain import PI_INTERVAL, fmt, pair, sqrt_interval


def _root(lo, hi):
    return sqrt_interval(lo)[0], sqrt_interval(hi)[1]


@lru_cache(maxsize=64)
def _factors(n):
    """Enclose c4(n)² via the gamma recurrence before taking square roots."""
    a, b = PI_INTERVAL
    if n % 2:
        low, high = a/4, b/4
    else:
        low, high = 2/b, 2/a
    ratio = Fraction(1)
    for k in range(3 if n % 2 else 2, n, 2):
        ratio *= Fraction(k*k, k*k-1)
    low, high = low*ratio, high*ratio
    c4 = _root(low, high)
    a3 = _root(9/(n*high), 9/(n*low))
    u, v = _root(9/high-9, 9/low-9)
    return c4, a3, (max(0, 1-v), max(0, 1-u)), (1+u, 1+v)


def _multiply(a, b):
    # Both intervals are non-negative.
    return a[0]*b[0], a[1]*b[1]


def _table(factor):
    """Enclose the factor rounded to three decimals for a sensitivity check."""
    return tuple(Fraction(floor(x*1000+Fraction(1, 2)), 1000) for x in factor)


def _display(bounds):
    """Short outward decimals for irrational quotients, retaining small magnitudes."""
    lo, hi = bounds
    places = max((len(str(v.denominator))-len(str(abs(v.numerator))) for v in bounds if v), default=0)
    k = 10**(12+max(0, places))
    return pair((Fraction(floor(lo*k), k), Fraction(ceil(hi*k), k)))


def _compare(readings, low, high, table_low, table_high):
    signals, sensitive = [], []
    for i, (a, b) in enumerate(readings, 1):
        certain = b < low[0] or a > high[1]
        possible = a < low[1] or b > high[0]
        rounded = b < table_low[0] or a > table_high[1]
        rounded_possible = a < table_low[1] or b > table_high[0]
        if certain:
            signals.append(i)
        if certain != possible or certain != rounded or certain != rounded_possible:
            sensitive.append(i)
    return signals, sensitive


def s_chart(means, variances, n, baseline):
    """Keep unrounded sample deviations and compare to both full and table factors."""
    values = [sqrt_interval(v) for v in variances]
    c4, a3, b3, b4 = _factors(n)
    if baseline:
        reference, center, s, tail = baseline
        sbar = s, s
    else:
        center = sum(means)/len(means)
        sbar = tuple(sum(side)/len(values) for side in zip(*values))
    sigma = sbar[0]/c4[1], sbar[1]/c4[0]
    factors = dict(c4=pair(c4), A3=pair(a3), B3=pair(b3), B4=pair(b4),
                   reference='NIST_c4', sensitivity_decimals=3)
    chart = dict(center_mm=fmt(center), mean_std_mm=_display(sbar), sigma_mm=_display(sigma),
                 factors=factors, preliminary=not baseline, mean_signals=[], mean_sensitive=[],
                 std_signals=[], std_sensitive=[])
    if baseline:
        chart.update(reference=reference, prior_points=len(tail))
    if not sbar[1]:
        chart['unavailable'] = 'zero_mean_std'
        return chart, center, sigma

    span, lower, upper = [_multiply(sbar, f) for f in (a3, b3, b4)]
    tspan, tlow, thigh = [_multiply(sbar, _table(f)) for f in (a3, b3, b4)]
    chart.update(lcl_mm=_display((center-span[1], center-span[0])),
                 ucl_mm=_display((center+span[0], center+span[1])),
                 std_lcl_mm=_display(lower), std_ucl_mm=_display(upper))
    distances = [(d, d) for d in (abs(x-center) for x in means)]
    zero = (0, 0)
    chart['mean_signals'], chart['mean_sensitive'] = _compare(distances, zero, span, zero, tspan)
    chart['std_signals'], chart['std_sensitive'] = _compare(values, lower, upper, tlow, thigh)
    return chart, center, sigma
