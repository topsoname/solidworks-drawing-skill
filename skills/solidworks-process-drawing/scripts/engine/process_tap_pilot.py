"""Tie a verified pilot operation to the following tap without drawing future threads."""
from copy import deepcopy
from math import dist

from process_chain import bounds, fmt, identifier, number, pair, require
from process_compare import EPS
from process_edges import edge_plan
from process_through import boundaries
from process_tapping import check as travel


def _hole(row, proof, name, step, change, edges):
    require(name in row['control'] and
            all(m in ('drill', 'bore', 'ream', 'grind_id') for m in row['control'][name]),
            f'{name} 底孔并非本序加工的单层孔')
    targets = edge_plan(dict(row, control={name: row['control'][name]}), proof['outgoing'],
                        proof['view_from'], proof['geometry']['after']['envelope'])
    require(len(targets) == 1 and targets[0]['role'] == 'mouth' and targets[0]['sweep'] == 360,
            f'{name} 缺少完整圆孔入口')
    mouth, = targets
    wall = proof['outgoing'][name]
    ends, pair_edges = boundaries(mouth, wall)
    existing = edges.setdefault(ends, deepcopy(proof.get(ends, [])))
    prior = [e for e in existing if e['feature'] == name]
    if prior:
        require(prior == pair_edges, f'{name} 底孔终止圆边与本序其他检查不符')
    else:
        existing.extend(pair_edges)
    spec = change.get('tap_diameters')
    require(spec, f'{name} 缺少已核实的攻前底孔和小径要求')
    diameter = number(wall['diameter'])
    lo, hi = bounds(spec['pilot_limits'], True)
    require(lo <= diameter <= hi, f'{name} 模型底孔超出丝锥允许范围')
    span = number(mouth['extent'][1])-number(mouth['extent'][0])
    require(span > 0, f'{name} 底孔有效长度无效')
    result = dict(entry=mouth['entry'], entry_evidence=wall['entry_evidence'],
                  start=mouth['center'], stop=pair_edges[1]['center'], end=pair_edges[1]['role'],
                  diameter_mm=fmt(diameter), span_mm=fmt(span), planned=spec['pilot'],
                  allowed=pair((lo, hi)), lower_margin=fmt(diameter-lo), upper_margin=fmt(hi-diameter),
                  tool=spec['tool'], mode=spec['mode'], basis=spec['basis'], material=spec['material'])
    if 'tap_travel' in step:
        hole = deepcopy(change['result'])
        if hole['end'] == 'blind':
            hole['depth'] = [fmt(span)]*2
        check = travel(step['tap_travel'], hole, (span, span))
        low, high = bounds(change['tap_travel']['tip_window'])
        a, b = bounds(check['tip_window'])
        require(a <= low <= high <= b, f'{name} 模型厚度未覆盖工艺行程窗口')
        result.update(planned_tip_window=pair((low, high)), model_tip_window=pair((a, b)))
    return result


def link(plan, row, route, proof, for_tap):
    """When explicitly requested, check the next operation. Leave this drawing's state intact."""
    target = identifier(for_tap)
    ops = route['operations']
    i = next(i for i, op in enumerate(ops) if op['id'] == row['id'])+1
    require(i < len(ops) and ops[i]['id'] == target, '请指定紧接本序的攻丝工序')
    require(i < len(plan['operations']), plan.get('reason', '指定工序未通过路线检查'))
    following = plan['operations'][i]
    require('profile' not in row and 'profile' not in following
            and all(m == ['tap'] for m in following['control'].values()),
            '指定工序须单独对本序已加工的底孔攻丝')
    holes, edges = {}, {}
    for step, change in zip(ops[i]['steps'], following['changes'], strict=True):
        name = change['feature']
        require(step['feature'] == name and name not in holes, '攻丝孔和工步对应关系不唯一')
        holes[name] = _hole(row, proof, name, step, change, edges)
    return dict(proof, **edges, tap_pilots=dict(for_stage=target, holes=holes,
                status='pilot_only', released=False))


def readback(spec, openings, depths, roles):
    """Check native model edges against the selected view and the measured cylinder."""
    records = []
    require(spec['status'] == 'pilot_only' and spec['released'] is False and spec['holes'],
            '底孔证据不能充当攻丝结果')
    for name, hole in spec['holes'].items():
        matches = [item for item in openings if item['feature'] == name]
        require(len(matches) == 1, f'{name} 未唯一读回底孔两端')
        item, = matches
        label = {'exit': 'exit', 'floor': 'floor', 'cone_start': 'cone'}[hole['end']]
        stop, faces = item.get(label+'_center'), item.get(label+'_faces')
        length = item.get('wall_mm' if label == 'exit' else 'depth_mm')
        require(stop and faces and length and item['shared_cylinder']
                and item['view'] == roles[name] and item['entry'] == hole['entry']
                and dist(item['mouth_center'], hole['start']) <= EPS and dist(stop, hole['stop']) <= EPS
                and abs(length-float(hole['span_mm'])) <= EPS and
                abs(item['diameter_mm']-float(hole['diameter_mm'])) <= EPS,
                f'{name} 底孔孔口、孔壁、终止位置或投影不符')
        for key in ('planned', 'allowed'):
            lo, hi = bounds(hole[key], True)
            require(lo <= number(item['diameter_mm']) <= hi, f'{name} 原生底孔直径超限')
        if label != 'exit':
            depth = depths.get(name)
            require(depth and depth['faces'] == faces and depth['view'] != item['view'] and
                    abs(depth['depth_mm']-length) <= EPS, f'{name} 侧视有效底深未落在同一终止圆边')
        records.append(dict(item, for_stage=spec['for_stage'], entry_evidence=hole['entry_evidence']))
    return records
