"""Per-side radial stock with one shared diameter band per operation.

At a given axial span, a stage either supplies a guaranteed enclosure about
its own axis, an ideal cylinder, or a width for an unplaced ideal diameter
band. All calculations are rational, including the placement grid.
"""
from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from typing import Optional, Tuple

from process_chain import bounds, fields, fmt, identifier, number, pair, require


def radial_stock(before, after, offset, inside):
    """Diametral limits in, single-side envelope bounds out."""
    small, large = (before, after) if inside else (after, before)
    return ((large[0]-small[1])/2-offset, (large[1]-small[0])/2+offset)


def removal_report(before, after, offset, inside, *, diameters=True):
    """Keep diameter difference separate from the one-sided effect of decentring."""
    low, high = radial_stock(before, after, offset, inside)
    before_width, after_width = ((hi-lo)/2 for lo, hi in (before, after))
    report = dict(radial_stock_mm=pair((low, high)), radial_width_mm=fmt(high-low),
                  radial_width_parts_mm=dict(before=fmt(before_width), after=fmt(after_width),
                                             axis_offset=fmt(2*offset)))
    if diameters:
        small, large = (before, after) if inside else (after, before)
        minimum, maximum = large[0]-small[1], large[1]-small[0]
        report.update(diameter_difference_mm=pair((minimum, maximum)),
                      diameter_width_mm=fmt(maximum-minimum))
    return (low, high), report


@dataclass(frozen=True)
class _Stage:
    name: str
    basis: str
    base: Fraction
    width: Fraction
    offset: Fraction
    target: Optional[Tuple[Fraction, Fraction]]

    @property
    def free(self):
        return self.basis == 'diameter_tolerance_mm'

    def describe(self):
        if self.free:
            value = fmt(self.width)
        elif self.basis == 'radius_bounds_mm':
            value = pair((self.base/2, (self.base+self.width)/2))
        else:
            value = pair(self.limits(0))
        return {'name': self.name, self.basis: value}

    def limits(self, shift):
        lo = self.base+shift
        return lo, lo+self.width


def _stage(row, first):
    sources = ('ideal_diameter_mm', 'radius_bounds_mm', 'diameter_tolerance_mm')
    fields(row, ('name',) if first else ('name', 'max_offset_mm'),
           sources if first else (*sources, 'stock_mm'))
    name = identifier(row['name'])
    chosen = [k for k in sources if k in row]
    require(len(chosen) == 1, f'{name} 只可给理想直径、全周半径界限或待定直径公差宽度中的一项')
    basis, = chosen
    if basis == 'diameter_tolerance_mm':
        base, width = number(0), number(row[basis])
        require(width >= 0, '待定直径的公差宽度不得为负')
    else:
        base, hi = bounds(row[basis], True)
        if basis == 'radius_bounds_mm':
            base, hi = 2*base, 2*hi
        width = hi-base
    offset = number(row.get('max_offset_mm', 0))
    require(offset >= 0, '轴间径向偏移上界不得为负')
    target = bounds(row['stock_mm'], True) if 'stock_mm' in row else None
    return _Stage(name, basis, base, width, offset, target)


def _steps(a, b, unit, inside):
    # Each lower diameter = base + integer*unit. A supplied limit stays
    # exactly where it was even when not on the grid for proposed limits.
    if not (a.free or b.free):
        return 0, 0
    require(b.target is not None, f'反算需给出到 {b.name} 的单边切除量上下限')
    lo, hi = b.target
    small, large = (a, b) if inside else (b, a)
    # Require the closest and the farthest independent extremes, not
    # differences of two lower or two upper limits.
    least = 2*(lo+b.offset)+small.width
    most = 2*(hi-b.offset)-large.width
    if not inside:
        least, most = -most, -least
    return (ceil((least+a.base-b.base)/unit),
            floor((most+a.base-b.base)/unit))


def _domains(stages, unit, inside, issues):
    steps = [_steps(a, b, unit, inside) for a, b in zip(stages, stages[1:])]
    # Backwards from the fixed final dimension. Each allowed difference
    # and each suffix projects to a complete integer interval.
    ranges = [(0, 0)]*len(stages)
    for i in reversed(range(len(steps))):
        low, high = steps[i]
        left, right = ranges[i+1]
        lo, hi = left-high, right-low
        if stages[i].free:
            lo = max(lo, 1)
        else:
            lo, hi = max(lo, 0), min(hi, 0)
        if low > high or lo > hi:
            b = stages[i+1]
            issues.append(dict(kind='no_diameter_band', before=stages[i].name, after=b.name,
                               required_mm=pair(b.target), max_offset_mm=fmt(b.offset),
                               reason='cut' if low > high else 'sequence'))
            return None
        ranges[i] = lo, hi
    # Intersect with reachable prefixes as well. Coordinate-wise low
    # endpoints form one coherent chain, as do all high endpoints.
    for i, (low, high) in enumerate(steps):
        left, right = ranges[i]
        lo, hi = ranges[i+1]
        lo, hi = max(lo, left+low), min(hi, right+high)
        require(lo <= hi, '直径可选范围前后不一致')
        ranges[i+1] = lo, hi
    return ranges


def _review(a, b, old, new, inside, issues):
    both = 'radius_bounds_mm' not in (a.basis, b.basis)
    (lo, hi), report = removal_report(old, new, b.offset, inside, diameters=both)
    item = dict(before=a.name, after=b.name, max_offset_mm=fmt(b.offset), **report)
    if b.target:
        item['required_mm'] = pair(b.target)
    if lo <= 0:
        issues.append(dict(kind='no_positive_stock', after=b.name, lower_mm=fmt(lo)))
    elif b.target and lo < b.target[0]:
        issues.append(dict(kind='insufficient_stock', after=b.name, lower_mm=fmt(lo)))
    if b.target and hi > b.target[1]:
        issues.append(dict(kind='excess_stock', after=b.name, upper_mm=fmt(hi)))
    return item


def radial_chart(data):
    fields(data, ('kind', 'units', 'surface', 'stages'), ('diameter_step_mm',))
    require(data['kind'] == 'radial' and data['units'] == 'mm', '径向余量以 mm 为单位')
    require(data['surface'] in ('inner', 'outer'), '需要指定内孔或外圆')
    rows = data['stages']
    require(isinstance(rows, list) and len(rows) >= 2, '需要至少两个有序阶段')
    stages = [_stage(s, i == 0) for i, s in enumerate(rows)]
    require(len({s.name for s in stages}) == len(stages), '阶段名称不得重复')
    require(not stages[-1].free, '必须给定最后阶段的直径或全周半径界限')
    inside = data['surface'] == 'inner'
    solve = any(s.free for s in stages)
    require(('diameter_step_mm' in data) == solve, '仅在反算时须指定直径下限步距')
    unit = number(data.get('diameter_step_mm', 1))
    require(unit > 0, '直径下限步距须为正')
    issues, cuts = [], []
    result = dict(kind='radial', units='mm', surface=data['surface'],
                  scope='independent_parallel_axis_envelopes', approved=False, released=False,
                  applied=False, cuts=cuts, issues=issues, status='hold')
    result['stages'] = [s.describe() for s in stages]
    spans = _domains(stages, unit, inside, issues)
    sizes = []
    for i, stage in enumerate(stages):
        if stage.free and spans is None:
            sizes.append(None)
        else:
            # Keep less material at each proposed stage. No fixed dimension moves.
            index = spans[i][1 if inside else 0] if stage.free else 0
            sizes.append(stage.limits(index*unit))
    for i, (a, b) in enumerate(zip(stages, stages[1:])):
        old, new = sizes[i:i+2]
        if old is not None and new is not None:
            cuts.append(_review(a, b, old, new, inside, issues))
    if solve:
        result['diameter_step_mm'] = fmt(unit)
    if solve and spans is not None and not issues:
        result['proposals'] = [
            dict(name=s.name, allowed_lower_mm=pair((lo*unit, hi*unit)),
                 suggested_diameter_mm=pair(size))
            for s, (lo, hi), size in zip(stages, spans, sizes) if s.free]
    offset = sum(s.offset for s in stages)
    # Intermediate diameters cancel once, even when adjacent cuts reach
    # their individual extrema at opposite limits of that same stage.
    if sizes[0] is not None:
        both = 'radius_bounds_mm' not in (stages[0].basis, stages[-1].basis)
        _, total = removal_report(sizes[0], sizes[-1], offset, inside, diameters=both)
        result['overall'] = dict(max_offset_sum_mm=fmt(offset), **total)
    if not issues:
        result['status'] = 'review_only'
    return result
