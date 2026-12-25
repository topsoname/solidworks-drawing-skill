"""Keep the requested axial datum, even when a stepped part flips between cuts."""
from math import dist

from process_chain import bounds, fmt, number, require
from process_compare import EPS
from process_groove import control_face
from process_projection import frames, orientation
from turret_scan import _projector


def face_role(row, face):
    if face not in row['incoming']:
        return 'created'
    return 'recut' if face in row['control'] else 'retained'


def cut_dimensions(row):
    """Yield only direct axial controls, in cutting order, from a reviewed bar operation."""
    for index, change in enumerate(row['changes'], 1):
        if 'reference' in change:
            target = control_face(change)
            yield change['reference'], target, change['size'], index
        if 'far_shoulder' in change:
            yield change['shoulder'], change['far_shoulder'], change['width'], index


def measure(row, state):
    """A cross-check on two existing faces does not issue another cutting dimension."""
    result, spans = [], {}

    def add(origin, to, purpose, limits):
        delta = number(state[to]['coordinate'])-number(state[origin]['coordinate'])
        lo, hi = bounds(limits, True)
        require(lo <= abs(delta) <= hi, f'{origin} 到 {to} 的实际轴向距离与范围不符')
        result.append(dict(origin=origin, to=to, purpose=purpose, size=fmt(abs(delta)),
                           model_delta=fmt(delta), origin_state=face_role(row, origin),
                           destination_state=face_role(row, to)))
        span = frozenset((origin, to))
        if span in spans:
            # One-based local index. Reversing a check keeps its datum and changes the sign.
            result[-1]['same_span_as'] = spans[span]
        else:
            spans[span] = len(result)

    for origin, to, limits, _ in cut_dimensions(row):
        add(origin, to, 'cut', limits)
    for check in row['distances']:
        add(check['origin'], check['to'], 'check_only', check['size'])
    return result


def readback(proof, key, matrix, journals):
    """Verify signed projections of all stations and every declared path in one view."""
    basis = frames(proof['fixture'].get('setup_view'))[key]
    orientation(key, matrix, basis)
    axis = proof['profile_edges'][0]['entry'][1]
    require(basis[2][1] != axis, '轴向核对需纵向视图')
    component = int(basis[1][1] == axis)
    sign = 1 if basis[component][0] == '+' else -1
    scale = matrix[12]
    epsilon = 2*EPS*scale+4e-6
    state = proof['outgoing']
    stations = {}
    edges = {(r['journal'], r['entry'][0]): r for r in proof['profile_edges']}
    project = _projector(matrix)
    expected = {r['journal'] for r in proof['profile_edges']}
    observed = {j['journal'] for j in journals}
    require(expected == observed and len(journals) == len(expected), '缺失或重复轴段')
    for journal in journals:
        name = journal['journal']
        require(journal['view'] == key, f'{name} 不能跨视图追查轴向尺寸')
        for side, field in enumerate(('start', 'stop')):
            record = journal[field]
            face, xy = record['face'], record['xy_mm']
            edge = edges[name, '-+'[side]]
            require(record['feature'] == name and face == edge['face'] and
                    record['source'] in ('display', 'model') and
                    face in state and 'coordinate' in state[face] and
                    abs(state[face]['coordinate']-state[name]['span'][side]) <= EPS,
                    f'{name} 的端圆与轴肩位置不一致')
            center = project([x/1000 for x in edge['center']])[:2]
            require(dist(center, xy) <= epsilon, f'{face} 投影中心或轴向位置不符')
            if face in stations:
                require(dist(xy, stations[face]) <= epsilon, f'{face} 内外圆边投影错位')
            if record['source'] == 'display' or face not in stations:
                stations[face] = xy

    require(proof['axial_paths'] == measure(proof, state), '轴向核对的起点、终点或方向发生变化')
    result = []
    for path in proof['axial_paths']:
        a, b = path['origin'], path['to']
        require(a in stations and b in stations, f'{a} 到 {b} 缺少纸面端圆')
        xy, uv = stations[a], stations[b]
        delta = uv[component]-xy[component]
        expected_delta = float(path['model_delta'])*sign*scale
        require(delta*expected_delta > 0 and abs(delta-expected_delta) <= epsilon and
                abs(uv[1-component]-xy[1-component]) <= epsilon, f'{a} 到 {b} 的轴向投影反向或错位')
        result.append(dict(path, view=key, origin_xy=xy, to_xy=uv,
                           paper_axis='XY'[component], paper_delta_mm=round(delta, 6)))
    report = dict(axial_paths=result)
    if 'grip' in proof['fixture']:
        from process_grip import on_paper
        report['grip'] = on_paper(proof, key, stations, component, sign, scale)
    movements = []
    observed = proof['geometry']['actual']
    require(len(observed) == len(proof['changes']), '轴向实测记录数量不符')
    for c, record in zip(proof['changes'], observed):
        if 'stock' not in c:
            continue
        face = c['feature']
        prior = proof['incoming'][face]
        current = state[face]
        axis_sign = 1 if current['normal'][0] == '+' else -1
        old, new = (number(f['coordinate']) for f in (prior, current))
        stock = (old-new)*axis_sign
        low, high = bounds(c['stock'], True)
        controlled = 'removal' in c
        require(face in stations and prior['normal'] == current['normal']
                and record.get('feature') == face and low <= stock <= high
                and number(record.get('before_mm')) == old and number(record.get('after_mm')) == new
                and number(record.get('stock')) == stock
                and record.get('controlled_removal', False) is controlled,
                f'{face} 的两次实测位置或去量有误')
        if controlled:
            require(c['removal'] == c['stock'] and 'reference' not in c, '去量控制与磨后尺寸不可混用')
        # The superseded face belongs to the input model only. Do not invent
        # a second selectable plane or a dimension to it on the current view.
        movements.append(dict(feature=face, view=key, control='removal' if controlled else 'distance',
                              incoming_mm=fmt(old), current_mm=fmt(new), removed_mm=fmt(stock),
                              current_xy=stations[face], paper_axis='XY'[component],
                              paper_direction='+' if (new-old)*sign > 0 else '-'))
    if movements:
        report['axial_stock'] = movements
    return report


def on_paper(proof, key, matrix, journals):
    return readback(proof, key, matrix, journals)['axial_paths']
