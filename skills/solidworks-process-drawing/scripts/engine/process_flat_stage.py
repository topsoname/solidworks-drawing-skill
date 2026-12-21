"""Bind an end mill flat to the cut wall, return, end and optional 45° intersection."""
from collections import Counter
from copy import deepcopy
from math import acos, acosh, degrees, dist, hypot, pi, sqrt

from process_chain import fmt, number, require
from process_compare import AXES, EPS, _axis, _cylinder, _read, _vector, geometry_signature
from process_turning_stage import _check, match


def _token(face):
    return geometry_signature([face])


def _one(rows, label):
    require(len(rows) == 1, f'{label}未唯一对应')
    return rows[0]


def _segment(r, k):
    return r*r*acos(k/r)-k*sqrt(r*r-k*k) if r > k else 0.


def _slope(r, k):
    # Integral of the local chord as the radius varies one for one with z.
    return r*sqrt(r*r-k*k)-k*k*acosh(r/k) if r > k else 0.


class Section:
    """Local coordinates are depth from the end, outward radius and transverse position."""

    def __init__(self, change, old, spec):
        self.change = change
        self.source, self.end = change['source'], change['end']
        self.wall = old[self.source]
        self.i = AXES.index(self.wall['axis'])
        self.j = AXES.index(change['normal'][1])
        self.w = 3-self.i-self.j
        self.datum = number(old[self.end]['coordinate'])
        self.sign = 1 if old[self.end]['normal'][0] == '+' else -1
        self.side = 1 if change['normal'][0] == '+' else -1
        self.center = dict(zip([i for i in range(3) if i != self.i], self.wall['center']))
        self.edge = spec.get('chamfer')
        self.c = number(old[self.edge]['leg']) if self.edge else number(0)
        self.R = number(self.wall['diameter'])/2
        self.old = old

    def local(self, p):
        _vector(p, 3)
        return (self.sign*(float(self.datum)-p[self.i]),
                self.side*(p[self.j]-self.center[self.j]), p[self.w]-self.center[self.w])

    def _wall(self, f):
        code, area, box = f['code']
        if code != 4002:
            return False
        obj = _cylinder(f, box, area)
        return (obj and obj['side'] == 'outer'
                and all(obj[key] == self.wall[key] for key in ('axis', 'diameter', 'center'))
                and obj['span'] == self.wall.get('straight_span', self.wall['span']))

    def _end(self, f):
        code, _, box = f['code']
        return (code == 4001 and _axis(f['props']) == self.i and f['props'][self.i]*self.sign > 0
                and all(number(box[j]) == self.datum for j in (self.i, self.i+3)))

    def bind(self, before, after):
        def by(faces, test, name):
            return _one([f for f in faces if test(f)], name)
        was = before['faces']
        base = {'od': by(was, self._wall, '原外圆'), 'end': by(was, self._end, '原轴端')}
        if self.edge:
            key = self.old[self.edge]['wall']
            base['cone'] = by(was, lambda f: _token(f) == key, '原倒角')
        stayed = Counter(_token(f) for f in was)
        stayed.subtract(_token(f) for f in base.values())
        rest = []
        for f in after['faces']:
            k = _token(f)
            if stayed[k] > 0:
                stayed[k] -= 1
            else:
                rest.append(f)
        require(not any(stayed.values()) and len(rest) == len(base)+2,
                '保留面改变或未找到铣扁面和退刀台阶')
        faces = dict(od=by(rest, self._wall, '残余外圆'), end=by(rest, self._end, '轴端'))
        if self.edge:
            cone = by(rest, lambda f: f['code'][0] == 4003, '残余倒角')
            require(cone.get('rev') is False and cone.get('props') == base['cone']['props'],
                    '铣扁后倒角支承锥面改变')
            faces['cone'] = cone
        for role, axis, direction in [('plane', self.j, self.side), ('step', self.i, self.sign)]:
            f = by(rest, lambda x: x is not faces['end'] and x['code'][0] == 4001
                   and _axis(x['props']) == axis and x['props'][axis]*direction > 0,
                   '铣扁平面' if role == 'plane' else '铣扁台阶')
            faces[role] = f
        self.faces, self.base = faces, base
        self.ids = {k: _token(f) for k, f in faces.items()}
        all_ids = [_token(f) for f in after['faces']]
        require(len(set(all_ids)) == len(all_ids) and len(set(self.ids.values())) == len(faces),
                '铣扁轮廓邻面身份不唯一')
        self.pairs = {}
        rows = after.get('end_flat_edges')
        require(isinstance(rows, list) and rows, '缺少轴端有限边及邻面，请重新 inspect')
        lookup = {v: k for k, v in self.ids.items()}
        for row in rows:
            pair = row.get('faces') if isinstance(row, dict) else None
            require(isinstance(pair, list) and len(pair) == 2 and pair[0] != pair[1]
                    and all(f in all_ids for f in pair), '有限边与本序模型面不对应')
            a, b = [lookup.get(t) for t in pair]
            if a and b:
                ends = row.get('ends')
                require(isinstance(ends, list) and len(ends) == 2, '缺少铣扁边端点')
                for p in ends:
                    _vector(p, 3)
                _vector([row.get('length')], 1)
                self.pairs.setdefault(tuple(sorted((a, b))), []).append(row)
            else:
                require(not {'plane', 'step', 'cone'}.intersection((a, b)),
                        '铣扁轮廓与未指定面相交')

    def take(self, a, b):
        return self.pairs.pop(tuple(sorted((a, b))), [])

    def _line(self, row, targets):
        measured = sorted(self.local(p) for p in row['ends'])
        require(row.get('kind') == 3001
                and max(dist(p, q) for p, q in zip(measured, sorted(targets))) <= 1e-6
                and abs(row['length']-dist(*targets)) <= 1e-6,
                '铣扁边的端点、方向或实长不符')

    def _arc(self, a, b, position, radius, swept, chord):
        row = _one(self.take(a, b), '所需圆弧')
        circle = row.get('circle')
        require(row.get('kind') == 3002 and isinstance(circle, dict), '缺少实际圆边')
        d, angle = _vector([circle.get('diameter'), circle.get('sweep')], 2)
        key = geometry_signature([self.faces[a], self.faces[b]])
        require(circle.get('faces') == key and _axis(_vector(circle.get('normal'), 3)) == self.i
                and dist(self.local(circle.get('center')), (position, 0., 0.)) <= 1e-6
                and abs(d-2*radius) <= 1e-6 and abs(angle-degrees(swept)) <= 1e-5
                and abs(row['length']-radius*swept) <= 1e-6, '残余圆弧的相邻面、轴心、直径或弧长错误')
        p, q = sorted(self.local(x) for x in row['ends'])
        if chord is None:
            require(dist(p, q) <= 1e-6 and abs(hypot(*p[1:])-radius) <= 1e-6
                    and abs(p[0]-position) <= 1e-6, '倒角端圆未闭合')
        else:
            require(dist(p, (position, self.k, -chord)) <= 1e-6 and
                    dist(q, (position, self.k, chord)) <= 1e-6, '圆弧与铣扁两侧不相接')
        return row

    def _hyperbolas(self, leg, big, small, tip):
        rows = self.take('plane', 'cone')
        expected = [(-big, -small), (small, big)] if tip != 'short' else [(-big, big)]
        require(len(rows) == len(expected), '平面与倒角相交的曲线数不符')
        spans = []
        for row in rows:
            pts = row.get('samples')
            require(row.get('kind') == 3004 and isinstance(pts, list) and len(pts) == 9,
                    '铣扁与倒角须读回实际双曲线及中间点')
            points = [self.local(p) for p in pts]
            ends = sorted(self.local(p) for p in row['ends'])
            require(all(dist(p, q) <= 1e-6 for p, q in zip(ends, sorted((points[0], points[-1]))))
                    and dist(*ends)-1e-6 <= row['length'] <= 2**.5*dist(*ends)+1e-6,
                    '倒角交线端点或长度不符')
            if points[-1][2] < points[0][2]:
                points.reverse()
            require(all(p[2] < q[2] for p, q in zip(points, points[1:])), '倒角交线回折')
            spans.append((points[0][2], points[-1][2]))
            for z, y, x in points:
                require(-1e-6 <= z <= leg+1e-6 and abs(y-self.k) <= 1e-6
                        and abs(hypot(y, x)-float(self.R-self.c)-z) <= 1e-6,
                        '双曲线采样点偏离铣扁平面或锥面')
        require(all(dist(a, b) <= 1e-6 for a, b in zip(sorted(spans), expected)),
                '倒角两侧交线跨度或切点不符')
        return sorted(rows, key=lambda row: row['ends'])

    def _areas(self, length, R, c):
        k, r = self.k, R-c
        width = 2*sqrt(R**2-k**2)
        full = length-c
        step, cap = _segment(R, k), _segment(r, k)
        areas = {name: f['code'][1] for name, f in self.base.items()}
        areas['od'] -= 2*R*acos(k/R)*full
        areas['end'] -= cap
        areas['step'] = step
        areas['plane'] = width*full + _slope(R, k)-_slope(r, k)
        if c:
            areas['cone'] -= sqrt(2)*(step-cap)
        # GetArea is approximate, especially on a trimmed cone. Never apply this
        # geometric consistency check as an allowance on a dimension.
        for label, area in areas.items():
            actual = self.faces[label]['code'][1]
            require(area > 0 and abs(area-actual) <= max(.0001, EPS*2*(length+R), area*1e-5),
                    f'{label} 留存面积与实际铣扁轮廓不符')
        return {key: f['code'][1] for key, f in self.faces.items()}

    def references(self):
        """Establish the tip and actual OD from circular edges before measuring the cut."""
        def station(a, b):
            row = _one(self.pairs.get(tuple(sorted((a, b))), []), '轴端基准圆边')
            arc = row.get('circle')
            require(row.get('kind') == 3002 and isinstance(arc, dict), '缺少轴端圆边参数')
            center = _vector(arc.get('center'), 3)
            diameter, = _vector([arc.get('diameter')], 1)
            return center, number(diameter)/2
        center, radius = station('step', 'od')
        tip, small = station('end', 'cone' if self.edge else 'od')
        require(number(tip[self.i]) == self.datum and self.R == radius == small+self.c
                and all(number(center[j]) == number(self.center[j]) == number(tip[j])
                        for j in self.center), '实际轴端或外径与来料不一致')
        self.datum = number(tip[self.i])
        self.R = radius
        self.center = {j: center[j] for j in self.center}

    def measure(self):
        self.references()
        base = _one(self.take('step', 'plane'), '铣扁台阶直边')
        p, q = base['ends']
        length = self.sign*(self.datum-number(p[self.i]))
        at = number(p[self.j])
        k = self.side*(at-number(self.center[self.j]))
        require(p[self.j] == q[self.j] and p[self.i] == q[self.i]
                and 0 < k < self.R and length > self.c, '铣扁台阶直边标高、法向或轴向位置错误')
        self.k = float(k)
        d = dict(depth=self.R-k, across=self.R+k)
        by = self.change['controlled']
        _check(d[by], self.change['limits'], '铣扁控制尺寸 '+by)
        _check(length, self.change['length'], '轴端到铣扁台阶')
        leg, span, R = map(float, (self.c, length, self.R))
        large = sqrt(float(self.R**2-k**2))
        r = self.R-self.c
        end_gap = max(0, k-r)
        small = sqrt(max(0., float(r**2-k**2)))
        contact = 'chord' if k < r else 'short' if k > r else 'tangent'
        x = self.k
        for key, axis in [('plane', self.j), ('step', self.i)]:
            box = self.faces[key]['code'][2]
            require(all(abs(box[i]-p[axis]) <= EPS for i in (axis, axis+3)),
                    '铣扁有限边与实际平面或台阶不重合')
        box = self.faces['plane']['code'][2]
        require(max(abs(box[self.w+i]-self.center[self.w]-s*large)
                    for i, s in ((0, -1), (3, 1))) <= EPS, '铣扁横向范围未对应两侧弦端')
        self._line(base, [(span, x, -large), (span, x, large)])
        lines = self.take('plane', 'od')
        require(len(lines) == 2, '铣扁两侧须有两条轴向边')
        lines.sort(key=lambda row: row['ends'][0][self.w])
        for line, y in zip(lines, (-large, large)):
            self._line(line, [(leg, x, y), (span, x, y)])
        arc = self._arc('step', 'od', span, R, 2*acos(x/R), large)
        self._arc('od', 'cone' if self.edge else 'end', leg, R, 2*pi-2*acos(x/R), large)
        curves = []
        if self.edge:
            curves = self._hyperbolas(leg, large, small, contact)
            sweep = 2*pi-2*acos(x/float(r)) if k < r else 2*pi
            self._arc('cone', 'end', 0., float(r), sweep, small if k < r else None)
        end = None
        if contact == 'chord':
            end = _one(self.take('plane', 'end'), '端面铣扁直边')
            self._line(end, [(0., x, -small), (0., x, small)])
        require(not self.pairs, '铣扁或锥面有未对应的有限边')
        areas = self._areas(span, R, leg)
        item = dict(kind='end_flat', source=self.source, end=self.end, normal=self.change['normal'],
                    controlled=by, coordinate=p[self.j], station=p[self.i], axis_distance=fmt(k),
                    depth=fmt(d['depth']), across=fmt(d['across']), length=fmt(length),
                    full_width=base['length'], end_width=end['length'] if end else 0.,
                    flat_length=fmt(length-end_gap), full_width_length=fmt(length-self.c),
                    end_gap=fmt(end_gap), end_contact=contact, faces=self.ids, areas=areas)
        return item, dict(base=base, return_arc=arc, sides=lines, end=end, curves=curves)

def verify(row, before, after, same_frame):
    require(same_frame is True, '铣扁前后须确认同一坐标系、方向和单位')
    a, old = match(row['incoming'], before)
    b, _, _ = _read(after)
    require(a['model_digest'] != b['model_digest'] or a['config'] != b['config'],
            '两序模型及配置完全相同')
    require(not b['source_issues'] and not after.get('wizards') and not after['holes']
            and b['unsupported_faces'] == a.get('external_chamfers', 0),
            '铣扁后出现未对应的孔或额外曲面')
    change, = row['changes']
    name = change['feature']
    section = Section(change, old, row['outgoing'][name])
    section.bind(before, after)
    flat, edges = section.measure()
    new = deepcopy(old)
    new[name] = flat
    new[section.source].update(interrupted_by=name, wall=section.ids['od'])
    new[section.end].update(face=section.ids['end'])
    if section.edge:
        # The parent radii are still known. The original closed edges no longer exist.
        chamfer = new[section.edge]
        del chamfer['od'], chamfer['flat']
        chamfer.update(interrupted_by=name, wall=section.ids['cone'])
    b.update(unsupported_faces=0, external_chamfers=a.get('external_chamfers', 0))
    record = dict(method='mill_flat', feature=name, **flat)
    result = dict(status='review_only', geometry=dict(before=a, after=b, actual=[record], issues=[]),
                  incoming=old, outgoing=new, view_from={name: flat['normal'],
                                                         section.end: old[section.end]['normal']},
                  flat_views=dict(feature=name, end=section.end), flat_edges=edges,
                  groups=[], depths={}, chains={})
    for k in ('profile', 'control', 'context_only', 'changes', 'fixture', 'distances',
              'locate', 'clamp', 'inspect_from'):
        result[k] = row[k]
    from process_axial import measure
    from process_texture import bind
    result['axial_paths'] = measure(row, new)
    bind(result, row)
    if 'grip' in row['fixture']:
        from process_grip import measured
        result['grip'] = measured(row['fixture']['grip'], row['changes'], old, new)
    return result
