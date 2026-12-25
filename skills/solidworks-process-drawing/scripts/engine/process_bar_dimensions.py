"""Cross-check transcribed axial dimension intent against a single bar operation."""
from collections import deque
from copy import deepcopy
from itertools import combinations

from process_axial import cut_dimensions, face_role
from process_chain import bounds, fields, fmt, identifier, number, pair, require
from process_route import review


def _read(item):
    require(isinstance(item, dict), '尺寸摘录需要对象')
    role = item.get('role')
    require(role in ('control', 'reference'), '须区分本序受控尺寸与参考尺寸')
    fields(item, ('role', 'from', 'to', 'limits_mm' if role == 'control' else 'value_mm'))
    a, b = identifier(item['from']), identifier(item['to'])
    require(a != b, '轴向尺寸须有不同的起止面')
    detail = dict(role=role, origin=a, to=b, issues=[])
    if role == 'control':
        detail['limits_mm'] = pair(bounds(item['limits_mm'], True))
    else:
        value = number(item['value_mm'])
        require(value > 0, '参考长度须为正数')
        detail['value_mm'] = fmt(value)
    return detail


def _connect(tree, a, b, index):
    """Keep a spanning forest. Return a witness when a new control closes a loop."""
    queue = deque([(a, [])])
    seen = {a}
    while queue:
        vertex, path = queue.popleft()
        for target, edge in tree.get(vertex, {}).items():
            if target == b:
                # A duplicate is reported separately, regardless of role or direction.
                return path+[edge, index] if path else None
            if target not in seen:
                seen.add(target)
                queue.append((target, path+[edge]))
    tree.setdefault(a, {})[b] = index
    tree.setdefault(b, {})[a] = index
    return None


def _measures(route, position, items, row):
    # Reuse the route's signed station expressions. Adding two marginal ranges
    # independently would lose cancellation at common or superseded datums.
    faces = {k for k, v in row['outgoing'].items() if v['kind'] in ('plane', 'shoulder')}
    spans = {(item['origin'], item['to']) for item in items}
    refs = sorted({item[k] for item in items if item['role'] == 'reference'
                   for k in ('origin', 'to') if item[k] in faces})
    spans.update(combinations(refs, 2))
    requested = [{'from': a, 'to': b} for a, b in sorted(spans) if a in faces and b in faces]
    if not requested:
        return {}
    copy = deepcopy(route)
    copy['operations'][position].setdefault('distances', []).extend(requested)
    checked = review(copy)
    require(checked['status'] == 'review_only', checked.get('reason', '无法核实轴向间距'))
    return {(d['origin'], d['to']): d for d in checked['operations'][position]['distances']}


def _reference_conflict(items, measures):
    """Find one contradictory group of exact reference values, if present.

    A bar station is a prior station plus one independent signed distance.
    Eliminating the hidden stations leaves the pairwise difference bounds
    between the referenced faces. Exact values must fit these bounds jointly.
    """
    refs = [(i, d) for i, d in enumerate(items, 1)
            if d['role'] == 'reference' and not d['issues']]
    if len(refs) < 2:
        return []
    names = sorted({item[k] for _, item in refs for k in ('origin', 'to')})
    edges = []
    for a, b in combinations(names, 2):
        span = measures[a, b]
        low, high = span['ends']
        lo, hi = bounds(span['size'])
        edges.extend(((low, high, hi, None), (high, low, -lo, None)))
    for index, item in refs:
        low, high = measures[item['origin'], item['to']]['ends']
        value = number(item['value_mm'])
        edges.extend(((low, high, value, index), (high, low, -value, index)))

    # A negative cycle proves that no assignment of stations fits the group.
    distance, previous = dict.fromkeys(names, 0), {}
    for _ in names:
        changed = None
        for start, end, limit, index in edges:
            if distance[start]+limit < distance[end]:
                distance[end] = distance[start]+limit
                previous[end] = start, index
                changed = end
        if changed is None:
            return []
    for _ in names:
        changed = previous[changed][0]
    face, witness = changed, set()
    while True:
        face, index = previous[face]
        if index is not None:
            witness.add(index)
        if face == changed:
            return sorted(witness)


def _wrong_wall(row, items, planned):
    """A derived location is not generally reversible as a cutting dimension."""
    from process_groove import control_face
    alternatives = {}
    for c in row['changes']:
        if 'far_shoulder' not in c:
            continue
        near, far = c['shoulder'], c['far_shoulder']
        to = control_face(c)
        other = near if to == far else far
        widths = [v for v in items if v['role'] == 'control'
                  and {v['origin'], v['to']} == {near, far}]
        alternatives[c['reference'], other] = (planned[c['reference'], to], widths, to == far)
    for d in items:
        key = d['origin'], d['to']
        if d['role'] != 'control' or key not in alternatives or key in planned:
            continue
        target, widths, add = alternatives[key]
        d['issues'].append('wrong_groove_flank')
        effect = dict(required=target.copy())
        d['flank'] = effect
        if len(widths) != 1:
            continue
        # These are independently specified controls on the drawing. Do not
        # substitute a planned width if a printed width is missing or repeated.
        a, b = bounds(d['limits_mm'])
        c, e = bounds(widths[0]['limits_mm'])
        lo, hi = (a+c, b+e) if add else (a-e, b-c)
        left, right = bounds(target['limits_mm'])
        effect.update(width_mm=widths[0]['limits_mm'][:], implied_mm=pair((lo,hi)),
                      below_mm=fmt(max(0,left-lo)), above_mm=fmt(max(0,hi-right)),
                      contained=left <= lo and hi <= right and lo > 0)


def bar_dimensions(data):
    fields(data, ('method', 'basis', 'route', 'operation', 'items'))
    require(data['method'] == 'bar_dimensions', '轴向尺寸核对方式不符')
    op = identifier(data['operation'])
    result = dict(method='bar_dimensions', units='mm', basis=identifier(data['basis']),
                  operation=op, scope='current_axial_controls', status='hold',
                  applied=False, approved=False, released=False)
    require(isinstance(data['items'], list), '需逐项摘录轴向尺寸')
    items = [_read(item) for item in data['items']]
    route = data['route']
    report = review(route)
    if report['status'] != 'review_only':
        return dict(result, reason=report['reason'], failed=report.get('failed'),
                    items=[], unresolved=list(range(1, len(items)+1)))
    by_name = {r['id']: i for i, r in enumerate(report['operations'])}
    require(op in by_name, '未找到指定的工序')
    row = report['operations'][by_name[op]]
    require(row.get('profile') == 'bar', '仅核对直肩轴或轴套的轴向标注')
    axis = next(iter(route['stock'].values()))['axis']
    planned = {(a, b): dict(origin=a, to=b, limits_mm=size, step=i)
               for a, b, size, i in cut_dimensions(row)}
    removals = [dict(step=i, face=c['feature'], removal_mm=c['removal'])
                for i, c in enumerate(row['changes'], 1) if 'removal' in c]
    measures = _measures(route, by_name[op], items, row)
    _wrong_wall(row, items, planned)
    seen, found, tree = {}, set(), {}
    for index, item in enumerate(items, 1):
        a, b = item['origin'], item['to']
        issues = item['issues']
        span = frozenset((a, b))
        if span in seen:
            issues.append('repeated_span')
            item['same_span_as'] = seen[span]
        else:
            seen[span] = index
        if (a, b) not in measures:
            issues.append('not_current_face')
            continue
        check = measures[a, b]
        item.update(direction=('+' if check['ends'][0] == a else '-')+axis,
                    origin_state=face_role(row, a), destination_state=face_role(row, b),
                    derived_mm=check['size'])
        if item['role'] == 'reference':
            low, high = bounds(check['size'])
            if not low <= number(item['value_mm']) <= high:
                issues.append('reference_outside_range')
            continue
        if (a, b) in planned:
            found.add((a, b))
            item['step'] = planned[a, b]['step']
            if item['limits_mm'] != planned[a, b]['limits_mm']:
                issues.append('limits_mismatch')
        elif (b, a) in planned:
            issues.append('reversed_datum')
        elif 'flank' not in item:
            issues.append('wrong_datum' if any(to == b for _, to in planned) else 'unexpected_control')
        cycle = _connect(tree, a, b, index)
        if cycle:
            issues.append('closed_chain')
            item['cycle'] = cycle
    missing = [v for span, v in planned.items() if span not in found]
    conflict = _reference_conflict(items, measures)
    for i in conflict:
        items[i-1]['issues'].append('inconsistent_references')
    unresolved = [i for i, item in enumerate(items, 1) if item['issues']]
    if not missing and not unresolved:
        result['status'] = 'review_only'
    return dict(result, planned=list(planned.values()), items=items, missing=missing,
                removals=removals, reference_conflict=conflict, unresolved=unresolved)
