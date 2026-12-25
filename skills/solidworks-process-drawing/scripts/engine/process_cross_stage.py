"""Make one new bore meet a known through bore; do not infer a tool travel."""
from copy import deepcopy
from math import dist, isclose, pi

from process_chain import bounds, fields, identifier, number, pair, require
from process_compare import AXES, EPS, _read
from process_cross import scan
from process_fixture import vector
from process_projection import frames


def operation(before, op, planes):
    from process_route import _plane, _references
    fields(op, ('id', 'locate', 'clamp', 'inspect_from', 'steps', 'setup_view'), ('highlight',))
    require(len(op['steps']) == 1, '交叉孔请单列本序与实际入口')
    step, = op['steps']
    fields(step, ('method', 'feature', 'intersects', 'entry', 'xy', 'diameter', 'end'))
    main, new = identifier(step['intersects']), identifier(step['feature'])
    require(new not in before and step['method'] == 'cross_bore', '交叉孔必须是新孔')
    require(all(k == main or obj['kind'] == 'plane' for k, obj in before.items()), '来料只支持一个原通孔')
    old = before.get(main, {})
    require(set(old) == {'kind', 'entry', 'xy', 'diameter', 'end'} and old['kind'] == 'hole'
            and old['end'] == 'through', '需指定原直通孔及实际轴心')
    entry = _plane(before, step['entry'])
    require(entry in planes and old['entry'] in planes, '交叉孔和原通孔均需指明入口面方向')
    a, b = planes[old['entry']][1], planes[entry][1]
    require(a != b, '交叉孔与原孔的轴向必须正交')
    third, = set(AXES)-{a, b}
    xy = vector(step['xy'], 2)
    require(number(old['xy'][AXES.replace(a, '').index(third)]) == xy[AXES.replace(b, '').index(third)],
            '两孔计划轴线偏置')
    size = bounds(step['diameter'], True)
    require(step['end'] in ('into_bore', 'through'), '明确通到原孔或贯穿整个零件')
    if step['end'] == 'into_bore':
        require(size[1] <= bounds(old['diameter'], True)[0], '单侧全径开口不能大于原通孔')
    locate = _references(op['locate'], before, '装夹定位')
    clamp = _references(op['clamp'], before, '夹紧接触')
    require(main not in locate+clamp, '夹具与原孔的相贯处可能干涉，需单独核实')
    require(isinstance(op['setup_view'], dict), '给出装夹视向')
    frames(op['setup_view'])
    fixture = dict(setup_view=deepcopy(op['setup_view']))
    state = deepcopy(before)
    feature = dict(kind='hole', entry=entry, end=step['end'], xy=pair(xy),
                   diameter=pair(size), intersects=main)
    state[new] = feature
    inspect_from = _references(op['inspect_from'], state, '检验起点')
    changed = dict(feature=new, method='cross_bore', result=feature, tool_travel_verified=False)
    row = dict(id=op['id'], profile='cross', incoming=before, outgoing=state, fixture=fixture,
               locate=locate, clamp=clamp, inspect_from=inspect_from, control={new: ['cross_bore']},
               context_only=list(before), changes=[changed], depths={}, groups=[], chains={})
    if 'highlight' in op:
        require(op['highlight'] == 'red_thick', '加工边显示方式无效')
        row['highlight'] = op['highlight']
    return row


def _stock(before, info, prior):
    # A through bore removes a full circle from its two normal end faces.
    from process_cross import _index, _planes
    faces = _index(f for f in before['faces'] if f['code'][0] == 4001)
    env = info['envelope']
    for key, side in _planes(faces, env).items():
        area = 1
        for k in AXES:
            if k != side[1]:
                area *= env[k][1]-env[k][0]
        if side[1] == prior['axis']:
            area -= pi*(prior['diameter']/2)**2
        require(isclose(area, faces[key]['code'][1], rel_tol=1e-7, abs_tol=.00005),
                '来料外端面有未说明的变化')


def verify(planes, row, before, after, same_frame):
    from process_stage import _in_range, _match, _record_count
    require(same_frame is True, '须确认两模型原点、方向和单位一致')
    left, right = _read(before)[0], _read(after)[0]
    require(not left['source_issues'] and not right['source_issues'] and not left['unsupported_faces'],
            '交叉孔前后有未解决的几何问题')
    require((left['model_digest'], left['config']) != (right['model_digest'], right['config']),
            '交叉孔来料和本序不能为同一份模型和配置')
    require(left['envelope'] == right['envelope'], '交叉孔工序改变了来料外轮廓')
    incoming = _match(row['incoming'], planes, before)
    require(_record_count(incoming) == len(before['holes']) and not after['holes'],
            '存在尚未对应的孔特征，需核实孔口与层深')
    new, = row['control']
    spec = row['outgoing'][new]
    main = spec['intersects']
    prior = incoming[main]
    _stock(before, left, prior)
    shape = scan(after)
    side = planes[spec['entry']]
    cuts = shape['bores']
    require(set(cuts) == {side[1], prior['axis']}, '原孔或本序孔方向不符')
    old, current = cuts[prior['axis']], cuts[side[1]]
    old_xy = [old['center'][k] for k in AXES if k != prior['axis']]
    require(len(old['openings']) == 2 and round(2*old['radius'], 8) == prior['diameter']
            and old_xy == prior['center'],
            '来料孔径、位置或两端孔口改变')
    expected = {side}
    if spec['end'] == 'through':
        expected.add(('-' if side[0] == '+' else '+')+side[1])
    require(set(current['openings']) == expected, '交叉孔的进刀侧或对侧出口不符')
    center = [current['center'][k] for k in AXES if k != side[1]]
    require(dist(center, list(map(float, spec['xy']))) <= EPS, '交叉孔轴心位置不符')
    diameter = round(2*current['radius'], 8)
    _in_range(diameter, spec['diameter'], '本序交叉孔径')
    outgoing = deepcopy(incoming)
    outgoing[main]['openings'] = old['openings']
    outgoing[new] = dict(axis=side[1], center=center, diameter=diameter, openings=current['openings'],
                         entry_evidence='route_and_rim')
    actual = dict(feature=new, intersects=main, entry=side, opening_count=len(expected),
                  diameter=diameter, tool_travel_verified=False, projection=shape['projection'])
    plan = dict(feature=new, entry=side, shape=shape, highlight='highlight' in row)
    result = {k: row[k] for k in ('profile', 'fixture', 'locate', 'clamp', 'inspect_from', 'changes',
                                  'control', 'context_only', 'depths', 'groups', 'chains')}
    return dict(result, status='review_only', incoming=incoming, outgoing=outgoing,
                geometry=dict(before=left, after=right, actual=[actual], issues=[]),
                view_from={new: side}, cross_views=plan)
