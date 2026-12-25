"""Recheck actual stock from adjacent model states, without using matching EPS as allowance."""
from process_chain import bounds, fmt, number, pair, require, sqrt_interval


def _radial(name, changes, a, b, inside):
    delta = [number(v)-number(u) for u, v in zip(a['center'], b['center'])]
    limit = sum(number(c['max_offset']) for c in changes)
    offset2 = sum(d*d for d in delta)
    require(offset2 <= limit*limit, f'{name} 实测轴心偏移超过 {fmt(limit)} mm')
    radius = (number(b['diameter'])-number(a['diameter']))/2
    if not inside:
        radius = -radius
    require(radius > 0 and radius*radius > offset2, f'{name} 实测偏心后不能保证全周去料')
    # Only the endpoints are observable when several cuts have been combined.
    if len(changes) == 1:
        low, high = bounds(changes[0]['radial_stock'])
        room = min(radius-low, high-radius)
        require(room >= 0 and room*room >= offset2, f'{name} 实测单边余量超出工步范围')
    offset = sqrt_interval(offset2)
    return dict(feature=name, methods=[c['method'] for c in changes],
                evidence='one_cut' if len(changes) == 1 else 'endpoints_only',
                axis=a['axis'], side='inner' if inside else 'outer',
                before_diameter=fmt(number(a['diameter'])), after_diameter=fmt(number(b['diameter'])),
                center_shift=pair(delta), radial_offset=pair(offset), max_offset=fmt(limit),
                radius_change=fmt(radius), radial_stock=pair((radius-offset[1], radius+offset[1])))


def verify(row, incoming, outgoing):
    """Return measured cuts and the uniquely declared old-to-new bore identities."""
    records, corrections = [], {}
    for name, methods in row['control'].items():
        changes = [c for c in row['changes'] if c['feature'] == name]
        radial = [c for c in changes if 'radial_stock' in c]
        if not radial and 'face' not in methods:
            continue
        if name not in incoming:
            records.append(dict(feature=name, methods=methods, evidence='no_intermediate_scan'))
            continue
        a, b = incoming[name], outgoing[name]
        if 'face' in methods:
            sign = 1 if a['end'][0] == '+' else -1
            stock = sign*(number(a['coordinate'])-number(b['coordinate']))
            require(stock > 0, f'{name} 实测端面未去料')
            if len(changes) == 1 and 'stock' in changes[0]:
                lo, hi = bounds(changes[0]['stock'])
                require(lo <= stock <= hi, f'{name} 实测端面余量超限')
            records.append(dict(feature=name, methods=methods, stock=fmt(stock),
                                evidence='one_cut' if len(changes) == 1 else 'endpoints_only'))
            continue
        original = row['incoming'][name]
        inside = original['kind'] == 'hole'
        actual = _radial(name, radial, a, b, inside)
        records.append(actual)
        if original.get('xy') != row['outgoing'][name].get('xy'):
            require(inside and methods == ['bore'] and original['end'] == 'through'
                    and a['axis'] == b['axis'], f'{name} 纠偏需单独核实直通孔镗削工步')
            expected = [number(y)-number(x) for x, y in zip(original['xy'], row['outgoing'][name]['xy'])]
            moved = [number(y)-number(x) for x, y in zip(a['center'], b['center'])]
            require(sum(d*m for d, m in zip(expected, moved)) > 0,
                    f'{name} 读回无法确认指定方向的镗孔纠偏')
            key = (a['axis'], 'inner', *a['center'])
            require(key not in corrections, '同一底孔对应多个纠偏工步')
            corrections[key] = dict(feature=name, center=b['center'])
            actual['relocated'] = True
    return records, corrections
