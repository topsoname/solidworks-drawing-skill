"""Read material side from a rectangular land, open channel or closed round-corner pocket."""
from itertools import product
from math import isclose, pi

from process_chain import fmt, number, require
from process_compare import AXES, EPS, _axis, _cylinder
from process_milling import block


def box(limits):
    return [limits[axis][i] for i in (0, 1) for axis in AXES]


def _flat(face):
    axis = _axis(face['props'])
    require(axis is not None, '存在斜面')
    return AXES[axis], int(face['props'][axis] > 0), face['code'][2][axis]


def _inside(faces, env):
    stations = {}
    for face in faces:
        if face['code'][0] != 4001:
            continue
        key, high, x = _flat(face)
        lo, hi = env[key]
        if lo+EPS < x < hi-EPS:
            stations.setdefault(key, []).append((x, high))
    floors = [k for k, sides in stations.items() if len(set(sides)) == 1]
    require(len(floors) == 1 and len(stations) in (2, 3), '未找到唯一铣削深度和成对的侧壁')
    z, = floors
    level, end = stations.pop(z)[0]
    bands, kinds = {}, set()
    for axis in sorted(stations):
        sides = sorted(stations[axis])
        require(len(sides) == 2, f'{axis} 向侧壁不成对')
        (lo, a), (hi, b) = sides
        require(hi-lo > EPS and a != b, f'{axis} 向侧壁方向或间隔无效')
        bands[axis] = [lo, hi]
        kinds.add('land' if b else 'channel')
    require(len(kinds) == 1, '侧壁的材料侧矛盾')
    kind, = kinds
    if len(bands) == 2:
        require(kind == 'channel', '当前不核定孤立凸台')
        kind = 'pocket'
    return kind, z, level, end, bands


def _take(faces, mapping, name, test):
    candidates = [f for f in faces if test(f)]
    require(len(candidates) == 1, f'{name} 缺少唯一匹配的范围、面积或材料侧')
    mapping[name] = candidates[0]
    faces.remove(candidates[0])


def _plane(faces, mapping, name, axis, high, point, spans, area=None):
    expected = box(dict(spans, **{axis: [point, point]}))
    a, b = [x[1]-x[0] for k, x in spans.items() if k != axis]
    require(min(a, b) > EPS, f'{name} 边界退化')
    size = a*b if area is None else area

    def fits(f):
        kind, value, bounds = f['code']
        return (kind == 4001 and _flat(f)[:2] == (axis, high)
                and all(abs(x-y) <= EPS for x, y in zip(bounds, expected))
                and isclose(value, size, abs_tol=max(.0001, 2*(a+b)*EPS), rel_tol=1e-7))
    _take(faces, mapping, name, fits)


def _corner(faces, mapping, label, z, limits, center, radius, depth):
    def fits(f):
        kind, area, bounds = f['code']
        if kind != 4002:
            return False
        wall = _cylinder(f, bounds, area)
        return (wall and wall['side'] == 'inner' and wall['axis'] == z
                and not wall['complete'] and abs(wall['diameter']/2-radius) <= EPS
                and all(abs(x-y) <= EPS for x, y in zip(wall['center'], center))
                and all(abs(x-y) <= EPS for x, y in zip(box(limits), bounds))
                and isclose(area, pi*radius*depth/2, rel_tol=1e-6, abs_tol=.0001))
    _take(faces, mapping, label, fits)


def scan(report, info):
    """Identify a single relief without using the order of the faces or a route label."""
    require(not any(info[k] for k in ('unsupported_faces', 'source_issues', 'hole_records'))
            and not report.get('wizards'), '需无其他加工特征的可核实板料')
    env, faces = info['envelope'], list(report['faces'])
    if len(faces) == 6:
        block(report, env)
        return dict(form='block'), {}
    form, z, level, high, bands = _inside(faces, env)
    end, base = env[z][high], env[z][1-high]
    depth, web = abs(end-level), abs(base-level)
    top = sorted((end, level))
    bottom = sorted((base, level))
    axes = [k for k in AXES if k != z]
    named = {}
    feature = dict(form=form, normal='-+'[high]+z, spans=bands, floor=level,
                   depth=fmt(abs(number(end)-number(level))), web=fmt(abs(number(base)-number(level))))
    def flat(name, *args):
        _plane(faces, named, name, *args)

    flat('base', z, 1-high, base, env)
    if form == 'pocket':
        x, y = axes
        radii = {f['props'][6] for f in faces if f['code'][0] == 4002}
        require(len(radii) == 1, '型腔四个内角需要一致的圆柱半径')
        r, = radii
        require(r > EPS and all(hi-lo > 2*r+EPS for lo, hi in bands.values()), '型腔圆角范围无效')
        feature['radius'] = r
        def area(limits):
            return (limits[x][1]-limits[x][0])*(limits[y][1]-limits[y][0])
        pocket = area(bands)-(4-pi)*r*r
        flat('floor', z, high, level, bands, pocket)
        flat('top', z, high, end, env, area(env)-pocket)
        for axis, other in ((x, y), (y, x)):
            lo, hi = bands[other]
            for i in (0, 1):
                flat('outer'+axis+str(i), axis, i, env[axis][i], env)
                flat('wall'+axis+str(i), axis, 1-i, bands[axis][i],
                     {other: [lo+r, hi-r], z: top})
        for i, j in product((0, 1), repeat=2):
            center, limits = [], {z: top}
            for axis, side in ((x, i), (y, j)):
                v = bands[axis][side]
                c = v+r if not side else v-r
                center.append(c)
                limits[axis] = sorted((v, c))
            _corner(faces, named, f'corner{i}{j}', z, limits, center, r, depth)
    else:
        x, = bands
        y, = [a for a in axes if a != x]
        lo, hi = bands[x]
        a, b = env[x]
        land = form == 'land'
        # Same stations, opposite material: a single crest or a single floor.
        flat('top' if land else 'floor', z, high, end if land else level, {x: bands[x], y: env[y]})
        height = (hi-lo) if land else (b-a)-(hi-lo)
        for i, interval in enumerate(([a, lo], [hi, b])):
            flat(('floor' if land else 'top')+str(i), z, high, level if land else end,
                 {x: interval, y: env[y]})
            flat('wall'+x+str(i), x, i if land else 1-i, bands[x][i], {z: top, y: env[y]})
            flat('outer'+x+str(i), x, i, env[x][i], {z: bottom if land else env[z], y: env[y]})
            flat('outer'+y+str(i), y, i, env[y][i], env, (b-a)*web+height*depth)
    require(not faces, '存在未解释的附加面')
    return feature, named


def changes(old, new):
    """Return signed removal per wall. A rounded pocket must contain the whole prior void."""
    if old['form'] == 'block':
        require(new['form'] != 'block', '没有铣出台阶、槽或型腔')
        return dict(depth=new['depth'], walls={})
    require(new['form'] != 'block', '已铣去的区域恢复为整料，存在材料增加')
    require(old['normal'] == new['normal'] and old['form'] == new['form']
            and set(old['spans']) == set(new['spans']), '材料侧、加工方向或结构发生变化，需另核')
    depth = number(new['depth'])-number(old['depth'])
    require(depth >= 0, '原底面向外移动，存在材料增加')
    sign = -1 if old['form'] == 'land' else 1
    gaps = {}
    for axis, limits in old['spans'].items():
        a, b = map(number, limits)
        x, y = map(number, new['spans'][axis])
        gaps[axis] = [sign*(a-x), sign*(y-b)]
        require(min(gaps[axis]) >= 0, f'{axis} 向侧壁出现未解释的材料增加')
    if old['form'] == 'pocket':
        delta = number(new['radius'])-number(old['radius'])
        if delta > 0:
            # If the new corner center moves inward on either axis, its larger
            # fillet may fill part of the old pocket even as both straight walls recede.
            for dx, dy in product(*gaps.values()):
                require(max(0, delta-dx)**2+max(0, delta-dy)**2 <= delta**2,
                        '型腔内圆角侵入原空腔，存在材料增加')
    result = dict(depth=fmt(depth), walls={k: [fmt(v) for v in g] for k, g in gaps.items()})
    if old['form'] == 'pocket':
        result['radius_change'] = fmt(delta)
    return result


def _candidate(report):
    faces = report['faces']
    flat = sum(f['code'][0] == 4001 for f in faces)
    return flat > 6 and (flat == len(faces) or flat == 11 and len(faces) == 15)


def compare(before, after, result):
    """Return None if surfaces still need the ordinary hole or journal checks."""
    if not any(_candidate(item) for item in (before, after)):
        return None
    try:
        a, b = result['before'], result['after']
        require(a['envelope'] == b['envelope'], '台阶或型腔与外形同时变化，需分开核实')
        old, _ = scan(before, a)
        new, _ = scan(after, b)
        result['panel'] = dict(before=old, after=new)
        result['panel']['removed'] = changes(old, new)
    except ValueError as exc:
        result['issues'].append(str(exc))
        return None
    # All partial cylinders now belong to the four corners, not to drilled holes.
    return dict(result, status='hold' if result['issues'] else 'review_only',
                cylinders=dict(added=[], unmatched_before=[], changed=[]))
