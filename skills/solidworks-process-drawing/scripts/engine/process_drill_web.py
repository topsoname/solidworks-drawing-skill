"""Axial web at straight steps and circular recesses opposing a blind drill."""
from dataclasses import dataclass
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require, sqrt_interval
from process_point import point_height_lower, point_height_upper


@dataclass(frozen=True)
class _Cut:
    radius: tuple
    depth: tuple
    angle: tuple
    depth_to: str

    def extra(self, distance):
        """Maximum penetration relative to the specified depth at this radius."""
        if not self.angle:
            return Fraction(0)
        if self.depth_to == 'tip':
            # A blunter point has less setback from a fixed apex. Subtracting
            # maximum point height then adding an unrelated point loses this link.
            return -point_height_lower(distance, self.angle[1])
        return point_height_upper(self.radius[1]-distance, self.angle[0])

    def shoulder(self):
        if self.depth_to != 'tip':
            return self.depth
        return (self.depth[0]-point_height_upper(self.radius[1], self.angle[0]),
                self.depth[1]-point_height_lower(self.radius[0], self.angle[1]))


def _cut(raw):
    fields(raw, ('bottom', 'diameter', 'depth'), ('point_angle', 'depth_to'))
    kind = identifier(raw['bottom'])
    require(kind in ('flat', 'cone'), '需要明确平底或锥底')
    require(('point_angle' in raw) == (kind == 'cone'), '只给锥底钻指定顶角')
    angle = bounds(raw['point_angle'], True) if kind == 'cone' else ()
    require(not angle or angle[1] < 180, '钻尖顶角必须小于 180 度')
    depth_to = raw.get('depth_to', 'shoulder' if angle else 'flat')
    require((angle and depth_to in ('shoulder', 'tip')) or (not angle and 'depth_to' not in raw),
            '仅锥底钻可指定深度到全径端 shoulder 或尖端 tip')
    tool = _Cut(tuple(d/2 for d in bounds(raw['diameter'], True)),
                bounds(raw['depth'], True), angle, depth_to)
    require(tool.shoulder()[0] > 0, '钻尖深度不足以保证形成全径孔')
    return tool


def _profile(spec):
    marks, raw = spec['stations'], spec['zones']
    require(isinstance(raw, list) and raw and isinstance(marks, list)
            and len(marks) == len(raw)+1, '每段背面需要相邻的两个分界位置')
    stations = list(map(bounds, marks))
    result, names = [], set()
    for item, left, right in zip(raw, stations, stations[1:]):
        fields(item, ('name', 'thickness'))
        name = identifier(item['name'])
        require(name not in names, '背面段名重复')
        names.add(name)
        require(left[1] < right[0], '分界区间须依次分开')
        result.append((name, left, right, bounds(item['thickness'], True)))
    return result


def _pockets(spec, zones):
    require(('pockets' in spec) == ('transverse' in spec), '圆凹与孔心横向位置须同时给出')
    if 'pockets' not in spec:
        return None, []
    rows = spec['pockets']
    require(isinstance(rows, list) and rows, '缺少圆凹范围')
    names = {z[0] for z in zones}
    pockets = []
    for row in rows:
        fields(row, ('name', 'center', 'transverse', 'diameter', 'thickness'))
        name = identifier(row['name'])
        require(name not in names, '背面段或圆凹名重复')
        names.add(name)
        radius = bounds(row['diameter'], True)[1]/2
        pockets.append((name, bounds(row['center']), bounds(row['transverse']),
                        radius, bounds(row['thickness'], True)))
    return bounds(spec['transverse']), pockets


def _gap(a, b):
    return max(Fraction(0), a[0]-b[1], b[0]-a[1])


def _distances(center, zones, transverse, pockets, error, radius):
    # Each feature states absolute remaining thickness measured from the same
    # entry plane. The envelope over overlaps is the minimum, never a sum of cuts.
    for name, left, right, thickness in zones:
        delta = _gap(center, (left[0], right[1]))
        yield name, thickness, max(Fraction(0), delta-error), delta <= error+radius
    for name, x, y, pocket_radius, thickness in pockets:
        squared = _gap(center, x)**2+_gap(transverse, y)**2
        reach = pocket_radius+error
        # Test contact exactly before rounding distance toward the drill axis.
        touches = squared <= (reach+radius)**2
        nearest = max(Fraction(0), sqrt_interval(squared)[0]-reach)
        yield name, thickness, nearest, touches


def _pass(tool, center, zones, web, transverse, pockets, error=0):
    """The deepest local point is the one closest to the tool axis."""
    radius = tool.radius[1]
    extent = center[0]-radius-error, center[1]+radius+error
    require(extent[0] > zones[0][1][1] and extent[1] < zones[-1][2][0],
            '孔口可能触及或超出背面已知范围')
    checks, skipped = [], []
    distances = _distances(center, zones, transverse, pockets, error, radius)
    for name, thickness, offset, touches in distances:
        if not touches:
            skipped.append(name)
            continue
        extra = tool.extra(offset)
        reach = tool.depth[1]+extra
        residual = thickness[0]-reach
        row = dict(name=name, distance_lower=fmt(offset), penetration_upper=fmt(reach),
                   web_lower=fmt(residual), thickness=pair(thickness))
        if tool.depth_to == 'tip':
            row['setback_lower'] = fmt(-extra)
        else:
            row['local_tip_upper'] = fmt(extra)
        checks.append((residual, row))
    least = min(v for v, _ in checks)
    return dict(footprint=pair(extent), apex_depth_upper=fmt(tool.depth[1]+tool.extra(0)),
                depth_to=tool.depth_to, full_diameter_depth=pair(tool.shoulder()),
                web_lower=fmt(least), sufficient=least > 0 and least >= web,
                web_depth_limit=fmt(tool.depth[1]+least-web), inclusive=web > 0,
                limiting_zones=[row['name'] for v, row in checks if v == least],
                zones=[row for _, row in checks], outside=skipped)


def _requirements(spec, drill, early, target, radial, axial):
    """Intersect the full-wall minimum, flat floor and back-web constraints."""
    fields(spec, (), ('min_full_depth', 'min_radial_stock', 'min_floor_stock'))
    require(spec, '至少需要一项预钻要求')
    size = number(spec.get('min_full_depth', 0))
    side = number(spec.get('min_radial_stock', 0))
    floor = number(spec.get('min_floor_stock', 0))
    require(min(size, side, floor) >= 0, '预钻有效深度和最小留量不能为负')

    # For a tip-based dimension the longest point raises the required
    # minimum. For a shoulder-based one it lowers the permitted maximum.
    h = point_height_upper(drill.radius[1], drill.angle[0])
    lower = size+(h if drill.depth_to == 'tip' else 0)
    floor_limit = target.depth[0]-floor-drill.extra(0)
    web_limit = Fraction(early['web_depth_limit'])
    upper = min(floor_limit, web_limit)
    closed = early['inclusive'] or upper < web_limit
    possible = lower < upper or (lower == upper and size > 0 and closed)
    return dict(depth_to=drill.depth_to, lower=fmt(lower), upper=fmt(upper),
                lower_inclusive=size > 0, upper_inclusive=closed,
                depth_possible=possible, floor_limit=fmt(floor_limit),
                web_limit=fmt(web_limit), full_depth_ok=drill.shoulder()[0] >= size,
                radial_stock_ok=radial >= side, floor_stock_ok=axial >= floor)


def drill_web(spec):
    fields(spec, ('method', 'center', 'stations', 'zones', 'tool', 'min_web'), ('pre_drill', 'transverse', 'pockets'))
    require(spec['method'] == 'drill_web', '需明确分段背面余厚检查')
    zones = _profile(spec)
    transverse, pockets = _pockets(spec, zones)
    center = bounds(spec['center'])
    tool = _cut(spec['tool'])
    web = number(spec['min_web'])
    require(web >= 0, '最低轴向余厚不能为负')
    final = _pass(tool, center, zones, web, transverse, pockets)
    result = dict(method='drill_web', units='mm', scope='axial_web_only', released=False,
                  min_web=fmt(web), final=final, status='hold', feasible=False)
    problems = []
    if not final['sufficient']:
        problems.append('成孔的局部轴向余厚不足')
    if 'pre_drill' in spec:
        raw = spec['pre_drill']
        fields(raw, ('tool', 'max_offset'), ('requirements',))
        drill = _cut(raw['tool'])
        error = number(raw['max_offset'])
        require(error >= 0, '预钻中心最大偏移不能为负')
        require(not tool.angle and drill.angle, '只支持锥底预钻后加工平底')
        early = _pass(drill, center, zones, web, transverse, pockets, error)
        radial = tool.radius[0]-drill.radius[1]-error
        height = drill.extra(0)
        axial = tool.depth[0]-drill.depth[1]-height
        result.update(pre_drill=early, radial_stock_lower=fmt(radial),
                      floor_stock_lower=fmt(axial), flat_floor_depth_limit=fmt(tool.depth[0]-height),
                      pre_cut_contained=radial >= 0 and axial >= 0)
        if 'requirements' in raw:
            check = _requirements(raw['requirements'], drill, early, tool, radial, axial)
            result['pre_drill_window'] = check
            if not check['depth_possible']:
                problems.append('预钻全径段与平底留量、背面余厚没有共同深度')
            if not check['full_depth_ok']:
                problems.append('预钻全径深度不足')
            if not check['radial_stock_ok'] and radial >= 0:
                problems.append('预钻后侧壁留量不足')
            if not check['floor_stock_ok'] and axial >= 0:
                problems.append('预钻后平底留量不足')
        if not early['sufficient']:
            problems.append('预钻的局部轴向余厚不足')
        if radial < 0:
            problems.append('预钻可能超出成孔侧壁')
        if axial < 0:
            problems.append('预钻尖可能在平底留下锥坑')
    if problems:
        return dict(result, reason='，'.join(problems))
    return dict(result, status='review_only', feasible=True)
