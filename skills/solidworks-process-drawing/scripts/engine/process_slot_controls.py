"""Reconstruct plate dimensions from native references, witness legs and arrow tips."""
from math import dist, hypot

from process_chain import require
from process_rough_stations import _eq, _match, _trace
from process_slot_targets import actual_edge, center_edge, project


def _endpoint(target, stock, shape, view, k, centers, side):
    if target[0] == 'sketch':
        require(not side, '板厚不能量到中心线')
        key, points = center_edge(target, centers, view, k)
        return 'center', key, points
    key, upper = actual_edge(stock, target, side=view if side else None)
    if target[1][0] == 'circle':
        require(not side and key in centers, '定位所指圆弧不是本组槽底')
        return 'center', key, [project(target[1][1], view)]
    pts = [project(p, view) for p in target[1][1:]]
    require(_eq(pts[0][k], pts[1][k], .001) and not _eq(pts[0][1-k], pts[1][1-k]),
            '尺寸界线与实测边不平行或端视退化')
    if side:
        return 'skin', upper, pts
    return ('flat' if key in shape['flats'] else 'wall'), key, pts


def _measure(r, d, size, stock, shape, view, centers, side):
    dim = r['dimension']
    require(dim['axis'] in ('h', 'v') and len(r['targets']) == 2, '需要两条实边或已验证的槽中心')
    k = int(dim['axis'] == 'v')
    refs = [_endpoint(t, stock, shape, view, k, centers, side) for t in r['targets']]
    count = sum(t == 'center' for t, _, _ in refs)
    require(sorted(dim['arc']) == [0]*(2-count)+[1]*count, '定位端点没有量到圆心')
    if any(t[0] == 'sketch' for t in r['targets']):
        require(r.get('center_reference') is True, '不能借用草图线代替原生中心')
    refs.sort(key=lambda item: item[2][0][k])
    tips = sorted(([p[0]*1000, p[1]*1000] for p in d['dd']['arrows']), key=lambda pt: pt[k])
    a, b = tips
    span = float(size['printed_mm'])*view['transform'][12]
    require(_match(a[1-k], b[1-k]) and _match(b[k]-a[k], span), '箭头间距与可见值不一致')
    offsets = []
    for tip, (kind, key, points) in zip(tips, refs):
        origins = sorted(p[1-k] for p in points)
        if (kind=='flat' and len(points)==2 and origins[0]<tip[1-k]<origins[-1]
                and _match(tip[k],points[0][k])):
            # A dimension terminating on the visible flat has no separate
            # witness on that side. The arrow itself must lie on the flat.
            origins = [tip[1-k]]
        if tip[1-k] > origins[-1]:
            origins = origins[-1:]
        elif tip[1-k] < origins[0]:
            origins = origins[:1]
        try:
            offsets.append(_trace(r['lines'], points[0][k], tip, k, origins))
        except ValueError as exc:
            raise ValueError('尺寸界线未从实测边或指定中心符号连续连到箭头') from exc
    require(_match(*offsets), '两条尺寸界线的偏移不同')
    return refs, view['axes'][k], tips


def _read_passage(lines, stock, view, rims, k):
    """Follow the printed strokes including their ends past the arrowheads."""
    from process_radius_space import _away
    for hole in stock['holes']:
        key = hole['key']
        circle = stock['front'][key]
        q = project(circle['center'], view)
        radius = circle['diameter']*view['transform'][12]/2
        for a, b in lines:
            # The witness belonging to this particular measured rim is allowed
            # to start at its own centre. A neighbouring witness is not.
            if key in rims and max(abs(t[k]-q[k]) for t in (a, b)) < .003:
                continue
            require(_away(q, a, b) >= radius+.35-.003,
                    '定位尺寸线或界线经过其他孔口，受影响孔心 '+str(hole['center']))


def _linear(r, d, size, stock, shape, view, centers, side):
    refs, axis, tips = _measure(r, d, size, stock, shape, view, centers, side)
    kinds = sorted(t for t, _, _ in refs)
    keys = [q[1] for q in refs]
    base = dict(axis=axis, tips=tips)
    if side:
        require(axis == stock['axis'] and set(keys) == {0, 1}, '板厚不是两板面实际距离')
        return dict(base, role='thickness')
    if kinds == ['flat', 'flat']:
        levels = sorted(shape['flats'][k][1] for k in keys)
        for arm in shape.get('arms',()):
            if arm['flat'] in keys:
                other = next(k for k in keys if k!=arm['flat'])
                require(axis==shape['depth'] and _eq(shape['flats'][other][1],arm['ends'][1]),
                        '槽臂应直接量短臂端面到对边')
                return dict(base,role='arm',short=arm['flat'],opposite=shape['flats'][other][1])
        require(all(_eq(x, y) for x, y in zip(levels, shape['bounds'][axis])), '未直接标最大外形')
        return dict(base, role='overall')
    slots = shape['slots']
    if kinds == ['wall', 'wall']:
        hits = [i for i, slot in enumerate(slots) if set(slot['sides']) == set(keys)]
        require(len(hits) == 1 and axis == shape['across'], '槽宽必须量同一槽的两条直壁')
        return dict(base, role='width', slot=hits[0])
    if stock['holes'] or shape.get('arms'):
        rims = [key for t,key,_ in refs if t=='center']
        require(kinds in (['center','center'],['center','flat']) and len(rims)==len(set(rims)),
                '孔槽定位必须量至实际中心或外边')
        k = view['axes'].index(axis)
        level = tips[0][1-k]
        for rim in rims:
            origin = stock['front'][rim]['center']
            normal = project(origin,view)[1-k]
            for key in centers:
                pt = stock['front'][key]['center']
                if key!=rim and _eq(pt[axis],origin[axis]):
                    pos = project(pt,view)[1-k]
                    require((pos-normal)*(level-pos)<.00001,
                            '尺寸界线经过更近的同列孔槽，应改挂靠近尺寸线的中心')
        _read_passage(r['lines'], stock, view, rims, k)
        if len(rims)==2:
            return dict(base,role='spacing',rims=rims)
        _,datum=shape['flats'][next(key for t,key,_ in refs if t=='flat')]
        return dict(base,role='locate',rims=rims,datum=datum)
    table = {slot['arc']: i for i, slot in enumerate(slots)}
    ends = [table[key] for t, key, _ in refs if t == 'center']
    if kinds == ['center', 'center']:
        require(axis == shape['across'] and len(set(ends)) == 2, '槽距需要两个不同的槽中心')
        return dict(base, role='pitch', slots=ends)
    require(kinds == ['center', 'flat'], '定位应由外边至槽底中心')
    edge = next(key for t, key, _ in refs if t == 'flat')
    ref, datum = shape['flats'][edge]
    require(axis == ref, '定位基准与测量方向不符')
    return dict(base, role='origin' if axis == shape['across'] else 'row', slot=ends[0], datum=datum)


def _radius(r, d, size, stock, shape, view):
    target, = r['targets']
    key, _ = actual_edge(stock, target)
    index, = [i for i, slot in enumerate(shape['slots']) if slot['arc'] == key]
    edge = stock['front'][key]
    center = project(edge['center'], view)
    mid = project(edge['arc_mid'], view)
    arrow, = d['dd']['arrows']
    tip = [v*1000 for v in arrow[:2]]
    dx, dy = [q-p for p, q in zip(center, tip)]
    rad = float(size['printed_mm'])*view['transform'][12]
    require(_match(hypot(dx, dy), rad) and _match(dist(center, mid), rad) and
            dx*(mid[0]-center[0])+dy*(mid[1]-center[1]) > 0, '半径箭头偏离实际的半圆弧')
    require(_match(abs(dx*arrow[3]+dy*arrow[4]), rad) and
            _match(dx*arrow[4]-dy*arrow[3], 0), '半径箭头没有沿径向指示')
    require(any(dist(x, tip) < .003 and dist(y, center) < .003
                for a, b in r['lines'] for x, y in ((a, b), (b, a))), '径向尺寸线未连至弧心')
    return dict(role='radius', slot=index, tips=[tip])


def _bore(r, d, size, stock, view):
    target, = r['targets']
    key,_ = actual_edge(stock,target)
    require(key in {h['key'] for h in stock['holes']}, '孔径标注未指向本序贯穿孔')
    center = project(stock['front'][key]['center'],view)
    arrow, = d['dd']['arrows']
    tip = [x*1000 for x in arrow[:2]]
    rad = float(size['printed_mm'])*view['transform'][12]/2
    axis = [b-a for a,b in zip(center,tip)]
    far = [b-a for b,a in zip(center,axis)]
    require(_match(dist(center,tip),rad) and
            dist([a*rad for a in arrow[3:5]],axis)<.003 and
            any(dist(p,tip)<.003 and dist(q,far)<.003 for a,b in r['lines']
                for p,q in ((a,b),(b,a))), '整圆直径箭头或通过孔心的尺寸线位置错误')
    return dict(role='bore',rim=key,suffix=size['suffix'],tips=[tip])


def read_controls(stock, shape, main, side, centers, drawing, sizes):
    table = {(v['view'], v['name']): v for v in drawing['proof']['records'] if v['kind'] == 4}
    rows = []
    for size in sizes:
        require(not size['reference'], '不能用参考尺寸控制下料')
        r = table[size['view'], size['name']]
        d = drawing['display'][size['key']]
        is_side = r['view'] == side['name']
        view = side if is_side else main
        require(view['name'] == r['view'], '标注不在预期视图')
        if size['kind']=='bore' and not is_side:
            row = _bore(r,d,size,stock,view)
        elif size['kind'] == 'radius' and not is_side:
            row = _radius(r, d, size, stock, shape, view)
        else:
            require(size['kind'] == 'length', '存在此板件流程未处理的标注形式')
            row = _linear(r, d, size, stock, shape, view, centers, is_side)
        require(row['role'] in ('width', 'radius', 'bore') or size['quantity'] == 1, '定位或外形尺寸不应带数量')
        # Preserve full precision in the geometry checks. Native Save / Open can
        # change the last binary digit of an arrow coordinate on the sheet.
        row['tips'] = [[round(v, 8) for v in pt] for pt in row['tips']]
        rows.append(dict(row, name=r['name'], key=size['key'], view=r['view'],
                         quantity=size['quantity'], value=float(size['printed_mm'])))
    return rows
