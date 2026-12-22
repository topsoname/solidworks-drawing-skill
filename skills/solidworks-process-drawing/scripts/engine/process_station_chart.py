"""Audit partial axial process charts before all geometry or machine data are known."""
from collections import Counter
from math import ceil, floor

from process_chain import bounds, difference, fields, fmt, identifier, number, pair, require, spread


def _locations(data):
    rows = data['faces']
    require(isinstance(rows, list) and len(rows) > 1, '按坐标递增次序列出端面和台肩')
    normal = {}
    for entry in rows:
        require(isinstance(entry, list) and len(entry) == 2, '须指定面名及材料外法向')
        name, side = entry
        require(identifier(name) not in normal and side in ('-', '+'), '面名重复或法向无效')
        normal[name] = -1 if side == '-' else 1
    return normal


def _radial_spans(data, normal):
    """Bounds must cover each named face in every state, on a common axis."""
    if 'radial_spans_mm' not in data:
        return {}
    rows = data['radial_spans_mm']
    require(isinstance(rows, dict) and len(rows) >= 2, '须给出至少两个面的径向范围')
    result = {}
    for name, limits in rows.items():
        require(identifier(name) in normal, '径向范围引用了未登记面')
        lo, hi = bounds(limits)
        require(0 <= lo < hi, '径向范围须非负并有宽度')
        result[name] = lo, hi
    return result


def _removal_target(cut):
    require(not {'allowance_mm', 'minimum_removal_mm'}.issubset(cut),
            '切除量范围和单独下限只能填一种')
    if 'minimum_removal_mm' in cut:
        low = number(cut['minimum_removal_mm'])
        require(low > 0, '单独给出的最小切除量须为正')
        return low, None
    if 'allowance_mm' in cut:
        limits = bounds(cut['allowance_mm'])
        require(limits[0] >= 0, '切削余量下限不能为负')
        return limits
    return None


def _request(target):
    if target is None:
        return {}
    if target[1] is None:
        return dict(minimum_removal_mm=fmt(target[0]))
    return dict(required_mm=pair(target))


def _within(limits, target):
    low, high = limits
    return low > 0 and (target is None or
                        (low >= target[0] and (target[1] is None or high <= target[1])))


class _Audit:
    """Keep each physical cut once, even when it is later the datum for several other cuts."""

    def __init__(self, normal, origin, spans):
        self.spans = spans
        self.projections = []
        self.normal = normal
        self.order = list(normal)
        self.locations = {origin: Counter()}
        self.inputs, self.links = {}, {}
        self.rules, self.problems, self.unknown = [], [], []
        self.adjust = None
        self.stations, self.latest = {}, {}

    def _link(self, lohi, **context):
        token = 'x'+str(len(self.links)+1)
        self.inputs[token] = lohi
        self.links[token] = dict(**context, limits_mm=pair(lohi))
        return token

    def _rule(self, terms, kind, label, target=None):
        limits = spread(terms, self.inputs)
        valid = _within(limits, target)
        result = dict(kind=kind, label=label, terms=dict(terms), limits_mm=pair(limits),
                      within=valid, **_request(target))
        if not valid:
            self.problems.append(dict(result))
        self.rules.append((result, limits, target))
        return result

    def _direction(self, a, b):
        require(a in self.normal and b in self.normal and a != b, '两面未登记或重合')
        return 1 if self.order.index(a) < self.order.index(b) else -1

    def _clearance(self, a, b):
        if a not in self.spans or b not in self.spans:
            return 0
        x, y = self.spans[a], self.spans[b]
        return max(x[0]-y[1], y[0]-x[1], 0)

    def order_check(self, stage):
        known = [name for name in self.order if name in self.locations]
        for i, a in enumerate(known):
            # A radially separate neighbour cannot prove order transitively.
            # Check every other pair when disjoint radial spans are in use.
            for b in known[i+1:] if self.spans else known[i+1:i+2]:
                terms = difference(self.locations[b], self.locations[a])
                gap = self._clearance(a, b)
                if gap:
                    sep = spread(terms, self.inputs)
                    if sep[0] <= 0:
                        self.projections.append(dict(stage=stage, faces=[a, b], terms=terms,
                                                     signed_distance_mm=pair(sep),
                                                     radial_clearance_mm=fmt(gap)))
                else:
                    self._rule(terms, 'order', f'{stage} {a}→{b}')

    def incoming(self, origin, records):
        require(isinstance(records, dict), '来料坐标应从起始面逐一给出')
        pending = {}
        for name, values in records.items():
            require(identifier(name) != origin, '来料零点不能重复定位')
            ref = origin
            if isinstance(values, dict):
                fields(values, ('from', 'size_mm'))
                ref, values = identifier(values['from']), values['size_mm']
            direction = self._direction(ref, name)
            token = self._link(bounds(values, True), kind='incoming', datum=ref, face=name)
            pending[name] = ref, token, direction
        # Follow the actual dimension tree. A distance from the right blank end
        # shares every upstream link with that end, including the overall length.
        while pending:
            ready = [face for face, (ref, _, _) in pending.items() if ref in self.locations]
            require(ready, '来料起算面缺失或构成循环，无法追溯到零点')
            for face in ready:
                ref, token, direction = pending.pop(face)
                location = self.locations[ref].copy()
                location[token] = direction
                self.locations[face] = location
        self.order_check('incoming')

    def cut(self, entry, setup, datum, base, reached):
        fields(entry, ('face', 'size_mm'),
               ('pass_id', 'allowance_mm', 'minimum_removal_mm', 'adjust', 'from', 'stock_face'))
        name = identifier(entry['face'])
        require(name != datum, '不能在本次装夹中重切定位基准')
        ref = identifier(entry.get('from', datum))
        if ref != datum:
            require(ref in reached, '本刀的另一起算面须在此次装夹中先加工')
            # The previous cut already includes this setup's shared shift.
            base = self.locations[ref]
        sign = self._direction(ref, name)
        step_id = identifier(entry['pass_id']) if 'pass_id' in entry else None
        previous = reached.setdefault(name, set())
        require(not previous or (step_id and None not in previous and step_id not in previous),
                '同次装夹重切同一面时须为每一刀指定不同的 pass_id')
        previous.add(step_id)
        stamp = dict(pass_id=step_id) if step_id else {}
        tag = f'{name} [{step_id}]' if step_id else name
        size = bounds(entry['size_mm'], True)
        key = self._link(size, kind='cut', setup=setup, datum=ref, face=name, **stamp)
        # Keep the actual reference version, including earlier cuts in the same setup.
        self.stations[key] = (self.latest.get(ref), sign)
        self.latest[name] = key
        self._rule({key: 1}, 'working', f'{setup} {ref}→{tag}')
        if 'adjust' in entry:
            require(self.adjust is None, '只允许指定一个待调整工序尺寸')
            spec = entry['adjust']
            fields(spec, ('range_mm', 'increment_mm'))
            delta, grid = bounds(spec['range_mm']), number(spec['increment_mm'])
            require(grid > 0, '调整步距必须为正')
            self.adjust = key, delta, grid
        new = base.copy()
        new[key] = sign
        out = dict(face=name, distance=key, **stamp)
        if ref != datum:
            out['from'] = ref
        target = _removal_target(entry)
        prior = name
        if 'stock_face' in entry:
            # A local cut starts on material that shares the current parent
            # plane. Its uncut region survives independently after this step.
            prior = identifier(entry['stock_face'])
            require(name not in self.locations and prior in self.locations,
                    '新局部面须从现有材料面首次切出')
            require(self.normal[name] == self.normal[prior] == self._direction(name, prior),
                    '局部切入须从同侧材料面向内加工')
            if prior in self.spans and name in self.spans:
                p, q = self.spans[prior], self.spans[name]
                require(max(p[0], q[0]) < min(p[1], q[1]), '局部面与原材料面的径向范围未搭接')
            out['stock_face'] = prior
        if prior in self.locations:
            terms = difference(self.locations[prior], new, self.normal[name])
            out['removal'] = self._rule(terms, 'removal', f'{setup} {tag}', target)
        else:
            # A face introduced only by the first cut has no known incoming position.
            self.unknown.append(dict(setup=setup, face=name, **stamp))
            out['removal'] = None
            if target is not None:
                self.problems.append(dict(kind='unknown_stock', label=f'{setup} {tag}',
                                          **_request(target)))
        self.locations[name] = new
        if self._clearance(ref, name):
            # Even disjoint radii cannot reverse a specified working dimension.
            self._rule(difference(new, self.locations[ref], sign), 'order',
                       f'{setup} {ref}→{tag}')
        self.order_check(f'{setup}/{tag}')
        return out

    def run(self, row, ids):
        fields(row, ('id', 'datum', 'cuts'), ('shift_mm',))
        name, datum = identifier(row['id']), identifier(row['datum'])
        require(name not in ids and datum in self.locations, '装夹编号重复或基准尚未建立')
        ids.add(name)
        contents = row['cuts']
        require(isinstance(contents, list) and contents, '装夹内无加工面')
        base = self.locations[datum].copy()
        shared = None
        if 'shift_mm' in row:
            shared = self._link(bounds(row['shift_mm']), kind='shift', setup=name, datum=datum)
            base[shared] = 1
        reached = {}
        cuts = [self.cut(entry, name, datum, base, reached) for entry in contents]
        return dict(id=name, datum=datum, shift=shared, cuts=cuts)

    def check(self, check):
        fields(check, ('from', 'to', 'limits_mm'))
        a, b = map(identifier, (check['from'], check['to']))
        sign = self._direction(a, b)
        terms = difference(self.locations[b], self.locations[a], sign)
        return self._rule(terms, 'final', f'{a}→{b}', bounds(check['limits_mm'], True))

    def recheck(self, revised):
        checks = []
        for rule, _, target in self.rules:
            interval = spread(rule['terms'], revised)
            require(_within(interval, target), '工序尺寸修正后复核未通过')
            if rule['kind'] in ('removal', 'final'):
                checks.append(dict(kind=rule['kind'], label=rule['label'], limits_mm=pair(interval)))
        return checks

    def recommendation(self):
        if not self.adjust:
            return None
        token, (low, high), step = self.adjust
        first, last = ceil(low/step), floor(high/step)
        limiting = []

        def trim(i, j, rule):
            nonlocal first, last
            if i > first or j < last:
                limiting.append(dict(kind=rule['kind'], label=rule['label']))
            first, last = max(i, first), min(j, last)

        for rule, (a, b), target in self.rules:
            k = rule['terms'].get(token, 0)
            if not k:
                if not rule['within']:
                    trim(1, 0, rule)
                continue
            # Every cut and every separation must be strictly positive.
            edge = -a/(k*step)
            if k > 0:
                trim(floor(edge)+1, last, rule)
            else:
                trim(first, ceil(edge)-1, rule)
            if target is not None:
                need = (target[0]-a)/(k*step)
                if k > 0:
                    trim(ceil(need), last, rule)
                else:
                    trim(first, floor(need), rule)
                if target[1] is not None:
                    cap = (target[1]-b)/(k*step)
                    if k > 0:
                        trim(first, floor(cap), rule)
                    else:
                        trim(ceil(cap), last, rule)
        available = first <= last and not any(p['kind'] == 'unknown_stock' for p in self.problems)
        result = dict(distance=token, feasible_on_known_links=available, limiting=limiting,
                      increment_mm=fmt(step), applied=False)
        if available:
            delta = max(first, min(0, last))*step
            # Substitute in all chains again. Do not change any tolerance width.
            revised = dict(self.inputs)
            revised[token] = tuple(x+delta for x in revised[token])
            self.recheck(revised)
            result.update(on_grid_mm=pair((first*step, last*step)), nearest_change_mm=fmt(delta),
                          proposed_limits_mm=pair(revised[token]))
        return result


def axial_chart(data):
    fields(data, ('kind', 'units', 'faces', 'origin', 'setups', 'checks'),
           ('incoming', 'radial_spans_mm', 'joint_adjustment'))
    require(data['kind'] == 'axial' and data['units'] == 'mm', '轴向尺寸链以 mm 为单位')
    normal = _locations(data)
    origin = identifier(data['origin'])
    require(origin in normal, '原始起算面未登记')
    require(isinstance(data['setups'], list) and data['setups'] and
            isinstance(data['checks'], list) and data['checks'], '需要装夹顺序和成品核对尺寸')
    spans = _radial_spans(data, normal)
    audit = _Audit(normal, origin, spans)
    audit.incoming(origin, data.get('incoming', {}))
    ids = set()
    results = [audit.run(row, ids) for row in data['setups']]
    require(set(audit.locations) == set(normal), '存在未定位或未加工的登记面')
    checks = [audit.check(item) for item in data['checks']]
    extra = {}
    if 'joint_adjustment' in data:
        from process_station_adjust import joint_window
        require(audit.adjust is None, '联算时不得再给单刀调整条件')
        extra['joint_adjustment'] = joint_window(audit, data['joint_adjustment'])
    if spans:
        extra['radial_spans_mm'] = {key: pair(v) for key, v in spans.items()}
        extra['disjoint_projections'] = audit.projections
    return dict(kind='axial', scope='specified_linear_links', units='mm',
                status='hold' if audit.problems else 'review_only', approved=False, released=False,
                links=audit.links, setups=results, checks=checks, unknown_stock=audit.unknown,
                issues=audit.problems, adjustment=audit.recommendation(), **extra)
