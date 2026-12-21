"""Rounded base with two upright lugs. Resolve full walls in each individual plate."""
from math import dist, hypot, isclose, pi

from process_chain import require
from process_compare import AXES, EPS, _axis, _cylinder, _vector
from process_panel import _flat, _plane, _take


def _sign(axis):
    return 1 if axis[0] == '+' else -1


def _oriented(axis, values):
    return list(values) if axis[0] == '+' else [-x for x in reversed(values)]


def _inside(report, env):
    """Determine the length and height directions from five interior faces."""
    inner = {k: [] for k in AXES}
    for f in report['faces']:
        if f['code'][0] == 4001:
            k, high, t = _flat(f)
            if env[k][0]+EPS < t < env[k][1]-EPS:
                inner[k].append((t, high))
    floor, shoulder, sides = [], [], []
    for k, data in inner.items():
        row = sorted(data)
        if len(row) == 1:
            floor.append(('-+'[row[0][1]]+k, row[0][0]))
        elif len(row) == 2 and row[0] == row[1]:
            shoulder.append(('+-'[row[0][1]]+k, row[0][0]))
        elif (len(row) == 2 and row[0][1] == 1 and row[1][1] == 0
              and row[1][0]-row[0][0] > EPS):
            sides.append((k, row[0][0], row[1][0]))
    require(floor and shoulder and sides, '须有一处台面、两处同向肩面和相向的两耳内侧面')
    z, deck = floor[0]
    x, start = shoulder[0]
    y, a, b = sides[0]
    return x, y, z, _sign(x)*start, _sign(z)*deck, a, b


def _arc(faces, patches, key, axis, center, span, radius, limits):
    def fits(face):
        kind, area, box = face['code']
        if kind != 4002 or face.get('rev') is not False:
            return False
        curve = _cylinder(face, box, area)
        if not curve or curve['axis'] != axis or abs(curve['diameter']-2*radius) > EPS:
            return False
        expected = [center[k] for k in AXES if k != axis]
        extent = {axis: span, **limits}
        bounds = [extent[k][i] for i in (0, 1) for k in AXES]
        return (dist(expected, curve['center']) <= EPS and
                all(abs(x-y) <= EPS for x, y in zip(bounds, box)) and
                isclose(area, pi*radius*(span[1]-span[0]), abs_tol=.0002, rel_tol=1e-5))
    _take(faces, patches, key, fits)


def _bores(faces, patches, f):
    result = {}
    y, z = f['width_axis'], f['height']
    base = _oriented(z, (f['bottom'], f['deck']))
    for face in faces[:]:
        kind, area, box = face['code']
        if kind != 4002 or not face['rev']:
            continue
        wall = _cylinder(face, box, area)
        require(wall and wall['complete'], '孔壁带缺口、斜孔或非全圆柱')
        axis, span = wall['axis'], wall['span']
        center = {k: face['props'][i] for i, k in enumerate(AXES) if k != axis}
        require(axis in (y, z[1]), '孔轴与底板、两耳均不垂直')
        if axis == y:
            matches = [k for k, lug in f['lugs'].items() if dist(span, lug['span']) <= EPS]
            require(len(matches) == 1, '孔壁未贯穿单片耳板或跨过了两耳间的空隙')
            port, = matches
        else:
            require(dist(span, base) <= EPS, '底板孔壁未止于两个实际底板面')
            port = 'pad'
        require(port not in result, '同一板上有多段孔壁，需另核')
        result[port] = dict(axis=axis, span=span, center=center, diameter=wall['diameter'])
        patches['bore.'+port] = face
        faces.remove(face)
    return result


def _hole_area(f, key):
    if key not in f['bores']:
        return 0
    bore = f['bores'][key]
    radius = bore['diameter']/2
    x, y, z = f['length'], f['width_axis'], f['height']
    u = bore['center'][x[1]]*_sign(x)
    if key == 'pad':
        a, b = f['across']
        r = (b-a)/2
        v = bore['center'][y]
        require(hypot(min(u-f['toe']-r, 0), v-(a+b)/2)+radius < r-EPS
                and u+radius < f['shoulder']-EPS, '底孔切入外圆弧、侧面或立耳')
    else:
        v = bore['center'][z[1]]*_sign(z)
        a, b = f['shoulder'], f['end']
        r = (b-a)/2
        lug = f['lugs'][key]
        require(hypot(u-(a+b)/2, max(v-lug['tangent'], 0))+radius < r-EPS
                and f['deck']+EPS < v-radius and v+radius < f['top']-EPS,
                f'{key} 孔切入耳板边界或台面')
    return pi*radius**2


def _faces(f, faces, patches):
    x, y, z = f['length'], f['width_axis'], f['height']
    xx, zz = x[1], z[1]
    a, b, c = f['toe'], f['shoulder'], f['end']
    w0, w1 = f['across']
    lo, floor, hi = f['bottom'], f['deck'], f['top']
    half = (w1-w0)/2
    width = c-b
    front, rear = a+half, (b+c)/2
    rise = hi-floor
    require(front < b-EPS and rise > width/2+EPS, '立耳不能与底板前端相交，圆头须高出台面')
    _arc(faces, patches, 'toe', zz, {xx: front*_sign(x), y: (w0+w1)/2},
         _oriented(z, [lo, floor]), half, {xx: _oriented(x, [a, front]), y: [w0, w1]})
    pad = (c-front)*2*half+pi*half**2/2-_hole_area(f, 'pad')
    area = pad
    end = 2*half*(floor-lo)
    top_end = floor
    for key, lug in f['lugs'].items():
        span = lug['span']
        thick = span[1]-span[0]
        tangent = lug['tangent']
        projection = width*(tangent-floor)
        if tangent < hi:
            _arc(faces, patches, 'crown.'+key, y, {xx: rear*_sign(x), zz: tangent*_sign(z)}, span,
                 width/2, {xx: _oriented(x, [b, c]), zz: _oriented(z, [tangent, hi])})
            projection += pi*width**2/8
        else:
            _plane(faces, patches, 'top.'+key, zz, z[0] == '+', hi*_sign(z),
                   {xx: _oriented(x, [b, c]), y: span})
        projection -= _hole_area(f, key)
        area -= width*thick
        end += thick*(tangent-floor)
        top_end = max(tangent, top_end)
        side = int(key[0] == '+')
        _plane(faces, patches, 'shoulder.'+key, xx, x[0] == '-', b*_sign(x),
               {y: span, zz: _oriented(z, [floor, tangent])})
        _plane(faces, patches, 'inner.'+key, y, 1-side, span[1-side],
               {xx: _oriented(x, [b, c]), zz: _oriented(z, [floor, hi])}, projection)
        _plane(faces, patches, 'outer.'+key, y, side, span[side],
               {xx: _oriented(x, [front, c]), zz: _oriented(z, [lo, hi])},
               projection+(c-front)*(floor-lo))
    limits = {xx: _oriented(x, [a, c]), y: [w0, w1]}
    _plane(faces, patches, 'bottom', zz, z[0] == '-', lo*_sign(z), limits, pad)
    _plane(faces, patches, 'deck', zz, z[0] == '+', floor*_sign(z), limits, area)
    _plane(faces, patches, 'end', xx, x[0] == '+', c*_sign(x),
           {y: [w0, w1], zz: _oriented(z, [lo, top_end])}, end)
    require(not faces, '还有未对应的附加轮廓、孔或表面')


def _records(report, f, patches):
    from process_angle import _references
    from process_stage import _check_record
    pending = list(report['holes'])
    for key, wall in f['bores'].items():
        axis = wall['axis']
        outside = f['height'] if key == 'pad' else key
        labels = ('bottom', 'deck') if key == 'pad' else ('inner.'+key, 'outer.'+key)
        if outside[0] == '-':
            labels = labels[::-1]
        found = []
        for i, end in enumerate(wall['span']):
            entry = {**wall['center'], axis: end}
            for item in pending:
                if dist(_vector(item.get('entry'), 3), [entry[k] for k in AXES]) <= EPS:
                    found.append((item, i))
        if found:
            require(len(found) == 1, '一道孔壁有多个入口记录')
            item, i = found[0]
            span, diameter = wall['span'], wall['diameter']
            _check_record(report, item, AXES.index(axis), i, diameter, span[i], span[1-i], True)
            _references(report, item, patches['bore.'+key], patches[labels[i]],
                        patches[labels[1-i]], diameter)
            wall['entry'] = '-+'[i]+axis
            pending.remove(item)
    require(not pending, '存在未核实的孔记录')
    if report.get('wizards'):
        labels = [r.get('feature') for r in report['holes']]
        require(all(isinstance(k, str) and k for k in labels)
                and all(w.get('feature') in labels for w in report['wizards']), '存在未核实的原生孔特征')


def scan(report, info):
    env = info['envelope']
    x, y, z, shoulder, deck, w2, w3 = _inside(report, env)
    faces, patches = list(report['faces']), {}
    w0, w1 = env[y]
    a, c = _oriented(x, env[x[1]])
    lo, hi = _oriented(z, env[z[1]])
    f = dict(length=x, height=z, width_axis=y, across=[w0, w1], bottom=lo, top=hi, toe=a, end=c,
             deck=deck, shoulder=shoulder, lugs={})
    for side, span in (('-'+y, [w0, w2]), ('+'+y, [w3, w1])):
        outer = [g for g in faces if g['code'][0] == 4002 and not g['rev']
                 and _axis(g['props'][3:6]) == AXES.index(y) and
                 abs(g['code'][2][AXES.index(y)]-span[0]) <= EPS]
        tangent = hi-(c-shoulder)/2 if outer else hi
        f['lugs'][side] = dict(span=span, tangent=tangent)
    f['bores'] = _bores(faces, patches, f)
    _faces(f, faces, patches)
    _records(report, f, patches)
    return f, patches


def blank(report, info):
    env = info['envelope']
    faces, patches = report['faces'][:], {}
    require(not report['holes'] and not report.get('wizards'), '方料含孔记录')
    for k in AXES:
        for i in (0, 1):
            _plane(faces, patches, '-+'[i]+k, k, i, env[k][i], env)
    require(not faces, '来料不是完整六面方料')
    return dict(block=env), patches


def changes(old, new):
    events = []
    if 'block' in old:
        x, y, z = new['length'], new['width_axis'], new['height']
        require(old['block'] == {x[1]: _oriented(x, (new['toe'], new['end'])), y: new['across'],
                                 z[1]: _oriented(z, (new['bottom'], new['top']))},
                '轮廓加工时方料的端面或底面同时发生变化')
        events.append(dict(cut='fork_profile'))
    else:
        for key in ('length', 'width_axis', 'height', 'across', 'top', 'toe', 'end', 'deck', 'shoulder'):
            require(old[key] == new[key], f'前序叉形轮廓 {key} 发生变化')
        require(new['bottom'] >= old['bottom'], '底面向外增加材料')
        if new['bottom'] > old['bottom']:
            events.append(dict(cut='face_bottom'))
    for side, item in new['lugs'].items():
        prior = old.get('lugs', {}).get(side)
        if prior:
            require(item['span'] == prior['span'], '耳板厚度或内侧面位置改变')
            require(item['tangent'] <= prior['tangent'], '已切去的耳顶材料恢复')
        if item['tangent'] < (prior['tangent'] if prior else new['top']):
            events.append(dict(cut='round_lug', port=side))
    bores = old.get('bores', {})
    for key in bores:
        require(key in new['bores'], f'前序 {key} 孔消失')
    for key, wall in sorted(new['bores'].items()):
        if key not in bores:
            events.append(dict(cut='open_bore', port=key))
            continue
        prior = bores[key]
        require(wall['center'] == prior['center'], f'{key} 孔轴移动')
        require(key == 'pad' or wall['span'] == prior['span'], f'{key} 孔壁范围改变')
        require(wall['diameter'] >= prior['diameter'], f'{key} 实际孔径缩小')
        if wall['diameter'] > prior['diameter']:
            events.append(dict(cut='enlarge_bore', port=key))
    return events


def compare(before, after, result):
    def candidate(report, info):
        if not any(f['code'][0] == 4002 and not f['rev'] for f in report['faces']):
            return False
        try:
            _inside(report, info['envelope'])
            return True
        except ValueError:
            return False

    a, b = result['before'], result['after']
    shaped = candidate(before, a)
    if not shaped and not candidate(after, b):
        return None
    added, changed = [], []
    try:
        prior, _ = (scan if shaped else blank)(before, a)
        current, _ = scan(after, b)
        actions = changes(prior, current)
        for key, wall in current['bores'].items():
            old = prior.get('bores', {}).get(key)
            if old is None:
                added.append(dict(wall, port=key, complete=True, side='inner'))
            elif wall != old:
                changed.append(dict(port=key, before=old, after=wall))
        result['fork'] = dict(before=prior, after=current, actions=actions)
    except ValueError as exc:
        result['issues'].append(str(exc))
    return dict(result, status='hold' if result['issues'] else 'review_only',
                cylinders=dict(added=added, unmatched_before=[], changed=changed))
