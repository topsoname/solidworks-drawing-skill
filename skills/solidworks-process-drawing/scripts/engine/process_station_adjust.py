"""Simultaneous shifts of selected axial work dimensions on a common increment."""
from collections import Counter
from math import ceil, floor

from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _requests(links, spec):
    fields(spec, ('basis', 'increment_mm', 'items'))
    basis, step = identifier(spec['basis']), number(spec['increment_mm'])
    items = spec['items']
    require(step > 0 and isinstance(items, list) and len(items) >= 2,
            '联算须给出正步距和至少两个可调整的工序尺寸')
    lookup = {(link['setup'], link['face'], link.get('pass_id')): token
              for token, link in links.items() if link['kind'] == 'cut'}
    selected = {}
    for item in items:
        fields(item, ('setup', 'face', 'range_mm'), ('pass_id',))
        tag = identifier(item['pass_id']) if 'pass_id' in item else None
        key = identifier(item['setup']), identifier(item['face']), tag
        require(key in lookup, '调整项的装夹、加工面和刀次须与记录一致')
        token = lookup[key]
        require(token not in selected, '同一刀不能重复调整')
        a, b = bounds(item['range_mm'])
        selected[token] = ceil(a/step), floor(b/step)
    return basis, step, selected


def _edges(stations, selected):
    # The displacement of a fixed cut follows its reference. A variable
    # distance is a signed difference between two station displacements.
    anchors = {None: 0}
    ends = {}
    for token, (prior, sign) in stations.items():
        ref = anchors[prior]
        if token not in selected:
            anchors[token] = ref
            continue
        cur = anchors[token] = len(ends)+1
        ends[token] = (ref, cur) if sign == 1 else (cur, ref)
    return ends


def _span(terms, ends):
    delta = Counter()
    for token, factor in terms.items():
        if token in ends:
            a, b = ends[token]
            delta[a] -= factor
            delta[b] += factor
    active = {i: k for i, k in delta.items() if k}
    if not active:
        return None
    require(sorted(active.values()) == [-1, 1], '联算项须能归结为两个工序面之间的距离')
    a, b = sorted(active, key=active.get)
    return a, b


class _Windows:
    """Upper bounds on p[j] - p[i] in integer increments. None means unbounded."""
    def __init__(self, n):
        self.upper = [[0 if i == j else None for j in range(n)] for i in range(n)]

    def limit(self, start, end, bound):
        m = self.upper
        if m[start][end] is not None and m[start][end] <= bound:
            return True
        if m[end][start] is not None and m[end][start]+bound < 0:
            return False
        # Existing bounds are closed. Without a negative cycle, any path
        # improved by a new edge only needs to cross that edge once.
        outgoing = [(j, v) for j, v in enumerate(m[end]) if v is not None]
        for row in m:
            if row[start] is None:
                continue
            prefix = row[start]+bound
            for j, suffix in outgoing:
                value = prefix+suffix
                if row[j] is None or row[j] > value:
                    row[j] = value
        return True

    def restrict(self, edge, lo, hi):
        a, b = edge
        return self.limit(b, a, -lo) and (hi is None or self.limit(a, b, hi))

    def interval(self, edge):
        a, b = edge
        return -self.upper[b][a], self.upper[a][b]


def joint_window(audit, spec):
    basis, step, selected = _requests(audit.links, spec)
    result = dict(basis=basis, increment_mm=fmt(step), feasible_on_known_links=False, applied=False)
    if any(p['kind'] == 'unknown_stock' for p in audit.problems):
        return dict(result, reason='unknown_stock')
    ends = _edges(audit.stations, selected)
    grid = _Windows(len(ends)+1)
    for token, (lo, hi) in selected.items():
        if lo > hi:
            return dict(result, reason='empty_grid', distance=token)
        require(grid.restrict(ends[token], lo, hi), '调整范围冲突')
    for rule, (a, b), target in audit.rules:
        edge = _span(rule['terms'], ends)
        context = dict(kind=rule['kind'], label=rule['label'])
        if edge is None:
            if not rule['within']:
                return dict(result, reason='fixed_violation', conflict=context)
            continue
        # Strict positivity still applies when an allowance explicitly starts at zero.
        lo, hi = floor(-a/step)+1, None
        if target is not None:
            lo = max(lo, ceil((target[0]-a)/step))
            if target[1] is not None:
                hi = floor((target[1]-b)/step)
        if not grid.restrict(edge, lo, hi):
            return dict(result, reason='no_common_change', conflict=context)
    marginal = {k: grid.interval(v) for k, v in ends.items()}
    revised = dict(audit.inputs)
    choices = []
    for token in selected:
        edge = ends[token]
        lo, hi = grid.interval(edge)
        change = max(lo, min(0, hi))
        require(grid.restrict(edge, change, change), '调整项在联算范围内无解')
        revised[token] = tuple(v+step*change for v in audit.inputs[token])
        choices.append(dict(distance=token, **audit.links[token],
                            marginal_change_mm=pair(step*i for i in marginal[token]),
                            conditional_change_mm=pair(step*i for i in (lo, hi)),
                            change_mm=fmt(step*change), proposed_limits_mm=pair(revised[token])))
    # Re-evaluate every original chain. Never substitute a change in the source plan.
    return dict(result, feasible_on_known_links=True, choices=choices, rechecked=audit.recheck(revised))
