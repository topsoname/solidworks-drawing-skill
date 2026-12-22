"""Track the last direct operation on each named feature used by a setup or a cut."""
from process_chain import fields, identifier, require


_SETUP = ('locate', 'clamp', 'inspect_from')
_STEP = ('feature', 'from', 'entry', 'exit', 'source', 'shaft', 'bore', 'intersects', 'end', 'retain')
_PROFILES = (None, 'bar', 'end_flat', 'panel', 'taper', 'cross')


def _positive_index(n):
    require(type(n) is int and n > 0, '工步按本序顺序从 1 起编号')
    return n


def _requests(spec):
    require(isinstance(spec, list) and spec, '引用状态须逐项列出使用位置和来源')
    claims = {}
    for item in spec:
        fields(item, ('role', 'feature', 'origin'), ('step',))
        role, name = identifier(item['role']), identifier(item['feature'])
        require(role in _SETUP+_STEP and ('step' in item) == (role in _STEP),
                '装夹和检验按工序引用，加工起点及工件状态须指定所用工步')
        where = (role, name, _positive_index(item['step']) if role in _STEP else None)
        require(where not in claims, f'{role} {name} 在同一处重复声明来源')
        stage = item['origin']
        if stage != 'stock':
            fields(stage, ('operation', 'step'), ('method',))
            identifier(stage['operation'])
            _positive_index(stage['step'])
            if 'method' in stage:
                identifier(stage['method'])
        claims[where] = stage
    return claims


def _label(stage):
    if stage == 'stock':
        return '本路线来料'
    method = ' '+stage['method'] if 'method' in stage else ''
    return f"{stage['operation']} 第 {stage['step']} 步{method}"


def trace(op, row, previous):
    """Check locating and clamping before any cuts, then references just before each cut."""
    if row.get('profile') not in _PROFILES:
        require('reference_stages' not in op, '该专用料型的接触区需单独核实来源')
        return previous
    claims = _requests(op['reference_stages']) if 'reference_stages' in op else {}
    live = {k: previous[k] for k in row['incoming'] if k in previous}
    uses = []

    def use(role, key, step=None):
        require(key in live, f'{role} {key} 未能追溯到来料或已完成的工步')
        actual = live[key]
        expected = claims.pop((role, key, step), None)
        record = dict(role=role, feature=key, origin=actual, specified=expected is not None)
        if step is not None:
            record['step'] = step
        if expected is not None:
            if expected == 'stock' or actual == 'stock':
                match = expected == actual
            else:
                match = all(actual.get(k) == v for k, v in expected.items())
            at = f'第 {step} 步 ' if step is not None else ''
            require(match, f'{at}{role} {key} 所需状态为{_label(expected)}，当前为{_label(actual)}')
        uses.append(record)

    for role in ('locate', 'clamp'):
        for key in row[role]:
            use(role, key)
    for i, (step, change) in enumerate(zip(op['steps'], row['changes'], strict=True), 1):
        for role in _STEP:
            if role == 'end' and change['method'] not in ('turn_step', 'chamfer_od', 'mill_flat'):
                continue  # e.g. end="through" is a termination, even if a face has that name
            key = step.get(role)
            if isinstance(key, str) and key in live:
                use(role, key, i)
        stamp = dict(operation=row['id'], step=i, method=change['method'])
        if change['method'] == 'turn_groove':
            # The split-off land retains its original cylindrical skin.
            live[change['land']] = live[change['source']]
        for field in ('feature', 'shoulder', 'far_shoulder'):
            if field in change:
                live[change[field]] = stamp

    for key in row['inspect_from']:
        use('inspect_from', key)
    if claims:
        role, key, step = next(iter(claims))
        where = f'第 {step} 步' if step else '本序'
        raise ValueError(f'{where}没有指定的引用 {role} {key}')
    row['reference_trace'] = dict(scope='last_direct_operation', uses=uses, contact_verified=False)
    return {k: live[k] for k in row['outgoing'] if k in live}
