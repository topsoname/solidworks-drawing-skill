"""Pierce the flat stock, then cut out a blank or form one right-angle bend."""
from copy import deepcopy
from itertools import combinations

from process_bend import _ends, _minus, fold
from process_chain import bounds, fields, identifier, pair, require
from process_compare import AXES
from process_projection import DIRECTIONS, frames


def initial(stock):
    require(len(stock) == 1, '一次只处理一张矩形板料')
    name, = stock
    spec = stock[identifier(name)]
    directions = ('fixed_normal', 'return_normal', 'width_direction')
    faces = ('ends', 'sides', 'skins')
    dims = ('length', 'width', 'thickness')
    fields(spec, ('kind', *directions, *faces, *dims))
    axes = [identifier(spec[k]) for k in directions]
    require(all(v in DIRECTIONS for v in axes) and set(v[1] for v in axes) == set(AXES),
            '两翼内法向和板宽方向须为三个正交的主轴方向')
    references = {name}
    for key in faces:
        labels = spec[key]
        require(isinstance(labels, list) and len(labels) == 2, f'{key} 须给两个面名')
        references.update(map(identifier, labels))
    require(len(references) == 7, '板料与各端面、侧边、板面不可重名')
    sheet = deepcopy(spec)
    for k in dims:
        sheet[k] = pair(bounds(spec[k], True))
    return {name: dict(sheet, state='flat')}


def _pierce(sheet, step, inspect):
    fields(step, ('method', 'feature', 'diameter', 'entry', 'along', 'across'))
    require(identifier(step['entry']) in sheet['skins'], '冲孔入口须为板面')
    name = identifier(step['feature'])
    diameter = bounds(step['diameter'], True)
    hole = dict(kind='piercing', diameter=pair(diameter), entry=step['entry'])
    for key, ends, field in [('along', 'ends', 'from_fixed'), ('across', 'sides', 'from_side')]:
        raw = step[key]
        fields(raw, ('from', 'size'))
        ref = identifier(raw['from'])
        require(ref in sheet[ends] and ref in inspect, f'{name} 冲孔定位起算面或检验方向不符')
        hole[key] = {'from': ref, 'size': pair(bounds(raw['size'], True))}
        front, back = _ends(hole, sheet, key)
        require(min(front[0], back[0]) > diameter[1]/2, f'{name} 孔边触及板料外缘')
        hole[field] = pair(front)
    return hole


def separation(p, q):
    """Smallest squared center distance and largest sum of radii on the flat."""
    distance2 = 0
    for key, field in [('along', 'from_fixed'), ('across', 'from_side')]:
        # Difference from the same reference cancels the common blank size.
        if p[key]['from'] == q[key]['from']:
            delta = _minus(bounds(p[key]['size']), bounds(q[key]['size']))
        else:
            delta = _minus(bounds(p[field]), bounds(q[field]))
        distance2 += max(0, delta[0], -delta[1])**2
    total = sum(bounds(v['diameter'])[1] for v in (p, q))
    return distance2, total/2


def _spacing(holes):
    for (a, p), (b, q) in combinations(holes.items(), 2):
        distance2, radii = separation(p, q)
        require(distance2 > radii**2, f'{a} 和 {b} 冲孔可能交叠或相切')


def operation(before, op):
    from process_route import _references
    fields(op, ('id', 'locate', 'clamp', 'inspect_from', 'steps'), ('setup_view', 'highlight', 'cutting'))
    stock, = [k for k, v in before.items() if v['kind'] == 'sheet']
    sheet = before[stock]
    require(sheet['state'] == 'flat', '仅从平整矩形来料冲孔、落料或折弯')
    faces = set(sheet['ends']+sheet['sides']+sheet['skins'])
    locate = _references(op['locate'], faces, '装夹定位')
    clamp = _references(op['clamp'], faces, '夹紧接触')
    inspect = _references(op['inspect_from'], faces, '检验起点')
    steps = op['steps']
    require(isinstance(steps, list) and steps and all(isinstance(s, dict) for s in steps),
            '须按实际工序给出冲孔或折弯')
    changes, control, state = [], {}, deepcopy(before)
    methods = {identifier(s.get('method')) for s in steps}
    blank = 'blank' in methods
    if methods <= {'pierce', 'blank'}:
        entries = {identifier(s.get('entry')) for s in steps}
        require(len(entries) == 1 and entries.issubset(sheet['skins']), '本序须从同一板面冲入')
        if blank:
            require('feed' in sheet and steps[-1]['method'] == 'blank'
                    and all(s['method'] == 'pierce' for s in steps[:-1]),
                    '落料仅限条料的末步，可在本工位同时冲孔')
        for step in (steps[:-1] if blank else steps):
            key = identifier(step.get('feature'))
            require(key not in faces and key not in state, '孔名与已有要素重名')
            state[key] = _pierce(sheet, step, inspect)
            changes.append(dict(feature=key, method='pierce', result=state[key]))
            control[key] = ['pierce']
        _spacing({k: v for k, v in state.items() if k != stock})
        if blank:
            from process_blank_route import station
            require(steps[-1].get('feature') == stock, '落料对象须为当前条料')
            plan = station(sheet, steps[-1], inspect, len(state)-1)
            state[stock].update(state='blanked', outline=plan)
            control[stock] = ['blank']
            changes.append(dict(feature=stock, method='blank', result=plan))
    else:
        require('feed' not in sheet and methods == {'fold90'} and len(steps) == 1, '折弯工序只处理一次直角折弯')
        step, = steps
        require(step.get('feature') == stock, '折弯对象须为原板料')
        require(set(sheet['ends']+[sheet['skins'][1]]) <= set(inspect),
                '核对两翼外尺寸须包括两自由端及外板面')
        plan = fold(sheet, step, {k: v for k, v in before.items() if k != stock})
        state[stock].update(state='formed', bend=plan)
        for k, position in plan['holes'].items():
            state[k].update(formed=position)
        control[stock] = ['fold90']
        changes.append(dict(feature=stock, method='fold90', result=plan))
    fixture, display = dict(contact_verified=False), {}
    if 'cutting' in op:
        from process_blank_route import cutting
        require('feed' in sheet, '剪切力参数只适用于已指定送料方向的条料')
        display['cutting'] = cutting(op['cutting'])
    if 'setup_view' in op:
        require(isinstance(op['setup_view'], dict), '需明确装夹方向')
        frames(op['setup_view'])
        fixture['setup_view'] = deepcopy(op['setup_view'])
    if 'highlight' in op:
        require(op['highlight'] == 'red_thick', '加工边显示方式无效')
        display['highlight'] = op['highlight']
    return dict(id=op['id'], profile='blank' if blank else 'sheet', fixture=fixture, incoming=before, outgoing=state,
                control=control, context_only=[k for k in before if k not in control],
                changes=changes, locate=locate, clamp=clamp, inspect_from=inspect,
                groups=[], chains={}, depths={}, **display)
