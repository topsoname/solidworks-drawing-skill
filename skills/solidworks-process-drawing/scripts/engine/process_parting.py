"""Axial stock for parting one bar or a batch. No inference of safe jaw contact."""
from math import ceil

from process_chain import bounds, fields, fmt, identifier, interval_add, number, pair, require


def _lengths(lengths):
    require(isinstance(lengths, dict) and lengths, '需按出处给出同一状态的棒料长度')
    return {identifier(k): bounds(v, True) for k, v in lengths.items()}


def _capacity(stock, pitch, projection, grip):
    """Maximum starts with that much material still supported at the last start."""
    return max(0, 1+(stock-projection-grip)//pitch)


def plan(spec, cut_length, *, _datum=None):
    if 'axial' in spec:
        require(not any(k in spec for k in ('units','cut_length','batch','pickup')) and
                'pieces' in spec and 'lengths' in spec and 'projection' in spec,
                '轴料工序应按给定切下长度和本次单根装夹核对')
        return parting(dict(spec,units='mm',cut_length=cut_length))
    fields(spec, ('lengths', 'pieces', 'projection'),
           ('initial_trim', 'face_loss', 'kerf', 'min_grip', 'clearance'))
    bars = _lengths(spec['lengths'])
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
    from process_parting_datum import pitch
    p, q = pitch(_datum, face) or [sum(x) for x in zip(blank, face, kerf)]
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


def _order(batch):
    fields(batch, ('quantity', 'reserve_after_cut'),
           ('extra_percent', 'yield_percent', 'available_bars'))
    qty = batch['quantity']
    require(type(qty) is int and qty > 0, '订单件数须为正整数')
    if 'available_bars' in batch:
        n = batch['available_bars']
        require(type(n) is int and n >= 0, '现有棒料根数须为非负整数')
    reserve = number(batch['reserve_after_cut'])
    require(reserve >= 0, '末次切断后要求留存的长度不能为负')
    require(not ('extra_percent' in batch and 'yield_percent' in batch),
            '按订单加做和按预计成品率反推只能选一项')
    target = qty
    if 'extra_percent' in batch:
        extra = number(batch['extra_percent'])
        require(extra >= 0, '加做比例不能为负')
        target = qty + ceil(qty*extra/100)
    if 'yield_percent' in batch:
        rate = number(batch['yield_percent'])
        require(0 < rate <= 100, '预计成品率须大于 0 且不超过 100%')
        target = ceil(qty*100/rate)
    return target, reserve


def _bar_use(count, usable, pitch, setup):
    a, b = usable
    p, q = pitch
    row = dict(pieces=count, remnant=pair((a-count*q, b-count*p)))
    if setup:
        (low, high), grip, _ = setup
        row['last_grip_margin'] = pair((a-(count-1)*q-high-grip, b-(count-1)*p-low-grip))
    return row


def _batch_source(stock, trim, pitch, setup, target, reserve):
    a, b = stock[0]-trim[1], stock[1]-trim[0]
    p, q = pitch
    capacity = max(0, (a-reserve)//q)
    possible = max(0, (b-reserve)//p)
    row = dict(stock=pair(stock), material_capacity=capacity)
    if setup:
        (low, high), grip, gap = setup
        # Reserve is a constraint after the last cut. Grip is a constraint
        # before that cut, potentially using the very same material.
        support = _capacity(a, q, high, grip) if low >= q+gap else 0
        floor = max(low, p+gap)
        upper = _capacity(b, p, floor, grip) if floor <= high else 0
        row['setup_capacity'] = support
        capacity, possible = min(capacity, support), min(possible, upper)
    row.update(guaranteed_count=capacity, capacity_upper_bound=possible)
    if not capacity:
        return row
    full, last = divmod(target-1, capacity)
    count = full+1
    left = count*a-target*q, count*b-target*p
    row.update(bars_required=count, preceding_full_bars=full,
               last_bar=_bar_use(last+1, (a, b), pitch, setup),
               total_remnant=pair(left),
               above_reserve=pair((left[0]-count*reserve, left[1]-count*reserve)))
    if full:
        row['full_bar'] = _bar_use(capacity, (a, b), pitch, setup)
    return row


def _batch(data, *, _datum=None):
    setup_keys = ('projection', 'min_grip', 'clearance')
    fields(data, ('units', 'lengths', 'initial_trim', 'cut_length', 'batch'),
           ('combined_loss', 'face_loss', 'kerf', *setup_keys))
    batch = data['batch']
    target, reserve = _order(batch)
    bars = _lengths(data['lengths'])
    trim = bounds(data['initial_trim'])
    require(trim[0] >= 0, '每根一次性去量不能为负')
    blank = bounds(data['cut_length'], True)
    if 'combined_loss' in data:
        require('face_loss' not in data and 'kerf' not in data, '合计与分项不能重复给出')
        loss = bounds(data['combined_loss'], True)
    else:
        require('kerf' in data and 'face_loss' in data, '须同时给出每件修面和切断损耗，或给出合计')
        face = bounds(data['face_loss'])
        require(face[0] >= 0, '每件修面损耗不能为负')
        loss = interval_add(face, bounds(data['kerf'], True))
    from process_parting_datum import pitch as from_edge
    same_cut = from_edge(_datum,face) if 'combined_loss' not in data else None
    pitch = same_cut or interval_add(blank, loss)
    result = dict(units='mm', quantity=batch['quantity'], planned_pieces=target,
                  reserve_after_cut=fmt(reserve), initial_trim=pair(trim), cut_length=pair(blank),
                  loss_per_piece=pair(loss), pitch=pair(pitch), by_source={}, released=False)
    for key in ('extra_percent', 'yield_percent'):
        if key in batch:
            result[key] = fmt(number(batch[key]))
    reasons = []
    setup = None
    if any(k in data for k in setup_keys):
        require(all(k in data for k in setup_keys), '外伸、最小夹持长度和后侧间隙须齐全')
        reach = bounds(data['projection'], True)
        grip, gap = number(data['min_grip']), number(data['clearance'])
        require(grip > 0 and gap >= 0, '最小夹持长度须为正，间隙不得为负')
        setup = reach, grip, gap
        result.update(projection=pair(reach), min_grip=fmt(grip), clearance=fmt(gap),
                      jaw_gap=pair((reach[0]-pitch[1], reach[1]-pitch[0])))
        if reach[0] < pitch[1]+gap:
            reasons.append('最短外伸不能保证单件耗料及指定间隙')
    result.update(scope='axial_setup' if setup else 'material_only', grip_checked=bool(setup))
    if len(set(bars.values())) != 1:
        reasons.append('各处记载的同一来料长度不一致')
    for name, stock in bars.items():
        row = _batch_source(stock, trim, pitch, setup, target, reserve)
        result['by_source'][name] = row
        if not row['guaranteed_count']:
            reasons.append(f'{name} 无法保证切下一件并满足给定条件')
        elif 'available_bars' in batch:
            row['shortage_bars'] = max(0, row['bars_required']-batch['available_bars'])
            if row['shortage_bars']:
                reasons.append(f'{name} 现有棒料根数不足')
    if reasons:
        return dict(result, status='hold', reason='。'.join(reasons))
    return dict(result, status='review_only')


def _from_datum(data):
    from process_parting_datum import resolve
    allowed={'units','axial','kerf','cut_length'}
    fields(data,('units','axial'),('kerf','cut_length','lengths','pieces','projection',
           'initial_trim','min_grip','clearance','face_loss','batch','combined_loss','pickup'))
    require(not ('kerf' in data and 'combined_loss' in data),'指定切断宽度后不能再计合计损耗')
    source=resolve(data)
    if source['checkpoints']:
        return dict(source,reason='。'.join(q['detail']for q in source['checkpoints']))
    if set(data)<=allowed:
        return source
    length=source['cut_length']
    args={k:v for k,v in data.items()if k!='axial'}
    args['cut_length']=length
    if 'pickup' in data:
        from process_pickup import pickup
        args.pop('kerf',None)
        return dict(pickup(args),separation=source)
    if 'batch' in data:
        return dict(_batch(args,_datum=source),separation=source)
    args.pop('units')
    args.pop('cut_length')
    return dict(plan(args,length,_datum=source),separation=source)


def parting(data):
    if isinstance(data,dict) and data.get('units')=='mm' and 'axial' in data:
        return _from_datum(data)
    require(isinstance(data, dict) and data.get('units') == 'mm' and 'cut_length' in data,
            '下料需给出 mm 单位和切下时的单件长度')
    if 'pickup' in data:
        from process_pickup import pickup
        return pickup(data)
    if 'batch' in data:
        return _batch(data)
    return plan({k: v for k, v in data.items() if k not in ('units', 'cut_length')},
                data['cut_length'])
