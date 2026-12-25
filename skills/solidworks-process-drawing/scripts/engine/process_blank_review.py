"""Account for the whole contour, native callouts and unmachined skins of a slotted blank."""
from collections import defaultdict
from math import dist, pi, remainder

from process_blank_check import compare_outline
from process_chain import fields, require
from process_open_slots import openings
from process_printed_size import printed_sizes, _compare_lines
from process_rough_stations import _eq, _match
from process_slot_controls import read_controls
from process_slot_layout import arrange
from process_slot_follow import follow
from process_slot_scheme import dimension_scheme, verify_datums
from process_slot_targets import actual_edge, native_centers, plates, project


def _groups(shape, rows, role):
    groups = defaultdict(list)
    for i, slot in enumerate(shape['slots']):
        groups[slot[role]].append(i)
    labels = defaultdict(list)
    for r in rows:
        if r['role'] == role:
            x = shape['slots'][r['slot']][role]
            require(_eq(r['value'], x), '槽尺寸与代表槽的实测值不符')
            labels[x].append(r)
    out = []
    for x, members in sorted(groups.items()):
        reps = labels[x]
        if any(v['quantity'] > 1 for v in reps):
            require(len(reps) == 1 and reps[0]['quantity'] == len(members), '合标数量与同尺寸槽数不符')
        else:
            require(sorted(r['slot'] for r in reps) == members, '存在漏标或重复标注的槽')
        out.append(dict(kind=role, value_mm=x, members=members, representatives=[r['slot'] for r in reps],
                        controls=[r['name'] for r in reps]))
    return out


def _locations(shape, rows):
    n = len(shape['slots'])
    require(sorted(r['axis'] for r in rows if r['role'] == 'overall') == sorted(shape['bounds']) and
            sum(r['role'] == 'thickness' for r in rows) == 1, '需要唯一标出的长、宽和板厚')
    require(sum(r['role'] == 'row' for r in rows) == 1, '同排槽缺少共同基准定位或重复定位')
    links = defaultdict(set)
    positions = [r for r in rows if r['role'] in ('origin', 'pitch')]
    require(len(positions) == n, '槽中心尺寸链缺项或封闭')
    todo = set()
    for r in positions:
        if r['role'] == 'origin':
            todo.add(r['slot'])
        else:
            a, b = r['slots']
            links[a].add(b)
            links[b].add(a)
    seen = set()
    while todo:
        p = todo.pop()
        seen.add(p)
        todo.update(links[p]-seen)
    require(seen == set(range(n)), '槽距未连到外形基准')
    return dict(origins=[r['datum'] for r in positions if r['role'] == 'origin'],
                reference=next(r['datum'] for r in rows if r['role'] == 'row'))


def _chamfers(shape, proof):
    from process_chamfer_note import general_note
    note = general_note(proof)
    legs = list(shape['chamfers'].values())
    require(not legs or note and all(_eq(x, note['leg_mm']) for x in legs),
            '未注倒角与实际外角或槽口倒角不符，检查技术要求')
    return dict(leg_mm=note['leg_mm'] if legs else None, mouth=shape['mouth_count'],
                outside=shape['corner_count'])


def _skins(stock, side, drawing):
    proof = drawing['proof']
    symbols = [r for r in proof['records'] if r['kind'] == 7]
    labels = [d for d in drawing['display'].values() if d['t'] == 7]
    require(len(symbols) == len(labels) == 2, '需要两面各一个原生不去除材料符号')
    found = []
    k = side['axes'].index(stock['axis'])
    mat = side['transform']
    scale = mat[12]*mat[3*stock['axis']+k]
    for r in symbols:
        require(r['symbol'] == 2 and r['view'] == side['name'] and r['visible'] == 1 and not r['text'],
                '板厚视图的非加工符号错误')
        target, = r['targets']
        label, = [d for d in labels if d['name'] == r['name'] and
                  d.get('view', side['name']) == side['name']]
        require(not label['dangling'] and dist(label['position'][:2], r['position']) < .001 and
                abs(remainder(label['angle']-r['angle'], 2*pi)) < .00001, '非加工符号偏移或失去关联')
        _compare_lines(r['lines'], label['dd']['segs'])
        _, upper = actual_edge(stock, target, side=side)
        require(target[1][0] == 'line', '板面符号误指圆弧')
        a, b = [project(p, side) for p in target[1][1:]]
        p = r['position']
        require(_match(a[k], b[k]) and _match(p[k], a[k]) and dist(a, b) > .001 and
                _match(dist(a, p)+dist(b, p), dist(a, b)), '符号未贴在板面的投影实线上')
        outward = 1 if (2*upper-1)*scale > 0 else -1
        require(all((v[k]-p[k])*outward > .001 or dist(v, p) < .001
                    for line in r['lines'] for v in line), '非加工符号朝向板内')
        found.append(upper)
    require(sorted(found) == [0, 1], '两个非加工符号没有分别指向两侧板面')
    return sorted(found)


def blank_review(job):
    """One plate, one row of open slots and a thickness projection. Read only."""
    fields(job, ('drawing', 'layout', 'stock', 'source', 'registration'), ('datums','paper'))
    require('paper' not in job or 'datums' in job, '按计划复核排布前需要两向定位基准')
    drawing = job['drawing']
    require(drawing['stage'] == 'plate_blanking' and drawing['units'] == 'mm',
            '板件下料复核需要毫米制下料图')
    issues = []
    out = dict(status='hold', released=False, approved=False, complete=False, checkpoints=issues)
    context = 'plate_views'
    try:
        proof = drawing['proof']
        data = job['stock']
        require(data['model_digest'] == proof['model']['sha256'], '工程图关联的板件已经改变')
        main, side, normal = plates(proof, job['layout'], data['config'])
        context = 'plate_outline'
        stock, out['stock'] = compare_outline(data, job['source'], job['registration'], normal)
        context = 'slot_shape'
        shape = openings(stock)
        mixed = bool(stock['holes'] or shape['arms'])
        if mixed:
            require('datums' in job,'板内有孔或槽口不等长，需指定两向定位起点')
            scheme = dimension_scheme(stock,shape,job['datums'])
        out['slots'] = [{k: v for k, v in a.items() if k not in ('arc', 'sides', 'lips')}
                        for a in shape['slots']]
        context = 'slot_centers'
        drawn = any('plate_strokes_mm' in q for q in proof['auxiliary'] if q['kind']==13)
        if mixed or drawn:
            from process_plate_centers import shared_centers
            if mixed:
                marks = scheme
            else:
                line = [s['arc'] for s in shape['slots']]
                marks = dict(centers=[dict(arc=s['arc'],point=s['center']) for s in shape['slots']],
                             components=[line],links=list(zip(line,line[1:])))
            centers,out['connections'] = shared_centers(stock,main,proof['auxiliary'],marks)
        else:
            centers = native_centers(stock, shape, main, proof['auxiliary'])
        context = 'plate_sizes'
        values = printed_sizes(drawing)
        issues.extend(values['checkpoints'])
        rows = []
        for active in values['sizes']:
            context = 'slot_attachment'
            try:
                rows.extend(read_controls(stock, shape, main, side, centers, drawing, [active]))
            except (ValueError, TypeError, IndexError, KeyError, AttributeError, OverflowError) as exc:
                issues.append(dict(kind=context, detail=str(exc), name=active['name'],
                                   view=active['view'], key=active['key'],
                                   position_mm=drawing['display'][active['key']]['position'][:2]))
        out['controls'] = sorted(rows, key=lambda r: (r['view'], r['name']))
        if not issues:
            context = 'slot_locations'
            if mixed:
                require(sorted(r['axis'] for r in rows if r['role']=='overall')==sorted(shape['bounds'])
                        and sum(r['role']=='thickness' for r in rows)==1,'需要唯一标出的长、宽和板厚')
                out['locations'] = [r for r in rows if r['role'] in ('locate','spacing','arm')]
            else:
                out['locations'] = _locations(shape, rows)
            context = 'slot_quantity'
            out['groups'] = [_groups(shape, rows, kind) for kind in ('width', 'radius')]
            if 'datums' in job:
                context = 'slot_scheme'
                if not mixed:
                    scheme = dimension_scheme(stock, shape, job['datums'])
                out['datums'] = dict(job['datums'])
                if mixed and 'paper' in job:
                    from process_plate_chain import verify_routes
                    plan = arrange(stock,shape,main,side,scheme,job['paper'])
                    out['path'] = verify_routes(scheme,rows,plan['splits'])
                else:
                    out['path'] = verify_datums(scheme, rows)
                issues.extend(out['path']['checkpoints'])
                if mixed and not issues:
                    out['groups'].extend(dict(kind='bore', value_mm=r['value'], quantity=r['quantity'],
                                              suffix=r['suffix'], rim=r['rim'], controls=[r['name']])
                                         for r in rows if r['role']=='bore')
                if not issues and 'paper' in job:
                    context = 'slot_placement'
                    paper = job['paper']
                    if not mixed:
                        plan = arrange(stock, shape, main, side, scheme, paper)
                    out['placement'] = follow(plan, paper['style'], drawing['display'], rows)
                    issues.extend(out['placement']['checkpoints'])
        context = 'plate_chamfers'
        out['chamfers'] = _chamfers(shape, proof)
        context = 'plate_surfaces'
        out['skins'] = _skins(stock, side, drawing)
    except (ValueError, TypeError, IndexError, KeyError, AttributeError, OverflowError) as exc:
        issues.append(dict(kind=context, detail=str(exc)))
    if not issues:
        out.update(complete=True, status='review_only')
    return out
