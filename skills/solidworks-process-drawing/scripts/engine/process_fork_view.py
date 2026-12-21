"""Project each operation from its machining side, retaining the relevant profile."""
from math import dist

from process_angle_view import profile_role
from process_chain import require
from process_compare import AXES, EPS, geometry_signature
from process_fork import _sign
from process_panel_view import _distance
from process_projection import frames


def bind(proof, row, shape, patches):
    name, = row['control']
    change, = row['changes']
    cut, entry = change['cut'], change['entry']
    x, y, z = shape['length'], shape['width_axis'], shape['height']
    basis = frames(row['fixture']['setup_view'])
    main, side = [], []
    top_view = entry[1] == z[1]
    profile = profile_role(y, basis) if top_view else next(k for k, axes in basis.items() if axes[2] == z)
    require(profile != 'F' and basis['F'][2] == entry, '叉形件需进刀侧正视及正交的厚度投影')
    port = basis[profile][2] if top_view else entry
    lug = shape['lugs'][port]
    low, high = shape['across']
    a, b, c = shape['toe']+(high-low)/2, shape['shoulder'], shape['end']
    base, deck = shape['bottom'], shape['deck']
    plan, section = (main, side) if top_view else (side, main)
    values = dict(deck=deck-base, lug_length=c-b, wall=lug['span'][1]-lug['span'][0],
                  port=port, width=high-low, method=cut)

    def xyz(h, t, v):
        raw = {x[1]: _sign(x)*h, y: t, z[1]: _sign(z)*v}
        return [raw[k] for k in AXES]

    def edge(group, label, face, other, mark=False, **data):
        sig = geometry_signature([patches[face], patches[other]])
        group.append(dict(role=label, feature=name, panel_faces=sig, entry=entry,
                          in_profile=group is side, mark=bool(mark and row.get('highlight')), **data))

    def line(group, label, face, other, p, q, mark=False):
        edge(group, label, face, other, mark, segment=[xyz(*p), xyz(*q)])

    def hole(group, key, surface, point, mark):
        item = shape['bores'][key]
        point = {**item['center'], item['axis']: point}
        edge(group, 'hole', surface, 'bore.'+key, mark, center=[point[k] for k in AXES],
             endpoints=[], diameter=item['diameter'], sweep=360.)
        detail = dict(diameter=item['diameter'], from_end=c-_sign(x)*item['center'][x[1]])
        values['pad' if key == 'pad' else 'lug'] = detail
        if key == 'pad':
            detail['from_low_side'] = item['center'][y]-low
        else:
            detail['from_bottom'] = _sign(z)*item['center'][z[1]]-base

    back = cut == 'face_bottom'
    rough = cut == 'fork_profile'
    pad_level = base if back else deck
    face = 'bottom' if back else 'deck'
    for i, t in enumerate((low, high)):
        k = '-+'[i]+y
        end = c if back else b
        label = 'wall'+str(i)
        line(plan, label, face, 'outer.'+k, (a, t, pad_level), (end, t, pad_level), back)
        if not back and (rough or k == port):
            inner = shape['lugs'][k]['span'][1-i]
            # Where edges coincide on paper the upper rim is visible. A rounded
            # lug contributes an edge-on semicircle, not a line on the deck.
            level = shape['lugs'][k]['tangent']
            cap = ('top.' if level == shape['top'] else 'crown.')+k
            if level == shape['top']:
                line(plan, 'slot'+str(i), cap, 'inner.'+k, (b, inner, level), (c, inner, level), rough)
            else:
                edge(plan, 'slot'+str(i), cap, 'inner.'+k, center=xyz((b+c)/2, inner, level),
                     endpoints=[xyz(r, inner, level) for r in (b, c)], diameter=c-b, sweep=180.)
            line(plan, 'foot'+str(i), cap, 'shoulder.'+k, (b, t, level), (b, inner, level), rough)
            values['wall'+str(i)] = abs(t-inner)
    first = low if back else shape['lugs']['-'+y]['span'][1]
    last = high if back else shape['lugs']['+'+y]['span'][0]
    line(plan, 'end', face, 'end', (c, first, pad_level), (c, last, pad_level), back)
    if top_view:
        edge(plan, 'toe', face, 'toe', rough or back, center=xyz(a, (low+high)/2, pad_level),
             endpoints=[xyz(a, t, pad_level) for t in (low, high)], diameter=high-low, sweep=180.,
             keep_center=True)
        if 'pad' in shape['bores']:
            hole(plan, 'pad', face, _sign(z)*pad_level, not back)

    outside = 'outer.'+port
    t = lug['span'][int(port[0] == '+')]
    line(section, 'base', outside, 'bottom', (a, t, base), (c, t, base))
    line(section, 'deck', outside, 'deck', (a, t, deck), (b, t, deck))
    line(section, 'end', outside, 'end', (c, t, base), (c, t, lug['tangent']))
    if cut == 'round_lug':
        mid = lug['tangent']
        edge(section, 'crown', outside, 'crown.'+port, True, center=xyz((b+c)/2, t, mid),
             endpoints=[xyz(r, t, mid) for r in (b, c)], diameter=c-b, sweep=180., keep_center=True)
        values['crown_height'] = mid-base
    if port in shape['bores']:
        hole(section, port, outside, t, not top_view and cut != 'round_lug')
    proof.update(plate_profile=profile, fork_views=dict(feature=name, entry='F', profile=profile, item=values,
                                                       plan=main, side=side))
    if row.get('highlight'):
        proof['edge_plan'] = [t for t in main if t['mark']]
        require(proof['edge_plan'], '未找到可单独突出的本序加工边')


def measure(item, targets, seen, profile, scale):
    missing = {t['role'] for t in targets}-seen.keys()
    require(not missing, '缺少叉形件实边 '+', '.join(sorted(missing)))
    result = dict(edges_mm=seen)

    def check(label, size, expected):
        require(abs(size-float(expected)*scale) <= 2*EPS*scale+6e-6, f'叉形件 {label} 图上尺寸与模型不符')
        result[label] = round(size/scale, 5)

    def distance(label, line, points, expected):
        for p in points:
            check(label, _distance(seen[line], p), expected)

    plan = 'wall0' in seen
    if plan:
        distance('width', 'wall0', seen['wall1'], item['width'])
        for i in ('0', '1'):
            if 'slot'+i in seen:
                distance('wall'+i, 'wall'+i, seen['slot'+i], item['wall'+i])
                check('lug_length', dist(*seen['slot'+i]), item['lug_length'])
                check('foot'+i, dist(*seen['foot'+i]), item['wall'+i])
        if 'toe' in seen:
            center, *ends = seen['toe']
            for end in ends:
                check('toe_radius', dist(center, end), item['width']/2)
    else:
        distance('deck', 'base', seen['deck'], item['deck'])
        if 'crown' in seen:
            center, *ends = seen['crown']
            for end in ends:
                check('crown_radius', dist(center, end), item['lug_length']/2)
            distance('crown_height', 'base', [center], item['crown_height'])
            distance('crown_to_end', 'end', [center], item['lug_length']/2)
    if 'hole' in seen:
        hole = item['pad' if plan else 'lug']
        center, p = seen['hole']
        check('diameter', 2*dist(center, p), hole['diameter'])
        distance('from_end', 'end', [center], hole['from_end'])
        key = 'from_low_side' if plan else 'from_bottom'
        distance(key, 'wall0' if plan else 'base', [center], hole[key])
    return result
