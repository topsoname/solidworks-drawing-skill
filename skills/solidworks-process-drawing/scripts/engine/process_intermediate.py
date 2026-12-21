"""Verify every changing bore diameter without treating one clamping as multiple operations."""
from process_chain import require


def verify(row, first, last, before, after, reports):
    from process_turning_stage import match, _transition
    expected = row.get('intermediate_states', [])
    require(isinstance(reports, (list, tuple)), '工步读回应按加工顺序排列')
    require(len(expected) == len(reports), f'需要 {len(expected)} 份中间工步读回，实际 {len(reports)} 份')
    if not expected:
        return _transition(row, first, last), []
    require(len(expected)+1 == len(row['changes']), '中间工步计划不完整')
    prior, old = first, row['incoming']
    records, states = [], []
    identities = {(s['model_digest'], s['config']) for s in (before, after)}
    for i, change in enumerate(row['changes']):
        try:
            final = i == len(expected)
            new = row['outgoing'] if final else expected[i]
            if final:
                current = last
            else:
                scan, current = match(new, reports[i])
                identity = scan['model_digest'], scan['config']
                require(identity not in identities, '工步模型与配置重复')
                identities.add(identity)
                states.append(dict(step=i+1, features=current, **{k: scan[k] for k in (
                    'model_digest', 'config', 'geometry_signature', 'opening_signature')}))
            control = [change['feature']]
            if 'shoulder' in change:
                control.append(change['shoulder'])
            partial = dict(incoming=old, outgoing=new, changes=[change], control=control,
                           distances=row['distances'] if final else [])
            records.extend(_transition(partial, prior, current))
            prior, old = current, new
        except ValueError as exc:
            raise ValueError(f'工步 {i+1} · {exc}') from exc
    return records, states
