"""Check transcribed card dimensions against a specified point in an ordered route."""
from process_chain import bounds, fields, identifier, number, pair, require


_METHODS = {
    'hole': ('drill', 'bore', 'ream', 'grind_id'),
    'counterbore': ('counterbore',),
    'thread': ('tap',),
    'plane': ('face',),
    'shaft': ('turn', 'grind_od'),
}


def _hole_spec(spec, kind):
    expected = ('entry', 'size' if kind == 'thread' else 'diameter')
    if kind == 'counterbore':
        fields(spec, expected+('depth',), ('xy',))
    else:
        fields(spec, expected+('end',), ('xy', 'depth'))
        part = 'partial' if kind == 'thread' else 'blind'
        require(spec['end'] in (part, 'through'), '孔或螺纹终止方式无效')
        require(('depth' in spec) == (spec['end'] == part), '仅盲孔和局部螺纹要求相应深度')
    out = dict(entry=identifier(spec['entry']))
    if 'xy' in spec:
        pt = spec['xy']
        require(isinstance(pt, (list, tuple)) and len(pt) == 2, '孔中心须给两个坐标分量')
        out['xy'] = pair(map(number, pt))
    if 'end' in spec:
        out['end'] = spec['end']
    if 'size' in spec:
        out['size'] = identifier(spec['size'])
    for key in ('diameter', 'depth'):
        if key in spec:
            out[key] = pair(bounds(spec[key], True))
    return out


def _expected(kind, spec):
    require(kind in _METHODS, '仅核对平面间距、外圆、底孔、沉孔或螺纹')
    if kind == 'plane':
        fields(spec, ('from', 'size'))
        return {'from': identifier(spec['from']), 'size': pair(bounds(spec['size'], True))}
    if kind == 'shaft':
        fields(spec, ('diameter',))
        return dict(diameter=pair(bounds(spec['diameter'], True)))
    return _hole_spec(spec, kind)


def _actual(obj, kind, keys):
    if not obj:
        return None
    if kind in ('thread', 'counterbore'):
        if obj.get('kind') != 'hole' or kind not in obj:
            return None
        obj = dict(obj[kind], entry=obj['entry'], xy=obj.get('xy'))
    elif obj.get('kind') != kind:
        return None
    # The base diameter of a tapped feature records its pilot, not
    # the resulting thread minor diameter.
    return {key: obj.get(key) for key in keys}


def _other_states(rows, target, key, kind, wanted):
    """Only compare the initial stock and the immediate results of direct cuts."""
    result = []
    if _actual(rows[0]['incoming'].get(key), kind, wanted) == wanted:
        result.append(dict(when='earlier', origin='stock'))
    for i, row in enumerate(rows):
        for j, change in enumerate(row['changes'], 1):
            if (change['feature'] != key or change['method'] not in _METHODS[kind]
                    or (i, j) == target):
                continue
            if _actual(change['result'], kind, wanted) == wanted:
                result.append(dict(when='earlier' if (i, j) < target else 'later',
                                   operation=row['id'], step=j, method=change['method']))
    return result


def _claim(item, rows, by_name):
    fields(item, ('operation', 'feature', 'element', 'role', 'values'), ('step',))
    name, key = identifier(item['operation']), identifier(item['feature'])
    require(name in by_name, f'路线没有工序 {name}')
    kind = identifier(item['element'])
    role = identifier(item['role'])
    require(role in ('control', 'context'), '须区分本序加工层与保留层')
    wanted = _expected(kind, item['values'])
    i = by_name[name]
    row = rows[i]
    steps = row['changes']
    j = item.get('step', len(steps)+1)
    if 'step' in item:
        require(type(j) is int and 1 <= j <= len(steps), '所指工步不存在')
        require(role == 'control', '单刀只核该刀的加工结果，保留层请对照本序结束状态')
        changes = [steps[j-1]]
        obj = changes[0]['result'] if changes[0]['feature'] == key else None
    else:
        changes = steps
        obj = row['outgoing'].get(key)
    methods = [s['method'] for s in changes
               if s['feature'] == key and s['method'] in _METHODS[kind]]
    actual = _actual(obj, kind, wanted)
    found = None if actual is None else ('control' if methods else 'context')
    issues = []
    if actual is None:
        issues.append('different_feature' if 'step' in item and changes[0]['feature'] != key
                      else 'element_absent')
    else:
        if found != role:
            issues.append('role')
        issues.extend(k for k, v in wanted.items() if actual[k] != v)
    out = dict(operation=name, feature=key, element=kind, role=role, actual_role=found,
               requested=wanted, actual=actual, methods=methods, issues=issues,
               other_matches=_other_states(rows, (i, j), key, kind, wanted)
               if actual != wanted else [])
    if 'step' in item:
        out['step'] = j
    if kind == 'hole' and obj and 'thread' in obj:
        out['pilot_only'] = True
    return out


def _relation(actual, required):
    if actual is None:
        return 'unknown'
    lo, hi = bounds(actual)
    low, high = bounds(required)
    if low <= lo and hi <= high:
        return 'within'
    if hi < low:
        return 'below'
    if lo > high:
        return 'above'
    return 'overlap'


def _last_sources(rows):
    """Keep the pilot, shoulder and thread histories distinct."""
    sources = {}
    for row in rows:
        for j, change in enumerate(row['changes'], 1):
            for layer, methods in _METHODS.items():
                if change['method'] in methods:
                    sources[change['feature'], layer] = dict(
                        operation=row['id'], step=j, method=change['method'])
    return sources


def _finish_item(item, outgoing, sources):
    fields(item, ('feature', 'element', 'values'))
    key, kind = identifier(item['feature']), identifier(item['element'])
    wanted = _expected(kind, item['values'])
    obj = outgoing.get(key)
    actual = _actual(obj, kind, wanted)
    issues, ranges = [], {}
    source = None
    if actual is None:
        issues.append('element_absent')
    else:
        source = sources.get((key, kind), dict(origin='stock'))
        if kind == 'hole' and 'thread' in obj:
            # Never use an old drill diameter as evidence for a finished plain bore.
            issues.append('pilot_only')
        else:
            numeric = ('size',) if kind == 'plane' else ('diameter', 'depth')
            issues.extend(k for k, v in wanted.items() if k not in numeric and actual[k] != v)
            if not issues:
                for field in numeric:
                    if field in wanted:
                        ranges[field] = _relation(actual[field], wanted[field])
                        if ranges[field] != 'within':
                            issues.append(field)
    return dict(feature=key, element=kind, requested=wanted, actual=actual,
                last_direct=source, ranges=ranges, issues=issues)


def _indices(items):
    return [i for i, item in enumerate(items, 1) if item['issues']]


def _items(data):
    items = data['items']
    require(isinstance(items, list) and items, '至少核实一项独立摘录')
    return items


def card_stage(data):
    """A consistent transcription never approves the evidence or a drawing."""
    from process_route import review

    fields(data, ('method', 'basis', 'route'), ('items', 'finish'))
    require(data['method'] == 'card_stage', '工序卡核对方式不符')
    require('items' in data or 'finish' in data, '须给出工序摘录或成品要求')
    basis = identifier(data['basis'])
    items = _items(data) if 'items' in data else []
    result = dict(method='card_stage', units='mm', basis=basis, scope='specified_card_items',
                  status='hold', applied=False, released=False, approved=False)
    if 'finish' in data:
        finish = data['finish']
        fields(finish, ('basis', 'items'))
        specs = _items(finish)
        result.update(scope='specified_card_and_finish_items' if items else 'specified_finish_items',
                      finish=dict(basis=identifier(finish['basis']), items=[],
                                  unresolved=list(range(1, len(specs)+1))))
    report = review(data['route'])
    if report['status'] != 'review_only':
        return dict(result, reason=report['reason'], failed=report.get('failed'),
                    items=[], unresolved=list(range(1, len(items)+1)))
    rows = report['operations']
    supported = {m for group in _METHODS.values() for m in group}
    require(all(row.get('profile') is None and
                all(c.get('method') in supported for c in row['changes']) for row in rows),
            '仅支持独立命名的平面、外圆及普通孔系路线')
    by_name = {row['id']: i for i, row in enumerate(rows)}
    checks = [_claim(item, rows, by_name) for item in items]
    result.update(items=checks, unresolved=_indices(checks))
    if 'finish' in data:
        sources = _last_sources(rows)
        final = [_finish_item(item, rows[-1]['outgoing'], sources) for item in specs]
        result['finish'].update(items=final, unresolved=_indices(final))
    if not result['unresolved'] and not result.get('finish', {}).get('unresolved'):
        result['status'] = 'review_only'
    return result
