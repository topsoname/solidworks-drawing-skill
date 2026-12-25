"""Read a qualitative machining route and compare a particular stage with source records."""
from process_chain import fields, identifier, require


_KINDS = ('opening', 'pad', 'face', 'journal', 'groove', 'fillet', 'chamfer', 'center_hole')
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


def _steps(stage, kinds):
    """Each stage retains one set of locating and clamping surfaces."""
    fields(stage, ('id',), ('changes','steps', *_ROLES))
    op = identifier(stage['id'])
    if 'steps' not in stage:
        yield dict(stage=op), stage, stage
        return
    steps = stage['steps']
    require('changes' not in stage and isinstance(steps, list) and steps,
            '同一装夹的加工内容列到各个工步，不能再给整序汇总变化')
    keys = set()
    for index, step in enumerate(steps):
        fields(step, ('id',), ('changes', 'inspect_from'))
        name = identifier(step['id'])
        require(name not in keys, '同一工序内的工步编号重复')
        keys.add(name)
        require('changes' in step or 'inspect_from' in step, '工步须明确加工或检验内容')
        roles = {k:stage[k] for k in ('locate','clamp') if k in stage and not index}
        if 'inspect_from' in step:
            roles['inspect_from'] = _members(step, 'inspect_from', kinds)
        if 'inspect_from' in stage and index+1 == len(steps):
            combined = dict(roles.get('inspect_from', {}))
            for feature, need in _members(stage,'inspect_from',kinds).items():
                require(combined.get(feature,need) == need, '工序和末工步的检验起点要求冲突')
                combined[feature] = need
            roles['inspect_from'] = combined
        yield dict(stage=op,step=name), step, roles


def _select(at, spans, index):
    if isinstance(at,str):
        op = identifier(at)
        require(op in spans,'本次要核对的工序不在路线内')
        return spans[op]
    fields(at, ('stage','through'), ('start',))
    op = identifier(at['stage'])
    require(op in spans,'本次要核对的工序不在路线内')
    def locate(k):
        key = op, identifier(at[k])
        require(key in index,'工步编号不属于所选工序')
        return index[key]
    first = locate('start') if 'start' in at else spans[op][0]
    last = locate('through')
    require(first<=last,'工步起止顺序颠倒')
    return first,last


def _scope(summary):
    out = {k:[] for k in ('worked','carry','solid','removed','unresolved')}
    for name, row in summary.items():
        state = row['after']
        if row['unresolved']:
            key = 'unresolved'
        elif state in _EXISTING:
            key = 'worked' if row['changed_here'] else 'carry'
        else:
            key = 'solid' if state=='solid' else 'removed'
        out[key].append(name)
    return out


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
        require(kind in _KINDS, '请明确已登记的工序要素类型')
        state = current[name] = _state(spec['incoming'], kind, incoming=True)
        history[name] = []
        if state == 'unknown':
            flag('incoming_unknown', name)

    index, spans, snapshots = {}, {}, {}
    moments = []
    for stage in stages:
        start = len(moments)
        for point, step, roles in _steps(stage,kinds):
            op = point['stage']
            key = (op, point.get('step'))
            require(op not in spans and key not in index, '装夹或工序标识重复')
            index[key] = len(moments)
            moments.append(point)
            before = dict(current)
            changes = _members(step,'changes',kinds)
            for name, interval in changes.items():
                if 'step' in point and isinstance(interval,str) and before[name]!='unknown':
                    interval = [before[name],interval]
                if 'step' in point and isinstance(interval,str):
                    require(interval in ('rough','finished','absent'),'未知工步目标状态')
                    flag('transition',name,**point,required='known',actual=before[name],requested=interval)
                    continue
                require(isinstance(interval,list) and len(interval)==2,'须列出加工前状态和加工后状态')
                old = _state(interval[0],kinds[name])
                new = interval[1]
                require(new in ('rough','finished','absent'),'仅核对去料后的粗加、加工完成或整体去除')
                if not _matches(before[name],old) or old=='absent' or (old=='solid' and new=='absent'):
                    flag('transition',name,**point,required=old,actual=before[name],requested=new)
                    current[name] = 'unknown'
                else:
                    current[name] = new
            for role in _ROLES:
                for name, value in _members(roles,role,kinds).items():
                    required = _state(value,kinds[name],use=True)
                    actual = (current if role=='inspect_from' else before)[name]
                    if not _matches(actual,required):
                        flag('reference',name,**point,role=role,required=required,actual=actual)
                # The setup was located once. Its surfaces remain protected
                # throughout this operation, including cuts after step one.
                if role!='inspect_from':
                    for name in changes:
                        if name in stage.get(role,{}):
                            flag('contact_cut',name,**point,role=role)
            snapshots[key] = dict(before=before, after=dict(current))
            for name in kinds:
                history[name].append(dict(**point,before=before[name],after=current[name],changed=name in changes,
                                          roles=[role for role in _ROLES if name in roles.get(role,{})]))
        spans[op] = start,len(moments)-1
        if 'steps' in stage:
            first = moments[start]['step']
            snapshots[op,None] = dict(before=snapshots[op,first]['before'],after=dict(current))

    at = data['at']
    first,last = _select(at,spans,index)
    setup_start = spans[moments[first]['stage']][0]
    checks = []
    if 'records' in data:
        records = data['records']
        require(isinstance(records,list) and records,'按来源逐条列出卡片或图面记录')
        for record in records:
            fields(record, ('basis','stage','when','states'), ('step',))
            basis = identifier(record['basis'])
            op,when = identifier(record['stage']),record['when']
            point = dict(stage=op)
            if 'step' in record:point['step'] = identifier(record['step'])
            key = op,point.get('step')
            require(key in snapshots and when in ('before','after'),'请明确是哪道工序或工步的加工前或加工后')
            for name,value in _members(record,'states',kinds).items():
                expected = _state(value,kinds[name])
                actual = snapshots[key][when][name]
                match = _matches(actual,expected)
                checks.append(dict(basis=basis,**point,when=when,feature=name,
                                   recorded=expected,planned=actual,matches=match))
                if not match:
                    flag('record',name,**point,when=when,basis=basis,required=expected,actual=actual)

    summary = {}
    affected = list(dict.fromkeys(item['feature'] for item in issues))
    for name,rows in history.items():
        selected = rows[first:last+1]
        here = selected[-1]
        later = rows[last+1:]
        change = next((r for r in later if r['changed']),None)
        uses = []
        for row in later:
            if row['changed']:break
            if row['roles'] and here['after'] in _EXISTING:
                uses.append({k:row[k] for k in ('stage','step','roles') if k in row})
        summary[name] = dict(kind=kinds[name],before=selected[0]['before'],after=here['after'],
                             changed_here=any(row['changed'] for row in selected),
                             roles=[role for role in _ROLES if
                                    (role in ('locate','clamp') and role in rows[setup_start]['roles'])
                                    or any(role in row['roles'] for row in selected)],
                             retain_for=uses,next_change=change['stage'] if change else None,
                             next_state=change['after'] if change else None,
                             at_route_end=rows[-1]['after'],unresolved=name in affected)
        if change and 'step' in change:
            summary[name]['next_step'] = change['step']
        if 'step' in here:
            summary[name]['changed_steps'] = [r['step'] for r in selected if r['changed']]
    result = dict(method='stage_features',basis=identifier(data['basis']),at=at,
                  scope='declared_features_and_stages',status='hold' if issues else 'review_only',
                  features=summary,history=history,records=checks,issues=issues,
                  unresolved=affected,reason='待核对要素 '+'、'.join(affected) if issues else '',
                  geometry_verified=False,approved=False,applied=False,released=False)
    if any('step' in point for point in moments):
        result['selection'] = dict(first=moments[first],last=moments[last],**_scope(summary))
    return result
