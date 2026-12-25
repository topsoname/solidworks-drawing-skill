"""Read the stock once and carry the same inspected model into the next operation."""
from process_chain import bounds, fmt, number, pair, require, sqrt_interval
from process_route import review
from process_stage import verify_stage


def _state(index, prior, scan, measured):
    identity = {k: scan[k] for k in ('model_digest', 'config', 'geometry_signature',
                                     'opening_signature')}
    return dict(index=index, after=prior, **identity, features=measured)


def _layers(row, states, new, origins):
    """Follow an original substrate or pre-grind case through later changes in diameter."""
    layers = {}
    for key in row['control']:
        obj = row['outgoing'][key]
        kind = next((k for k in ('coating', 'hardened_case') if k in obj), None)
        if not kind:
            continue
        before = row['incoming'].get(key, {})
        spec = obj[kind]
        if kind not in before:
            first = next(c for c in row['changes'] if c['feature'] == key)
            origins[key] = len(states)-1 if kind in first['result'] and key in row['incoming'] else None
        index = origins.get(key)
        item = dict(layer=kind, source_state=index, inspection_verified=False)
        if 'basis' in spec:
            item['basis'] = spec['basis']
        if kind == 'hardened_case':
            samples = []
            for seq, change in enumerate(row['changes'], 1):
                if change['feature'] != key:
                    continue
                checks = change.get('case_check', {})
                for field in ('prior_traverse', 'target_traverse'):
                    if field in checks:
                        samples.append(dict(step=seq, source=field, result=checks[field]))
            if samples:
                item['traverses'] = samples
        layers[key] = item
        if index is None:
            item['evidence'] = 'no_intermediate_scan'
            continue
        initial = states[index]['features'][key]
        final = new[key]
        sign = 1 if obj['kind'] == 'shaft' else -1
        build = sign*(number(final['diameter'])-number(initial['diameter']))/2
        shift2 = sum((number(x)-number(y))**2 for x, y in zip(initial['center'], final['center']))
        d0, d1 = sqrt_interval(shift2)
        item.update(net_radial_change=fmt(build), center_offset=pair((d0, d1)))
        if kind == 'coating':
            low = high = build
            item['evidence'] = 'model_difference'
        else:
            # Geometry can establish removal, not a metallurgical measurement.
            lo, hi = bounds(spec['initial'])
            low, high = lo+build, hi+build
            item.update(evidence='conditional', initial=spec['initial'], inferred=spec['inferred'])
        a, b = bounds(spec['remaining'])
        margin = min(low-a, b-high)
        require(margin >= 0 and margin*margin >= shift2, f'{key} 累计去料与计划剩余层厚矛盾')
        item['remaining'] = pair((low-d1, high+d1))
    return layers


def sequence(route, reports, *, same_frame, intermediate=None):
    """Pair each neighboring state, stop at the first gap, and retain only verified prefixes."""
    plan = review(route)
    ops = route['operations']
    ids = [op['id'] for op in ops]
    states, rows, origins, models = [], [], {}, {}
    axial_links = {}
    result = dict(units='mm', status='hold', released=False, states=states, operations=rows)
    if 'workpiece' in plan:
        result['workpiece'] = plan['workpiece']
        if plan['workpiece']['status'] == 'hold':
            return dict(result, reason=plan['reason'], pending=ids)
    if 'parting' in plan:
        result['parting'] = plan['parting']
        if plan['parting']['status'] == 'hold':
            return dict(result, reason=plan['reason'], pending=ids)
    if intermediate is None:
        intermediate = {}
    if not isinstance(intermediate, dict) or set(intermediate).difference(ids):
        return dict(result, reason='中间工步读回需对应实际工序编号', pending=ids)
    if same_frame is not True:
        return dict(result, reason='需核实全部模型的坐标系、方向和单位', pending=ids)
    require(isinstance(reports, (list, tuple)), '读回报告应按来料和工序顺序排列')
    if len(reports) > len(ops)+1:
        return dict(result, reason='模型读回数量超过来料和工序总数', pending=ids)
    for i, op in enumerate(ops):
        name = op['id']
        try:
            require(i < len(plan['operations']), plan.get('reason', '缺少工序计划'))
            require(i < len(reports), '缺少来料读回')
            require(i+1 < len(reports), '缺少本序完成后的读回')
            row = plan['operations'][i]
            proof = verify_stage(route.get('planes'), op, row, reports[i], reports[i+1],
                                 same_frame=same_frame, intermediate=intermediate.get(name, ()))
            require(proof['status'] == 'review_only', proof.get('reason', '前后模型未能核实'))
            curves = proof['geometry']
            previous = _state(i, ids[i-1] if i else None, curves['before'], proof['incoming'])
            if i:
                require(previous == states[-1], '前序结果与本序来料不一致')
            else:
                states.append(previous)
                models[previous['model_digest'], previous['config']] = previous
            current = _state(i+1, name, curves['after'], proof['outgoing'])
            for scan in [*proof.get('intermediate', []), current]:
                key = scan['model_digest'], scan['config']
                if key in models:
                    prior = models[key]
                    require(all(scan[k] == prior[k] for k in ('geometry_signature', 'opening_signature')),
                            '同一模型及配置的读回记录矛盾')
                models[key] = scan
            record = dict(id=name, incoming=i, outgoing=i+1, control=row['control'],
                          locate=row['locate'], clamp=row['clamp'], inspect_from=row['inspect_from'],
                          actual=curves.get('actual', []))
            for field in ('reference_trace', 'shearing', 'measured_chains', 'hole_coordinates', 'breakthrough', 'ball_gauge', 'taper_gauge',
                          'axial_paths', 'grip', 'intermediate', 'surface_measurements',
                          'diameter_fits', 'surface_texture'):
                if field in proof:
                    record[field] = proof[field]
            if row.get('chains'):
                record['chains'] = row['chains']
            if row.get('profile') == 'bar':
                from process_axial_history import step
                stock, = route['stock'].values()
                axial_links, record['axial_history'] = step(stock, i, proof, axial_links)
            layers = _layers(row, states, proof['outgoing'], origins)
            if layers:
                record['layers'] = layers
            states.append(current)
            rows.append(record)
        except ValueError as exc:
            return dict(result, reason=str(exc), failed=name, pending=ids[i+1:])
    result['status'] = 'review_only'
    return result
