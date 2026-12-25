"""Identify L sections with sharp or radiused inside corners by actual stock faces on both flanges."""
from math import dist, isclose, pi

from process_chain import fmt, number, require
from process_compare import AXES, EPS, _cylinder, _vector
from process_panel import _flat, _plane, box


def _layout(report, env):
    stations = {}
    for f in report['faces']:
        if f['code'][0] != 4001:
            continue
        axis, high, value = _flat(f)
        a, b = env[axis]
        if a+EPS < value < b-EPS:
            if axis in stations:
                prior, pos = stations[axis]
                require(abs(pos-value) > EPS or prior == high,
                        '翼板同一高度出现反向面，需核实孔口是否切入内根')
                raise ValueError('角形料的内侧面不唯一')
            stations[axis] = high, value
    require(len(stations) == 2, '需两个相互垂直的角形料内侧面')
    x, = set(AXES) - stations.keys()
    legs = {}
    for axis, (high, value) in sorted(stations.items()):
        outside = env[axis][1-high]
        legs[axis] = dict(outer=outside, inner=value, high=high, normal='-+'[high]+axis,
                          span=sorted((outside, value)),
                          thickness=fmt(abs(number(value)-number(outside))))
    return x, legs


def _root(report, x, env, legs, patches):
    """A concave tangent quadrant spans both cut ends. Its flats start at the tangencies."""
    roots = []
    for f in report['faces']:
        kind, area, span = f['code']
        if kind != 4002:
            continue
        wall = _cylinder(f, span, area)
        if wall and wall['axis'] == x:
            roots.append(f)
    if not roots:
        return 0.
    require(len(roots) == 1, '内根沿下料方向存在多个弧面')
    f, = roots
    _, area, span = f['code']
    r = f['props'][6]
    expected = {x: env[x]}
    for axis, leg in legs.items():
        tip = env[axis][leg['high']]
        contact = leg['inner']+(2*leg['high']-1)*r
        require(abs(f['props'][AXES.index(axis)]-contact) <= EPS and abs(tip-leg['inner']) > r+EPS,
                '内根圆心与两翼切点不符或缺少可用直面')
        leg['tangent'] = contact
        expected[axis] = sorted((leg['inner'], contact))
    width = env[x][1]-env[x][0]
    require(f['rev'] and r > EPS and all(abs(a-b) <= EPS for a, b in zip(span, box(expected)))
            and isclose(area, pi*r*width/2, rel_tol=1e-5, abs_tol=.0001),
            '内根的材料侧、圆弧范围或贯通长度不符')
    patches['root'] = f
    return r


def _curve(face, x, env, legs, cuts, patches):
    _, area, bounds = face['code']
    wall = _cylinder(face, bounds, area)
    require(wall and wall['axis'] in legs, '弧面朝向与角形料两翼不符')
    z = wall['axis']
    y, = legs.keys()-{z}
    leg, other = legs[z], legs[y]
    front = other['high']
    tip = env[y][front]
    inward = 1-2*front
    center = dict(zip((a for a in AXES if a != z), wall['center']))
    u, v, r = center[x], center[y], face['props'][6]
    a, b = env[x]
    height = abs(tip-other.get('tangent', other['inner']))
    left, right = u-a, b-u
    extent = (v-tip)*inward
    expected = {z: leg['span']}
    side = ''
    if wall['complete']:
        require(wall['side'] == 'inner' and min(left, right, extent, height-extent) > r+EPS,
                '圆孔未完全落在可贯穿的单翼范围')
        kind, fraction = 'bore', 1
        expected.update({x: [u-r, u+r], y: [v-r, v+r]})
    elif wall['side'] == 'inner':
        require(abs(extent) <= EPS and min(left, right, height) > r+EPS,
                '半圆缺口中心须在实际端边且保留两侧实面')
        kind, fraction = 'notch', .5
        expected.update({x: [u-r, u+r], y: sorted((tip, tip+r*inward))})
    else:
        require(abs(extent-r) <= EPS and b-a > 2*r+EPS and height > r+EPS,
                '外圆角半径或端边相切位置不符')
        edge = 0 if left < right else 1
        require(abs((left, right)[edge]-r) <= EPS, '外圆角未与侧边相切')
        kind, fraction, side = 'corners', .25, str(edge)
        expected.update({x: sorted((env[x][edge], u)), y: sorted((tip, v))})
    depth = float(leg['thickness'])
    require(all(abs(p-q) <= EPS for p, q in zip(bounds, box(expected)))
            and isclose(area, 2*pi*r*depth*fraction, rel_tol=1e-5, abs_tol=.0001),
            '弧面角度、范围或贯穿厚度与实体不符')
    label = z+'.'+kind
    require(label+side not in patches, '同翼出现未能唯一识别的重复结构')
    patches[label+side] = face
    if kind == 'corners':
        require(label not in cuts or cuts[label]['radius'] == r, '两外角半径不相同')
        cuts[label] = dict(kind=kind, axis=z, radius=r)
    else:
        cuts[label] = dict(kind=kind, axis=z, center=center, radius=r)


def _leg_faces(axis, x, env, legs, cuts, patches, planes):
    """Check the two broad faces and all remaining portions of the free end."""
    key = axis+'.'
    y, = legs.keys()-{axis}
    leg, along = legs[axis], legs[y]
    a, b = env[x]
    tip = env[y][along['high']]
    corner = cuts.get(key+'corners', {}).get('radius', 0.)
    notch = cuts.get(key+'notch')
    bore = cuts.get(key+'bore')
    if corner:
        require(all(key+'corners'+str(i) in patches for i in (0, 1)), '外角应成对出现')
    left, right = a+corner, b-corner
    subtract = 2*(1-pi/4)*corner**2
    ends = [[left, right]]
    if notch:
        c, r = notch['center'][x], notch['radius']
        require(min(c-left, right-c) > r+EPS, '缺口与外圆角未隔开')
        ends = [[left, c-r], [c+r, right]]
        subtract += pi*r*r/2
    if bore:
        c, r = bore['center'], bore['radius']
        require(not notch or dist([c[x], c[y]], [notch['center'][x], tip]) > r+notch['radius']+EPS,
                '孔与半圆缺口相交')
        if corner:
            # Distance to the retained quadrant, in the two corner directions.
            dx = max(0, left-c[x], c[x]-right)
            dy = max(0, corner-abs(c[y]-tip))
            if r+EPS < corner:
                require(dx*dx+dy*dy < (corner-r-EPS)**2, '通孔与外圆角距离不足')
        subtract += pi*r*r
    for i, segment in enumerate(ends):
        _plane(planes, patches, key+'tip'+str(i), y, along['high'], tip, {axis: leg['span'], x: segment})
    outer = abs(tip-along['outer'])
    for k, side, start in (('inner', leg['high'], along.get('tangent', along['inner'])),
                           ('outer', 1-leg['high'], along['outer'])):
        area = abs(tip-start)*(b-a)-subtract
        require(area > 0, '翼板实面不足')
        _plane(planes, patches, key+k, axis, side, leg[k],
               {x: env[x], y: sorted((start, tip))}, area)
    return (outer-corner)*float(leg['thickness']), tip+(1-2*along['high'])*corner


def _references(report, hole, wall, opening, exit_face, diameter):
    """Resolve face references only after the geometry, side and actual entry are known."""
    indices = [f['j'] for f in report['faces'] if 'j' in f]
    for label, face in (('entry_face', opening), ('exit_face', exit_face),
                        ('mouth_face', wall), ('face', wall)):
        if label not in hole:
            continue
        i = hole[label]
        require(type(i) is int and face.get('j') == i and indices.count(i) == 1,
                f'本次孔口引用 {label} 与翼板实面不符')
    if 'mouth_diameter' in hole:
        require(abs(number(hole['mouth_diameter'])-number(diameter)) <= EPS, '入口实径与圆柱壁不符')
    for seg in hole.get('segments', []):
        require(('face' not in seg or seg['face'] == wall.get('j'))
                and ('feature' not in seg or seg['feature'] == hole.get('feature')),
                '通孔分段与孔特征或孔壁不符')
    if report.get('wizards'):
        refs = [w for w in report['wizards'] if w.get('feature') == hole.get('feature')]
        require(len(refs) == 1, '未唯一找到通孔特征')
        feature, = refs
        if 'codes' in feature:
            require(isinstance(feature['codes'], list) and wall.get('j') in feature['codes'],
                    '孔特征未指向已核实的圆柱壁')
        if feature.get('type') == 'SketchHole':
            require(feature.get('EndCondition') == 1 and
                    abs(number(feature.get('Diameter'))-number(diameter)) <= EPS, '简单孔特征与实测通孔不符')


def _records(report, shape, patches):
    """A complete wall is local to one leg. Never extend it to the overall box."""
    from process_stage import _check_record
    remaining = list(report['holes'])
    for key, item in shape['cuts'].items():
        if item['kind'] != 'bore':
            continue
        z = item['axis']
        leg = shape['legs'][z]
        i = AXES.index(z)
        candidates = []
        for surface, other in (('inner', 'outer'), ('outer', 'inner')):
            center = dict(item['center'], **{z: leg[surface]})
            xyz = [center[axis] for axis in AXES]
            for hole in remaining:
                point = _vector(hole.get('entry'), 3)
                if dist(point, xyz) <= EPS:
                    candidates.append((hole, surface, other))
        if not candidates:
            continue
        require(len(candidates) == 1, '孔口记录重复或两面都有入口')
        hole, surface, other = candidates[0]
        high = leg['high'] if surface == 'inner' else 1-leg['high']
        diameter = 2*item['radius']
        _check_record(report, hole, i, high, diameter, leg[surface], leg[other], True)
        _references(report, hole, patches[key], patches[z+'.'+surface], patches[z+'.'+other], diameter)
        item['entry'] = '-+'[high]+z
        remaining.remove(hole)
    require(not remaining, '角形料还有未核实的孔记录')
    if report.get('wizards'):
        names = [h.get('feature') for h in report['holes']]
        require(all(isinstance(name, str) and name for name in names), '原生孔记录缺少特征名')
        require(all(w.get('feature') in names for w in report['wizards']), '角形料还有未对应的孔特征')


def scan(report, info):
    require(not info['source_issues'] and not info['unsupported_faces'], '角形料存在未核实的曲面或问题')
    env = info['envelope']
    x, legs = _layout(report, env)
    patches, cuts, planes = {}, {}, []
    root = _root(report, x, env, legs, patches)
    for face in report['faces']:
        if face is patches.get('root'):
            continue
        if face['code'][0] == 4002:
            _curve(face, x, env, legs, cuts, patches)
        else:
            require(face['code'][0] == 4001, '仅支持两翼垂直的独立平面和圆柱面')
            planes.append(face)
    sizes = [float(leg['thickness']) for leg in legs.values()]
    area = (1-pi/4)*root**2-sizes[0]*sizes[1]
    spans = {}
    for z in legs:
        y, = legs.keys()-{z}
        strip, end = _leg_faces(z, x, env, legs, cuts, patches, planes)
        area += strip
        spans[y] = sorted((legs[y]['outer'], end))
    for i in (0, 1):
        _plane(planes, patches, x+'.side'+str(i), x, i, env[x][i], spans, area)
    require(not planes, '角形料还有未核实的外形面')
    shape = dict(width_axis=x, legs=legs, cuts=cuts, side_area_mm2=round(area, 6))
    if root:
        shape['root_radius'] = root
    _records(report, shape, patches)
    return shape, patches


def changes(old, new):
    require(old.get('root_radius') == new.get('root_radius'), '来料内根半径发生变化')
    require(old['width_axis'] == new['width_axis'] and old['legs'] == new['legs'],
            '角形料截面、厚度或方向发生变化')
    for key, before in old['cuts'].items():
        require(new['cuts'].get(key) == before, f'前序 {key} 消失、移动或形状发生变化')
    return {k: item for k, item in new['cuts'].items() if k not in old['cuts']}


def compare(before, after, result):
    """Do not fall back to full-block hole logic after losing an incoming angle section."""
    try:
        _layout(before, result['before']['envelope'])
    except ValueError:
        return None
    added = []
    try:
        require(not result['envelope_changes'], '角形料外形发生变化，需分开检查下料与局部加工')
        old, _ = scan(before, result['before'])
        new, patches = scan(after, result['after'])
        additions = changes(old, new)
        for key, cut in additions.items():
            if cut['kind'] == 'bore':
                _, area, span = patches[key]['code']
                added.append(_cylinder(patches[key], span, area))
        result['angle'] = dict(before=old, after=new, added=additions)
    except ValueError as exc:
        result['issues'].append(str(exc))
    return dict(result, status='hold' if result['issues'] else 'review_only',
                cylinders=dict(added=added, unmatched_before=[], changed=[]))
