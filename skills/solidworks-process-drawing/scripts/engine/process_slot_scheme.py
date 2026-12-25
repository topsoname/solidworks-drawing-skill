"""Recover the controls of an open-slot plate from the two real skin loops.

The operation specifies the two datum ends and whether pitch or common-datum
locations are controlled. Distances and groups come from trimmed model edges.
This module does not change an existing dimension chain.
"""
from collections import defaultdict
from math import dist

from process_chain import fields, require
from process_compare import AXES, EPS


def _level(shape, axis, ref):
    require(ref in ('+'+AXES[axis], '-'+AXES[axis]), '槽定位基准与实际板边方向不符')
    return shape['bounds'][axis][int(ref[0] == '+')]


def _mm(x):
    require(x > EPS, '两起算面重合')
    return round(x, 6)


def dimension_scheme(stock, shape, datums):
    """Controls and real candidate edges. Indices follow physical model stations."""
    fields(datums, ('origin', 'row', 'positioning'), ('depth_positioning',))
    u, v = shape['across'], shape['depth']
    origin = _level(shape, u, datums['origin'])
    row = _level(shape, v, datums['row'])
    mode = datums['positioning']
    require(mode in ('chain', 'common'), '槽距需区分连续标注和共同起算')
    shared = bool(shape.get('arms') or stock['holes'])
    if stock['holes'] or 'depth_positioning' in datums:
        require(datums.get('depth_positioning') in ('chain','common'),
                '板内有孔时需区分槽深方向的连续标注和共同起算')
    slots = shape['slots']
    order = sorted(range(len(slots)), key=lambda i: abs(slots[i]['center'][u]-origin))
    require(order and len({s['arc'] for s in slots}) == len(order), '无完整的独立槽底')
    first = order[0]
    controls = []
    for axis in (u, v):
        a, b = shape['bounds'][axis]
        controls.append(dict(role='overall', axis=axis, value_mm=_mm(b-a), ends=[a,b]))
    controls.append(dict(role='thickness', axis=stock['axis'], value_mm=_mm(stock['thickness'])))
    centers = [s['center'] for s in slots]
    extra = {}
    if shared:
        from process_plate_chain import routing
        extra, measured = routing(stock, shape, datums, order, origin, row)
        controls.extend(measured)
    else:
        controls.append(dict(role='row', axis=v, datum=row, ends=[row, centers[first][v]],
                             candidates=order[:], value_mm=_mm(abs(row-centers[first][v]))))
        for j, i in enumerate(order):
            current = centers[i][u]
            if j == 0 or mode == 'common':
                controls.append(dict(role='origin', axis=u, datum=origin, slot=i,
                                     ends=[origin,current], value_mm=_mm(abs(current-origin))))
            else:
                prev = order[j-1]
                previous = centers[prev][u]
                controls.append(dict(role='pitch', axis=u, slots=[prev,i],
                                     ends=[previous,current], value_mm=_mm(abs(current-previous))))
        extra['centers'] = [dict(point=slots[i]['center'][:], arc=slots[i]['arc']) for i in order]
    groups = defaultdict(list)
    for i in order:
        slot = slots[i]
        require(abs(2*slot['radius']-slot['width']) <= EPS, '槽宽与半圆不符')
        groups[slot['width'],slot['radius']].append(i)
    for (width, radius), members in groups.items():
        for role, value in (('width', width), ('radius', radius)):
            q = dict(role=role, members=members[:], quantity=len(members), value_mm=_mm(value))
            if role == 'width':
                q['axis'] = u
            controls.append(q)
    legs = list(shape['chamfers'].values())
    require(not legs or max(legs)-min(legs) <= EPS, '倒角尺寸不同，不能用一项未注倒角控制')
    return dict(datums=dict(datums), order=order, controls=controls,
                common_chamfer_mm=legs[0] if legs else None,
                mouths=shape['mouth_count'], corners=shape['corner_count'],
                **extra)


def _matches(row, spec):
    if row['role'] != spec['role'] or row['axis'] != spec['axis']:
        return False
    if abs(row['value']-spec['value_mm']) > EPS:
        return False
    if row['role'] == 'pitch':
        return sorted(row['slots']) == sorted(spec['slots'])
    if abs(row['datum']-spec['datum']) > EPS:
        return False
    if row['role'] == 'row':
        return row['slot'] in spec['candidates']
    return row['slot'] == spec['slot']


def verify_datums(scheme, rows):
    """Trace a specified chain in order and test actual native arrow junctions."""
    if 'links' in scheme:
        from process_plate_chain import verify_routes
        return verify_routes(scheme, rows)
    roles = ('origin', 'pitch', 'row')
    current = [r for r in rows if r['role'] in roles]
    matched, errors = [], []
    for spec in scheme['controls']:
        if spec['role'] not in roles:
            continue
        candidates = [r for r in current if _matches(r,spec)]
        if len(candidates) == 1:
            record = candidates[0]
            matched.append(record)
            current.remove(record)
        else:
            errors.append(spec)
    if errors or current:
        return dict(complete=False, matched=[r['name'] for r in matched], joints=[],
                    checkpoints=[dict(kind='slot_datum', expected=errors,
                        observed=current, detail='实际起算面、槽心或被控制的跨距与工序依据不符')])
    route = [r for r in matched if r['role'] != 'row']
    joints, checkpoints = [], []
    if scheme['datums']['positioning'] == 'chain':
        for i, (a, b) in enumerate(zip(route, route[1:])):
            gap, x, y = min((dist(x, y), x, y) for x in a['tips'] for y in b['tips'])
            joint = dict(slot=scheme['order'][i], previous=a['name'], following=b['name'],
                         tips=[x,y], separation_mm=round(gap, 8))
            joints.append(joint)
            if gap > .003:
                checkpoints.append(dict(kind='slot_chain_break', **joint,
                                        detail='相邻定位尺寸的实际端点未共点，复核占位后整链对齐'))
    return dict(complete=not checkpoints, matched=[r['name'] for r in matched],
                joints=joints, checkpoints=checkpoints)
