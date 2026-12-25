"""Audit parallel-axis cylindrical stock at a fixed axis or on a supplied line grid.

A single candidate must satisfy every section. The placement grid and the
material envelopes are inputs. No datum, setup, axis or geometry is changed.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor, isqrt
from typing import Optional, Tuple

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval
from process_radial_chart import radial_stock


def _point(value):
    require(isinstance(value, list) and len(value) == 2, '需要同一横截面坐标系中的两个分量')
    return tuple(map(number, value))


def _distance2(a, b):
    return sum((x-y)**2 for x, y in zip(a, b))


def _distance_band(d2, limit):
    """Refine the display only if rounding would obscure the exact decision."""
    lo, hi = sqrt_interval(d2)
    scale = 1
    while lo != hi and lo <= limit <= hi:
        scale *= 10**12
        base = isqrt(floor(d2*scale**2))
        lo, hi = Fraction(base, scale), Fraction(base+1, scale)
    return lo, hi


def _error(value):
    x = number(value)
    require(x >= 0, '径向误差界不得为负')
    return x


def _diameter(obj):
    if isinstance(obj, dict) and 'ideal_diameter_mm' in obj:
        fields(obj, ('ideal_diameter_mm',))
        return bounds(obj['ideal_diameter_mm'], True)
    fields(obj, ('radius_bounds_mm',))
    return tuple(2*x for x in bounds(obj['radius_bounds_mm'], True))


@dataclass(frozen=True)
class _Grid:
    origin: Tuple[Fraction, Fraction]
    step: Tuple[Fraction, Fraction]
    low: int
    high: int
    fixed: bool

    def at(self, k):
        return tuple(x+k*d for x, d in zip(self.origin, self.step))

    def window(self, center, radius):
        """Return all allowed integer indices in a closed disk, without rounding roots."""
        if radius < 0:
            return None
        delta = tuple(x-y for x, y in zip(center, self.origin))
        norm = sum(d*d for d in self.step)
        t = sum(x*d for x, d in zip(delta, self.step))/norm
        span2 = t*t+(radius**2-sum(x*x for x in delta))/norm
        if span2 < 0:
            return None
        # k is integral. |k*q-p| <= q*sqrt(span2) has an integral left side.
        p, q = t.numerator, t.denominator
        extent = isqrt(floor(q*q*span2))
        a = max(self.low, ceil(Fraction(p-extent, q)))
        b = min(self.high, floor(Fraction(p+extent, q)))
        return [a, b] if a <= b else None


def _grid(spec):
    if isinstance(spec, dict) and 'fixed_mm' in spec:
        fields(spec, ('fixed_mm',))
        return _Grid(_point(spec['fixed_mm']), (Fraction(1), Fraction(0)), 0, 0, True)
    fields(spec, ('origin_mm', 'step_mm', 'indices'))
    step = _point(spec['step_mm'])
    require(any(step), '允许的搜索方向与步长不能为零')
    a, b = bounds(spec['indices'])
    require(a.denominator == b.denominator == 1, '步数范围须为整数')
    return _Grid(_point(spec['origin_mm']), step, int(a), int(b), False)


def _compare(u, v):
    """Compare a - sqrt(x) with b - sqrt(y) exactly, including equal margins."""
    (a, x), (b, y) = u, v
    if a < b:
        return -_compare(v, u)
    g = a-b
    # Both sides of g + sqrt(y) vs sqrt(x) are nonnegative.
    h = x-y-g*g
    if h < 0:
        return 1
    result = 4*g*g*y-h*h
    return (result > 0)-(result < 0)


@dataclass(frozen=True)
class _Limit:
    name: str
    role: str
    center: tuple
    error: Fraction
    nominal: tuple
    lower: Fraction
    upper: Optional[Fraction]

    @property
    def capacity(self):
        budget = self.nominal[0]-self.lower
        if self.upper is not None:
            budget = min(budget, self.upper-self.nominal[1])
        return budget-self.error

    def margin(self, point):
        return self.capacity, _distance2(point, self.center)

    def inspect(self, grid, point):
        r = self.capacity
        out = dict(section=self.name, role=self.role, center_mm=pair(self.center),
                   combined_error_mm=fmt(self.error), minimum_mm=fmt(self.lower),
                   distance_limit_mm=fmt(r), indices=grid.window(self.center, r))
        if self.upper is not None:
            out['maximum_mm'] = fmt(self.upper)
        if point is not None:
            d2 = _distance2(point, self.center)
            d = _distance_band(d2, r)
            shift = d[1]+self.error
            out.update(distance_mm=pair(d), within=(r >= 0 and d2 <= r*r),
                       envelope_mm=pair((self.nominal[0]-shift, self.nominal[1]+shift)))
        return out


@dataclass(frozen=True)
class _Cylinder:
    center: tuple
    error: Fraction
    before: tuple
    after: Optional[tuple]
    limit: Optional[_Limit]


def _surface(row, name, role, error):
    fixed = role == 'retained_outer'
    keys = ('center_mm', 'center_error_mm', 'before')
    fields(row, keys if fixed else (*keys, 'after', 'minimum_mm'),
           () if fixed else ('maximum_mm',))
    center, dev = _point(row['center_mm']), _error(row['center_error_mm'])
    before = _diameter(row['before'])
    if fixed:
        return _Cylinder(center, dev, before, None, None)
    after = _diameter(row['after'])
    lo = number(row['minimum_mm'])
    hi = number(row['maximum_mm']) if 'maximum_mm' in row else None
    require(lo > 0 and (hi is None or hi >= lo), '单边切除量须为正且上下限有序')
    stock = radial_stock(before, after, 0, role == 'inner')
    limit = _Limit(name, role, center, dev+error, stock, lo, hi)
    return _Cylinder(center, dev, before, after, limit)


def _sections(rows, error, issues):
    require(isinstance(rows, list) and rows, '至少给出一个待核区段')
    names, limits, walls = set(), [], []
    for row in rows:
        fields(row, ('name',), ('inner', 'outer', 'retained_outer', 'minimum_wall_mm'))
        name = identifier(row['name'])
        require(name not in names, '区段重名')
        names.add(name)
        kept = 'retained_outer' in row
        require('outer' in row or 'inner' in row, '区段缺少加工面')
        require(not kept or ('inner' in row and 'outer' not in row), '保留外圆须与本段内孔配对')
        surfaces = {k: _surface(row[k], name, k, error)
                    for k in ('outer', 'retained_outer', 'inner') if k in row}
        limits.extend(s.limit for s in surfaces.values() if s.limit)
        if len(surfaces) == 1:
            require('minimum_wall_mm' not in row, '须同时提供本段内外轮廓才能核壁厚')
            continue
        outer = surfaces['retained_outer' if kept else 'outer']
        inner = surfaces['inner']
        d2 = _distance2(outer.center, inner.center)
        incoming = (outer.before[0]-inner.before[1])/2-outer.error-inner.error
        wall = dict(section=name, incoming_lower_mm=fmt(incoming-_distance_band(d2, incoming)[1]))
        walls.append(wall)
        if incoming <= 0 or incoming**2 <= d2:
            issues.append(dict(kind='incoming_wall', section=name))
        minimum = number(row.get('minimum_wall_mm', 0))
        require(minimum > 0 or ('minimum_wall_mm' not in row and not kept),
                '保留外圆时须给出最小壁厚，指定壁厚须为正')
        wall['minimum_mm'] = fmt(minimum) if minimum else None
        if kept:
            stock = radial_stock(outer.before, inner.after, 0, False)
            limits.append(_Limit(name, 'retained_wall', outer.center, outer.error+error,
                                 stock, minimum, None))
        else:
            # Coaxial targets move together. Neither offset nor setting error
            # changes their mutual spacing.
            final = (outer.after[0]-inner.after[1])/2
            wall['after_lower_mm'] = fmt(final)
            if final <= 0 or final < minimum:
                issues.append(dict(kind='after_wall', section=name))
    return limits, walls


def _worst(limits, point):
    score = limits[0].margin(point)
    for limit in limits[1:]:
        candidate = limit.margin(point)
        if _compare(candidate, score) < 0:
            score = candidate
    return score


def _best(grid, limits, a, b):
    # The minimum of concave functions (budget minus distance) is concave.
    # Search for its leftmost discrete maximum, including flat maxima.
    while a < b:
        m = (a+b)//2
        if _compare(_worst(limits, grid.at(m)), _worst(limits, grid.at(m+1))) < 0:
            a = m+1
        else:
            b = m
    return a


def centering(plan):
    fields(plan, ('kind', 'units', 'axis', 'setting_error_mm', 'sections'))
    require(plan['kind'] == 'centering' and plan['units'] == 'mm', '借料核对单位须为 mm')
    grid = _grid(plan['axis'])
    error = _error(plan['setting_error_mm'])
    issues = []
    limits, walls = _sections(plan['sections'], error, issues)
    a, b = grid.low, grid.high
    for limit in limits:
        window = grid.window(limit.center, limit.capacity)
        if window is None:
            issues.append(dict(kind='no_axis_for_surface', section=limit.name, role=limit.role))
        else:
            a, b = max(a, window[0]), min(b, window[1])
    if a > b:
        issues.append(dict(kind='no_common_axis'))
    window = None if issues else [a, b]
    index = 0 if grid.fixed else None
    if window is not None:
        index = _best(grid, limits, a, b)
    point = grid.at(index) if index is not None else None
    checks = [limit.inspect(grid, point) for limit in limits]
    result = dict(kind='centering', scope='parallel_cylinders', units='mm',
                  approved=False, released=False, applied=False, issues=issues,
                  status='hold' if issues else 'review_only',
                  mode='fixed' if grid.fixed else 'line_grid', setting_error_mm=fmt(error),
                  feasible_indices=window, checks=checks, walls=walls, evaluated_axis_mm=None)
    if point is not None:
        result['evaluated_axis_mm'] = pair(point)
        if not grid.fixed:
            result['index'] = index
        score = _worst(limits, point)
        lo, hi = _distance_band(score[1], score[0])
        result['margin_mm'] = pair((score[0]-hi, score[0]-lo))
        result['limiting'] = [dict(section=c.name, role=c.role) for c in limits
                              if _compare(c.margin(point), score) == 0]
        require(all(c['within'] for c in checks) or issues, '共同位置与逐项复核不一致')
    return result
