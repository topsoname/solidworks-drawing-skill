"""Read rectangular blanks and constant-thickness right-angle bends from native faces."""
from math import isclose, pi

from process_angle import _layout
from process_chain import fmt, number, require
from process_compare import AXES, EPS, _cylinder, _read
from process_panel import _flat, _plane, box


def _distance(a, b):
    return fmt(abs(number(a)-number(b)))


def _arcs(faces, width, env, legs, surfaces):
    """Each bend skin is one complete tangent quadrant. Thickness is radial here."""
    width_size = env[width][1]-env[width][0]
    for f in faces:
        _, area, span = f['code']
        wall = _cylinder(f, span, area)
        require(wall and wall['axis'] == width, '折弯轴与板宽不一致')
        skin = 'inner' if f['rev'] else 'outer'
        radius = f['props'][6]
        require(skin not in surfaces and radius > EPS, '折弯圆柱面重复或半径无效')
        expected = {width: env[width]}
        for axis, leg in legs.items():
            center = f['props'][AXES.index(axis)]
            point = leg[skin]
            require(abs(point+(2*leg['high']-1)*radius-center) <= EPS,
                    '折弯圆柱未与两侧直板相切')
            if 'tangent' in leg:
                require(abs(center-leg['tangent']) <= EPS, '内外折弯不同心')
            leg['tangent'] = center
            expected[axis] = sorted((point, center))
        require(all(abs(a-b) <= EPS for a, b in zip(span, box(expected)))
                and isclose(area, pi*radius*width_size/2, rel_tol=1e-5, abs_tol=.0001),
                '折弯圆柱的范围或弧面角度不符')
        surfaces[skin] = f
    require(set(surfaces) == {'inner', 'outer'}, '缺少折弯内外圆柱面')
    r, R = [surfaces[k]['props'][6] for k in ('inner', 'outer')]
    require(all(abs(R-r-float(leg['thickness'])) <= EPS for leg in legs.values()),
            '两翼或折弯段板厚不一致')
    return r, R


def _plate_edges(planes, patches, env, width, legs, bend):
    """Native sheet parts often split each narrow side into three adjoining faces."""
    strips = {}
    for axis, leg in legs.items():
        a = leg['along_axis']
        start, end = leg['start'], leg['end']
        strips[axis] = {axis: leg['span'], a: sorted((start, end))}
    for i, at in enumerate(env[width]):
        label = 'side'+str(i)
        count = sum(_flat(f)[:2] == (width, i) for f in planes)
        if not bend:
            _plane(planes, patches, label, width, i, at, next(iter(strips.values())))
            continue
        r, R = bend
        arc_area = pi*(R**2-r**2)/4
        if count == 1:
            area = arc_area + sum(abs(v['end']-v['start'])*float(v['thickness']) for v in legs.values())
            _plane(planes, patches, label, width, i, at, {a: env[a] for a in legs}, area)
        else:
            require(count == 3, '板宽端面应完整或按两直段和一折弯段分开')
            for axis in legs:
                _plane(planes, patches, label+axis, width, i, at, strips[axis])
            arc = {a: sorted((v['outer'], v['tangent'])) for a, v in legs.items()}
            _plane(planes, patches, label+'.bend', width, i, at, arc, arc_area)


def _openings(cuts, legs, width, env, side):
    holes = []
    for face in cuts:
        _, area, span = face['code']
        wall = _cylinder(face, span, area)
        require(wall and wall['axis'] in legs and wall['complete'] and wall['side'] == 'inner',
                '只支持垂直于板面的完整圆柱冲孔')
        key = wall['axis']
        leg = legs[key]
        a = leg['along_axis']
        require(all(abs(v-u) <= EPS for u, v in zip(leg['span'], wall['span'])),
                '冲孔没有贯穿本翼板厚')
        position = dict(zip((k for k in AXES if k != key), wall['center']))
        radius = wall['diameter']/2
        lo, hi = sorted((leg['start'], leg['end']))
        require(min(position[a]-lo, hi-position[a], position[width]-env[width][0],
                    env[width][1]-position[width]) > radius+EPS, '孔口接近边界或弯曲区，无法确认完整孔壁')
        for h in holes:
            if h['axis'] == key:
                require(sum((position[k]-h['center'][k])**2 for k in position) >
                        (radius+h['diameter']/2+EPS)**2, '孔壁之间没有连续材料')
        holes.append(dict(axis=key, center=position, diameter=wall['diameter'], face=face,
                          from_tip=_distance(position[a], leg['end']),
                          from_side=_distance(position[width], env[width][side])))
    return holes


def _skins(planes, patches, legs, width, env, holes):
    for axis, leg in legs.items():
        other = leg['along_axis']
        limits = sorted((leg['start'], leg['end']))
        width_range = env[width]
        gross = (limits[1]-limits[0])*(width_range[1]-width_range[0])
        removed = sum(pi*(p['diameter']/2)**2 for p in holes if p['axis'] == axis)
        for skin, facing in [('outer', 1-leg['high']), ('inner', leg['high'])]:
            _plane(planes, patches, axis+'.'+skin, axis, facing, leg[skin],
                   {other: limits, width: width_range}, gross-removed)
        _plane(planes, patches, axis+'.tip', other, leg['end_high'], leg['end'],
               {axis: leg['span'], width: width_range})


def scan(report, sheet):
    info = _read(report)[0]
    require(not info['source_issues'] and not info['unsupported_faces'], '板件存在未核实的面或问题')
    require(not report['holes'] and not report.get('wizards'), '孔向导加工内容需另核，不能当作普通冲孔')
    env = info['envelope']
    fixed, moving, width = [sheet[k][1] for k in ('fixed_normal', 'return_normal', 'width_direction')]
    high = {v[1]: int(v[0] == '+') for v in (sheet['fixed_normal'], sheet['return_normal'])}
    sides = int(sheet['width_direction'][0] == '-')
    planes, arcs, cuts, patches = [], [], [], {}
    for face in report['faces']:
        kind, area, span = face['code']
        if kind == 4001:
            planes.append(face)
        else:
            require(kind == 4002, '仅支持直板、正交折弯及圆柱冲孔')
            wall = _cylinder(face, span, area)
            require(wall, '孔壁或折弯轴向不明确')
            (arcs if wall['axis'] == width else cuts).append(face)
    bend = None
    if sheet['state'] == 'flat':
        require(not arcs, '平板不能含折弯圆弧或侧向孔')
        f = high[fixed]
        legs = {fixed: dict(high=f, outer=env[fixed][1-f], inner=env[fixed][f],
                            thickness=_distance(*env[fixed]), span=env[fixed])}
    else:
        w, legs = _layout(report, env)
        require(w == width and all(v['high'] == high[k] for k, v in legs.items()),
                '两翼内法向或板宽方向与工序不符')
        bend = _arcs(arcs, width, env, legs, patches)
    for axis, leg in legs.items():
        a = moving if axis == fixed else fixed
        start = legs[a]['tangent'] if bend else env[a][1-high[a]]
        end = env[a][high[a]]
        require((end-start)*(2*high[a]-1) > EPS, '直段长度不足')
        leg.update(along_axis=a, start=start, end=end, end_high=high[a])
    holes = _openings(cuts, legs, width, env, sides)
    _skins(planes, patches, legs, width, env, holes)
    if not bend:
        _plane(planes, patches, 'free_tip', moving, 1-high[moving], legs[fixed]['start'],
               {fixed: env[fixed], width: env[width]})
    _plate_edges(planes, patches, env, width, legs, bend)
    require(not planes, '存在未核实的端面或开口')
    return info, dict(fixed=fixed, moving=moving, width_axis=width, legs=legs,
                      holes=holes, patches=patches, bend=bend)
