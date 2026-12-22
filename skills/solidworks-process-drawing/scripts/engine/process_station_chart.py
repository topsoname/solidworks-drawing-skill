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


class _Audit:
    """Keep each physical cut once, even when it is later the datum for several other cuts."""

    def __init__(self, normal, origin):
        self.normal = normal
        self.order = list(normal)
        self.locations = {origin: Counter()}
        self.inputs, self.links = {}, {}
        self.rules, self.problems, self.unknown = [], [], []
        self.adjust = None

    def _link(self, lohi, **context):
        token = 'x'+str(len(self.links)+1)
        self.inputs[token] = lohi
        self.links[token] = dict(**context, limits_mm=pair(lohi))
        return token

    def _rule(self, terms, kind, label, target=None):
        limits = spread(terms, self.inputs)
        valid = limits[0] > 0 and (target is None or
                                  target[0] <= limits[0] and limits[1] <= target[1])
        result = dict(kind=kind, label=label, terms=dict(terms), limits_mm=pair(limits),
                      within=valid)
        if target is not None:
            result['required_mm'] = pair(target)
        if not valid:
            self.problems.append(dict(result))
        self.rules.append((result, limits, target))
        return result

    def _direction(self, a, b):
        require(a in self.normal and b in self.normal and a != b, '两面未登记或重合')
        return 1 if self.order.index(a) < self.order.index(b) else -1

    def order_check(self, stage):
        known = [name for name in self.order if name in self.locations]
        for a, b in zip(known, known[1:]):
            self._rule(difference(self.locations[b], self.locations[a]), 'order', f'{stage} {a}→{b}')

    def incoming(self, origin, records):
        require(isinstance(records, dict), '来料坐标应从起始面逐一给出')
        for name, values in records.items():
            direction = self._direction(origin, name)
            token = self._link(bounds(values, True), kind='incoming', datum=origin, face=name)
            self.locations[name] = Counter({token: direction})
        self.order_check('incoming')

    def cut(self, entry, setup, datum, base, reached):
        fields(entry, ('face', 'size_mm'), ('allowance_mm', 'adjust'))
        name = identifier(entry['face'])
        sign = self._direction(datum, name)
        require(name not in reached, '同次装夹重复切削同一面需分开核对')
        reached.add(name)
        size = bounds(entry['size_mm'], True)
        key = self._link(size, kind='cut', setup=setup, datum=datum, face=name)
        self._rule({key: 1}, 'working', f'{setup} {datum}→{name}')
        if 'adjust' in entry:
            require(self.adjust is None, '只允许指定一个待调整工序尺寸')
            spec = entry['adjust']
            fields(spec, ('range_mm', 'increment_mm'))
            delta, grid = bounds(spec['range_mm']), number(spec['increment_mm'])
            require(grid > 0, '调整步距必须为正')
            self.adjust = key, delta, grid
        new = base.copy()
        new[key] = sign
        out = dict(face=name, distance=key)
        target = None
        if 'allowance_mm' in entry:
            target = bounds(entry['allowance_mm'])
            require(target[0] >= 0, '切削余量下限不能为负')
        if name in self.locations:
            terms = difference(self.locations[name], new, self.normal[name])
            out['removal'] = self._rule(terms, 'removal', f'{setup} {name}', target)
        else:
            # A face introduced only by the first cut has no known incoming position.
            self.unknown.append(dict(setup=setup, face=name))
            out['removal'] = None
            if target is not None:
                self.problems.append(dict(kind='unknown_stock', label=f'{setup} {name}',
                                          required_mm=pair(target)))
        self.locations[name] = new
        self.order_check(f'{setup}/{name}')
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
        reached = set()
        cuts = [self.cut(entry, name, datum, base, reached) for entry in contents]
        return dict(id=name, datum=datum, shift=shared, cuts=cuts)

    def check(self, check):
        fields(check, ('from', 'to', 'limits_mm'))
        a, b = map(identifier, (check['from'], check['to']))
        sign = self._direction(a, b)
        terms = difference(self.locations[b], self.locations[a], sign)
        return self._rule(terms, 'final', f'{a}→{b}', bounds(check['limits_mm'], True))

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
                cap = (target[1]-b)/(k*step)
                if k < 0:
                    need, cap = cap, need
                trim(ceil(need), floor(cap), rule)
        available = first <= last and not any(p['kind'] == 'unknown_stock' for p in self.problems)
        result = dict(distance=token, feasible_on_known_links=available, limiting=limiting,
                      increment_mm=fmt(step), applied=False)
        if available:
            delta = max(first, min(0, last))*step
            # Substitute in all chains again. Do not change any tolerance width.
            revised = dict(self.inputs)
            revised[token] = tuple(x+delta for x in revised[token])
            for rule, _, target in self.rules:
                p, q = spread(rule['terms'], revised)
                require(p > 0 and (target is None or target[0] <= p and q <= target[1]),
                        '工序尺寸修正后复核未通过')
            result.update(on_grid_mm=pair((first*step, last*step)), nearest_change_mm=fmt(delta),
                          proposed_limits_mm=pair(revised[token]))
        return result


def axial_chart(data):
    fields(data, ('kind', 'units', 'faces', 'origin', 'setups', 'checks'), ('incoming',))
    require(data['kind'] == 'axial' and data['units'] == 'mm', '轴向尺寸链以 mm 为单位')
    normal = _locations(data)
    origin = identifier(data['origin'])
    require(origin in normal, '原始起算面未登记')
    require(isinstance(data['setups'], list) and data['setups'] and
            isinstance(data['checks'], list) and data['checks'], '需要装夹顺序和成品核对尺寸')
    audit = _Audit(normal, origin)
    audit.incoming(origin, data.get('incoming', {}))
    ids = set()
    results = [audit.run(row, ids) for row in data['setups']]
    require(set(audit.locations) == set(normal), '存在未定位或未加工的登记面')
    checks = [audit.check(item) for item in data['checks']]
    return dict(kind='axial', scope='specified_linear_links', units='mm',
                status='hold' if audit.problems else 'review_only', approved=False, released=False,
                links=audit.links, setups=results, checks=checks, unknown_stock=audit.unknown,
                issues=audit.problems, adjustment=audit.recommendation())
