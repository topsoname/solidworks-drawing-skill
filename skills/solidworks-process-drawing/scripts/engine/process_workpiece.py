"""Compare explicit evidence for one job before using its route or its tooling."""
from process_chain import bounds, fields, identifier, pair, require


_LABELS = {'part': '零件图号', 'part_revision': '零件图版次', 'material': '材料牌号',
           'blank_form': '毛坯形式', 'initial_condition': '来料状态'}


def _plan(operations, values):
    first = {}
    for op in operations:
        steps = op.get('steps')
        if not isinstance(steps, list):
            continue
        for i, step in enumerate(steps, 1):
            if not isinstance(step, dict):
                continue
            name = step.get('feature')
            if isinstance(name, str):
                first.setdefault(name, step.get('method'))
            spec = step.get('tap_diameters')
            if isinstance(spec, dict) and 'material' in spec:
                values.setdefault('material', []).append(dict(
                    operation=op['id'], step=i, value=identifier(spec['material'])))
    return first


def _hole(name, spec, stock, first):
    """Absence from the input inventory alone says nothing about a blank."""
    identifier(name)
    item = stock.get(name)
    actual = {}
    if isinstance(item, dict) and item.get('kind') == 'hole':
        actual = {k: item[k] for k in ('end', 'diameter', 'depth', 'entry') if k in item}
        actual['state'] = 'present'
    elif name not in stock and first.get(name) == 'drill':
        actual = dict(state='solid')
    if isinstance(spec, str):
        require(spec in ('solid', 'present'), '预孔状态须为 solid、present 或已知孔的记录')
        claim = dict(state=spec)
    else:
        fields(spec, ('end',), ('diameter', 'depth', 'entry'))
        require(spec['end'] in ('blind', 'through'), '来料孔须区分盲孔和通孔')
        require(spec['end'] == 'blind' or 'depth' not in spec, '来料通孔不填写盲深')
        claim = dict(state='present', end=spec['end'])
        if 'entry' in spec:
            claim['entry'] = identifier(spec['entry'])
        for key in ('diameter', 'depth'):
            if key in spec:
                claim[key] = pair(bounds(spec[key], True))
    if not actual:
        issues = ['untracked']
    else:
        issues = [k for k in claim if claim[k] != actual.get(k)]
    return dict(feature=name, declared=claim, plan=actual or None, issues=issues)


def compare(records, stock, operations):
    """Use source labels only for traceability. No fuzzy names or majority vote."""
    require(isinstance(records, dict) and records, '须给出本件资料来源')
    fields_by_name, holes = {}, []
    for source, row in records.items():
        identifier(source)
        fields(row, (), (*_LABELS, 'initial_holes'))
        require(row, '资料未列本件可核对项')
        for key in _LABELS:
            if key in row:
                fields_by_name.setdefault(key, []).append(dict(source=source, value=identifier(row[key])))
    first = _plan(operations, fields_by_name)
    for source, row in records.items():
        if 'initial_holes' in row:
            declared = row['initial_holes']
            require(isinstance(declared, dict) and declared, '须逐个列出已知来料孔状态')
            for name, spec in declared.items():
                holes.append(dict(source=source, **_hole(name, spec, stock, first)))
    conflicting, compared, single = [], [], []
    for key, claims in fields_by_name.items():
        if len({v['value'] for v in claims}) > 1:
            conflicting.append(key)
        elif len(claims) > 1:
            compared.append(key)
        else:
            single.append(key)
    failed = [i for i, row in enumerate(holes, 1) if row['issues']]
    report = dict(fields=fields_by_name, compared=compared, conflicts=conflicting,
                  single_source=single, holes=holes, unresolved_holes=failed,
                  status='review_only', released=False, applied=False)
    if failed or conflicting:
        labels = [_LABELS[k] for k in conflicting]
        if failed:
            labels.append('预孔 ' + '、'.join(dict.fromkeys(holes[i-1]['feature'] for i in failed)))
        report.update(status='hold', reason='本件资料与路线待核对，涉及' + '、'.join(labels))
    return report
