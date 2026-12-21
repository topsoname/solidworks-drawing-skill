"""Axial backing thickness over a blind bore spanning one or more straight steps."""
from dataclasses import dataclass
from fractions import Fraction

from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_point import point_height_upper


@dataclass(frozen=True)
class _Cut:
    radius: tuple
    depth: tuple
    angle: tuple

    def extra(self, distance):
        if not self.angle:
            return Fraction(0)
        return point_height_upper(self.radius[1]-distance, self.angle[0])


def _cut(raw):
    fields(raw, ('bottom', 'diameter', 'depth'), ('point_angle',))
    kind = identifier(raw['bottom'])
    require(kind in ('flat', 'cone'), '需要明确平底或锥底')
    require(('point_angle' in raw) == (kind == 'cone'), '只给锥底钻指定顶角')
    angle = bounds(raw['point_angle'], True) if kind == 'cone' else ()
    require(not angle or angle[1] < 180, '钻尖顶角必须小于 180 度')
    return _Cut(tuple(d/2 for d in bounds(raw['diameter'], True)),
                bounds(raw['depth'], True), angle)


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


def _pass(tool, center, zones, web):
    """Minimum axial web at the most penetrating point in each reachable strip.

    A straight strip extends over the full transverse width of the footprint.
    The distance from its nearest possible edge to the bore axis is enough
    because the conical tip recedes monotonically with radial distance.
    """
    extent = center[0]-tool.radius[1], center[1]+tool.radius[1]
    require(extent[0] > zones[0][1][1] and extent[1] < zones[-1][2][0],
            '孔口可能触及或超出背面已知范围')
    checks, skipped = [], []
    for name, left, right, thickness in zones:
        offset = max(Fraction(0), left[0]-center[1], center[0]-right[1])
        if offset > tool.radius[1]:
            skipped.append(name)
            continue
        extra = tool.extra(offset)
        reach = tool.depth[1]+extra
        residual = thickness[0]-reach
        checks.append((residual, dict(name=name, distance_lower=fmt(offset),
                     local_tip_upper=fmt(extra), penetration_upper=fmt(reach),
                     web_lower=fmt(residual), thickness=pair(thickness))))
    least = min(v for v, _ in checks)
    return dict(footprint=pair(extent), apex_depth_upper=fmt(tool.depth[1]+tool.extra(0)),
                web_lower=fmt(least), sufficient=least > 0 and least >= web,
                web_depth_limit=fmt(tool.depth[1]+least-web), inclusive=web > 0,
                limiting_zones=[row['name'] for v, row in checks if v == least],
                zones=[row for _, row in checks], outside=skipped)


def drill_web(spec):
    fields(spec, ('method', 'center', 'stations', 'zones', 'tool', 'min_web'), ('pre_drill',))
    require(spec['method'] == 'drill_web', '需明确分段背面余厚检查')
    zones = _profile(spec)
    center = bounds(spec['center'])
    tool = _cut(spec['tool'])
    web = number(spec['min_web'])
    require(web >= 0, '最低轴向余厚不能为负')
    final = _pass(tool, center, zones, web)
    result = dict(method='drill_web', units='mm', scope='axial_web_only', released=False,
                  min_web=fmt(web), final=final, status='hold', feasible=False)
    problems = []
    if not final['sufficient']:
        problems.append('成孔的局部轴向余厚不足')
    if 'pre_drill' in spec:
        raw = spec['pre_drill']
        fields(raw, ('tool', 'max_offset'))
        drill = _cut(raw['tool'])
        error = number(raw['max_offset'])
        require(error >= 0, '预钻中心最大偏移不能为负')
        require(not tool.angle and drill.angle, '只支持锥底预钻后加工平底')
        early = _pass(drill, (center[0]-error, center[1]+error), zones, web)
        radial = tool.radius[0]-drill.radius[1]-error
        height = drill.extra(0)
        axial = tool.depth[0]-drill.depth[1]-height
        result.update(pre_drill=early, radial_stock_lower=fmt(radial),
                      floor_stock_lower=fmt(axial), flat_floor_depth_limit=fmt(tool.depth[0]-height),
                      pre_cut_contained=radial >= 0 and axial >= 0)
        if not early['sufficient']:
            problems.append('预钻的局部轴向余厚不足')
        if radial < 0:
            problems.append('预钻可能超出成孔侧壁')
        if axial < 0:
            problems.append('预钻尖可能在平底留下锥坑')
    if problems:
        return dict(result, reason='，'.join(problems))
    return dict(result, status='review_only', feasible=True)
