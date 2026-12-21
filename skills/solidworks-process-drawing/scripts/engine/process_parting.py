"""Axial stock for repeated parting at one stickout. No inference of safe jaw contact."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def _capacity(stock, pitch, projection, grip):
    """Maximum starts with that much material still supported at the last start."""
    return max(0, 1+(stock-projection-grip)//pitch)


def plan(spec, cut_length):
    fields(spec, ('lengths', 'pieces', 'projection'),
           ('initial_trim', 'face_loss', 'kerf', 'min_grip', 'clearance'))
    lengths = spec['lengths']
    require(isinstance(lengths, dict) and lengths, '需按出处给出同一状态的棒料长度')
    bars = {identifier(k): bounds(v, True) for k, v in lengths.items()}
    n = spec['pieces']
    require(type(n) is int and n > 0, '件数须为正整数')
    blank = bounds(cut_length, True)
    projection = bounds(spec['projection'], True)
    trim = bounds(spec.get('initial_trim', [0, 0]))
    require(trim[0] >= 0, '开料前一次性去量不能为负')
    missing = [k for k in ('face_loss', 'kerf', 'min_grip', 'clearance') if k not in spec]
    # Absent losses give a lower bound only. Never certify capacity from these zeros.
    face = bounds(spec.get('face_loss', [0, 0]))
    require(face[0] >= 0, '每件端面去量不能为负')
    kerf = bounds(spec['kerf'], True) if 'kerf' in spec else (0, 0)
    grip = number(spec.get('min_grip', 0))
    gap = number(spec.get('clearance', 0))
    require('min_grip' not in spec or grip > 0, '最小夹持长度须为正')
    require(gap >= 0, '切断后侧预留距离不能为负')
    p, q = [sum(x) for x in zip(blank, face, kerf)]
    low, high = projection
    reasons = []
    if len(set(bars.values())) != 1:
        reasons.append('各处记载的同一来料长度不一致')
    if missing:
        reasons.append('缺少下料条件 '+', '.join(missing))
    floor = max(low, p+gap)
    if high < p+gap:
        reasons.append('即使按最小用料，外伸也容不下切断区和指定间隙')
    complete_pitch = 'kerf' in spec and 'face_loss' in spec
    result = dict(units='mm', pieces=n, cut_length=pair(blank), projection=pair(projection),
                  initial_trim=pair(trim), missing=missing, by_source={}, released=False)
    for field in ('min_grip', 'clearance'):
        if field in spec:
            result[field] = fmt(number(spec[field]))
    for field in ('kerf', 'face_loss'):
        if field in spec:
            result[field] = pair(bounds(spec[field]))
    if complete_pitch:
        result.update(pitch=pair((p, q)), jaw_gap=pair((low-q, high-p)))
        if low < q+gap and p+gap <= high:
            reasons.append('最短外伸不能保证最长切断区及指定间隙')
    else:
        result['pitch_at_least'] = fmt(p)
    if not missing:
        result['minimum_stock_for_grip'] = fmt(trim[1]+(n-1)*q+high+grip)
    for name, (a, b) in bars.items():
        # Before the nth cut, only the first n-1 parts have been consumed.
        shortest = a-trim[1]-(n-1)*q
        longest = b-trim[0]-(n-1)*p
        possible = _capacity(b-trim[0], p, floor, grip) if floor <= high else 0
        row = dict(stock=pair((a, b)), capacity_upper_bound=possible,
                   last_stock_at_most=fmt(longest), behind_jaws_at_most=fmt(longest-low))
        result['by_source'][name] = row
        if complete_pitch:
            row.update(last_stock=pair((shortest, longest)),
                       behind_jaws=pair((shortest-high, longest-low)),
                       remnant=pair((shortest-q, longest-p)))
        if not missing:
            guaranteed = _capacity(a-trim[1], q, high, grip) if low >= q+gap else 0
            row.update(guaranteed_count=guaranteed,
                       last_grip_margin=pair((shortest-high-grip, longest-low-grip)))
            if guaranteed < n:
                row['first_uncovered'] = guaranteed+1
        if longest < low:
            reasons.append(f'{name} 第 {n} 件未切断前已不够外伸')
        elif longest < floor+grip:
            reasons.append(f'{name} 末件余料不足以同时满足外伸、切断和夹持')
        elif not missing and shortest < high+grip:
            reasons.append(f'{name} 末件不能保证最小夹持长度')
    if reasons:
        return dict(result, status='hold', reason='。'.join(reasons))
    return dict(result, status='review_only')


def parting(data):
    require(isinstance(data, dict) and data.get('units') == 'mm' and 'cut_length' in data,
            '下料需给出 mm 单位和切下时的单件长度')
    return plan({k: v for k, v in data.items() if k not in ('units', 'cut_length')},
                data['cut_length'])
