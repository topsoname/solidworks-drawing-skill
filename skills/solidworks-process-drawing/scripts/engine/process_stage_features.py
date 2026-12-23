"""Read a qualitative machining route and compare a particular stage with source records."""
from process_chain import fields, identifier, require


_KINDS = ('opening', 'pad', 'face')
_EXISTING = ('as_formed', 'rough', 'finished', 'present')
_ROLES = ('locate', 'clamp', 'inspect_from')


def _state(value, kind, *, incoming=False, use=False):
    if value == 'unknown' and incoming:
        return value
    if value in _EXISTING:
        return value
    if not use and (value == 'absent' or value == 'solid' and kind != 'face'):
        return value
    raise ValueError('要素状态与种类或引用方式不符')


def _matches(actual, requested):
    return actual in _EXISTING if requested == 'present' else actual == requested


def _members(row, key, kinds):
    if key not in row:
        return {}
    items = row[key]
    require(isinstance(items, dict) and items and items.keys() <= kinds.keys(),
            f'{key} 应给出已登记的实际要素')
    return items


def stage_features(data):
    fields(data, ('method', 'basis', 'features', 'stages', 'at'), ('records',))
    require(data['method'] == 'stage_features', '工序状态方法不符')
    features, stages = data['features'], data['stages']
    require(isinstance(features, dict) and features, '缺少要素清单')
    require(isinstance(stages, list) and stages, '按顺序列出各次装夹')
    kinds, current, history, issues = {}, {}, {}, []

    def flag(code, name, **detail):
        issues.append(dict(code=code, feature=name, **detail))

    for name, spec in features.items():
        identifier(name)
        fields(spec, ('kind', 'incoming'))
        kind = kinds[name] = spec['kind']
        require(kind in _KINDS, '本项只跟踪开口、工艺台和面')
        state = current[name] = _state(spec['incoming'], kind, incoming=True)
        history[name] = []
        if state == 'unknown':
            flag('incoming_unknown', name)

    ids, snapshots = [], {}
    for stage in stages:
        fields(stage, ('id',), ('changes', *_ROLES))
        op = identifier(stage['id'])
        require(op not in snapshots, '装夹或工序标识重复')
        ids.append(op)
        before = dict(current)
        changes = _members(stage, 'changes', kinds)
        for name, interval in changes.items():
            require(isinstance(interval, list) and len(interval) == 2, '须列出加工前状态和加工后状态')
            old = _state(interval[0], kinds[name])
            new = interval[1]
            require(new in ('rough', 'finished', 'absent'), '仅核对去料后的粗加、加工完成或整体去除')
            # No later cut may restore missing material. Failure is local to this feature.
            if not _matches(before[name], old) or old == 'absent' or (old == 'solid' and new == 'absent'):
                flag('transition', name, stage=op, required=old, actual=before[name], requested=new)
                current[name] = 'unknown'
            else:
                current[name] = new
        for role in _ROLES:
            for name, value in _members(stage, role, kinds).items():
                required = _state(value, kinds[name], use=True)
                actual = (current if role == 'inspect_from' else before)[name]
                if not _matches(actual, required):
                    flag('reference', name, stage=op, role=role, required=required, actual=actual)
                if role != 'inspect_from' and name in changes:
                    flag('contact_cut', name, stage=op, role=role)
        snapshots[op] = dict(before=before, after=dict(current))
        for name in kinds:
            history[name].append(dict(stage=op, before=before[name], after=current[name],
                                      changed=name in changes,
                                      roles=[role for role in _ROLES if name in stage.get(role, {})]))

    at = identifier(data['at'])
    require(at in snapshots, '本次要核对的工序不在路线内')
    checks = []
    if 'records' in data:
        records = data['records']
        require(isinstance(records, list) and records, '按来源逐条列出卡片或图面记录')
        for record in records:
            fields(record, ('basis', 'stage', 'when', 'states'))
            basis = identifier(record['basis'])
            op, when = identifier(record['stage']), record['when']
            require(op in snapshots and when in ('before', 'after'), '请明确是哪道工序的加工前或加工后')
            for name, value in _members(record, 'states', kinds).items():
                expected = _state(value, kinds[name])
                actual = snapshots[op][when][name]
                match = _matches(actual, expected)
                checks.append(dict(basis=basis, stage=op, when=when, feature=name,
                                   recorded=expected, planned=actual, matches=match))
                if not match:
                    flag('record', name, stage=op, when=when, basis=basis,
                         required=expected, actual=actual)

    index = ids.index(at)
    summary = {}
    affected = list(dict.fromkeys(item['feature'] for item in issues))
    for name, rows in history.items():
        here = rows[index]
        later = rows[index+1:]
        change = next((r for r in later if r['changed']), None)
        uses = []
        for row in later:
            # A changed surface no longer has the current identity for post-cut inspection.
            if row['changed']:
                break
            if row['roles'] and here['after'] in _EXISTING:
                uses.append(dict(stage=row['stage'], roles=row['roles']))
        summary[name] = dict(kind=kinds[name], before=here['before'], after=here['after'],
                             changed_here=here['changed'], roles=here['roles'],
                             retain_for=uses, next_change=change['stage'] if change else None,
                             next_state=change['after'] if change else None,
                             at_route_end=rows[-1]['after'], unresolved=name in affected)
    return dict(method='stage_features', basis=identifier(data['basis']), at=at,
                scope='declared_features_and_stages', status='hold' if issues else 'review_only',
                features=summary, history=history, records=checks, issues=issues,
                unresolved=affected, reason='待核对要素 ' + '、'.join(affected) if issues else '',
                geometry_verified=False, approved=False, applied=False, released=False)
