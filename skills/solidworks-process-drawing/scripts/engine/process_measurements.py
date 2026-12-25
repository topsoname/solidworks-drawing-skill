"""Evaluate only links that can actually be bound to the two inspected states."""
from process_chain import bounds, fmt, links, number, pair, require, spread


def _value(link, row, proof):
    phase, key, measure = link
    obj = proof[phase][key]
    if measure == 'size':
        other = proof[phase][row[phase][key]['from']]
        return abs(number(obj['coordinate'])-number(other['coordinate']))
    if measure == 'depth' and row[phase][key]['kind'] == 'hole':
        obj = obj.get('drill_point') or obj.get('flat_bottom', {})
    elif measure.startswith('counterbore_'):
        obj = obj.get('counterbore', {})
        measure = measure.removeprefix('counterbore_')
    require(measure in obj, f'{key} 缺少 {measure} 的实测依据')
    return number(obj[measure])


def measure_chains(op, row, proof):
    result = {}
    for name, plan in row['chains'].items():
        if 'bind' not in plan:
            continue
        spec = op['chains'][name]
        coeffs, limits = links({'terms': spec['terms'], 'ranges': spec.get('ranges', {})})
        readings = {}
        for key, link in plan['bind'].items():
            value = _value(link, row, proof)
            lo, hi = bounds(plan['bound_ranges'][key])
            require(lo <= value <= hi, f'{name} 的 {key} 实测值超出计划范围')
            readings[key] = fmt(value)
            limits[key] = value, value
        item = dict(readings=readings, assumed=list(spec.get('ranges', {})))
        if 'solve' in plan:
            # Never use a single sample to expand the permitted process limits.
            coeffs.pop(plan['solve'])
            item.update(other_links=pair(spread(coeffs, limits)), solve=plan['solve'])
        else:
            closure = spread(coeffs, limits)
            item['closed'] = pair(closure)
            if 'target' in plan:
                a, b = bounds(plan['target'])
                require(a <= closure[0] and closure[1] <= b, f'{name} 由实测量复算的封闭环超限')
        result[name] = item
    return result
