"""Read hole centres, matched convex arcs and open cutouts from real angle-section edges."""
from math import dist

from process_chain import require
from process_compare import AXES, EPS, geometry_signature
from process_panel_view import _distance
from process_projection import frames


def profile_role(width_axis, basis):
    return next(k for k in ('F', 'R', 'U') if basis[k][2][1] == width_axis)


def bind(proof, row, shape, patches):
    name, = row['control']
    spec = row['outgoing'][name]
    blank, = [v for v in row['incoming'].values() if v['kind'] == 'angle']
    z, x = spec['axis'], shape['width_axis']
    y, = shape['legs'].keys()-{z}
    leg = shape['legs'][z]
    surface = 'inner' if spec['normal'] == leg['normal'] else 'outer'
    face = z+'.'+surface
    basis = frames(row['fixture'].get('setup_view'))
    entry = next(k for k, v in basis.items() if v[2] == spec['normal'])
    profile = profile_role(x, basis)
    side_index = int(basis[profile][2][0] == '+')
    plan, side = [], []

    def edge(items, label, first, second, mark=False, **geometry):
        sig = geometry_signature([patches[first], patches[second]])
        items.append(dict(feature=name, role=label, panel_faces=sig, entry=spec['normal'],
                          in_profile=items is side, mark=bool(mark and row.get('highlight')), **geometry))

    def line(items, label, first, second):
        a, b = (patches[v]['code'][2] for v in (first, second))
        lo = [max(u, v) for u, v in zip(a[:3], b[:3])]
        hi = [min(u, v) for u, v in zip(a[3:], b[3:])]
        require(all(q >= p-EPS for p, q in zip(lo, hi))
                and sum(q-p > EPS for p, q in zip(lo, hi)) == 1, '相邻平面没有唯一交线')
        edge(items, label, first, second, segment=[lo, hi])

    for i in (0, 1):
        line(plan, 'side'+str(i), face, x+'.side'+str(i))
        if z+'.tip'+str(i) in patches:
            line(plan, 'tip'+str(i), face, z+'.tip'+str(i))
    for surface_name in ('inner', 'outer'):
        line(side, surface_name, z+'.'+surface_name, x+'.side'+str(side_index))

    item = dict(proof['outgoing'][name])
    if 'root_radius' in shape:
        # Require the actual root arc on the end profile. The projected sharp
        # intersection of the two flats does not belong to the solid.
        root = patches['root']['props'][:3]
        root[AXES.index(x)] = proof['geometry']['after']['envelope'][x][side_index]
        p, q = root[:], root[:]
        p[AXES.index(z)] = leg['inner']
        q[AXES.index(y)] = shape['legs'][y]['inner']
        line(side, 'other_inner', y+'.inner', x+'.side'+str(side_index))
        edge(side, 'root', x+'.side'+str(side_index), 'root', center=root,
             diameter=2*shape['root_radius'], sweep=90., endpoints=[p, q], keep_center=True)
        item['inner_view'] = surface == 'inner'
    key = z+'.'+item['kind']
    if 'across' in item:
        item['reference_side'] = blank['sides'].index(item['across']['from'])
    if 'along' in item:
        start = item['along']['from']
        item['reference_end'] = 'tip0' if start == blank['legs'][z]['tip'] else 'base'
        if item['reference_end'] == 'base':
            base = 'inner' if start == blank['legs'][y]['inner'] else 'outer'
            use_tip = surface == 'inner' or (base == 'inner' and 'root_radius' in shape)
            opposite = y+'.tip0' if use_tip else z+'.'+base
            line(plan, 'base', y+'.'+base, opposite)
    radius = item['radius']
    for i in range(2 if item['kind'] == 'corners' else 1):
        patch = key+str(i) if item['kind'] == 'corners' else key
        center = list(patches[patch]['props'][:3])
        center[AXES.index(z)] = leg[surface]
        sweep = {'bore': 360., 'corners': 90., 'notch': 180.}[item['kind']]
        points = []
        if sweep < 360:
            bounds = patches[patch]['code'][2]
            u, v = AXES.index(x), AXES.index(y)
            if sweep == 180:
                for sign in (-1, 1):
                    point = center[:]
                    point[u] += sign*radius
                    points.append(point)
            else:
                p, q = center[:], center[:]
                p[u] = bounds[u+3*i]
                q[v] = bounds[v+3*shape['legs'][y]['high']]
                points = [p, q]
        edge(plan, 'cut'+str(i), face, patch, True, center=center, endpoints=points,
             diameter=2*radius, sweep=sweep, keep_center=True)
    proof.update(plate_profile=profile, angle_views=dict(feature=name, entry=entry, profile=profile, item=item,
                                                        plan=plan, side=side))
    if row.get('highlight'):
        proof['edge_plan'] = [t for t in plan if t['mark']]


def measure(item, targets, seen, profile, scale):
    missing = {t['role'] for t in targets}-seen.keys()
    require(not missing, '缺少角形料的投影实边 '+', '.join(sorted(missing)))

    def check(size, expected):
        require(abs(size-float(expected)*scale) <= 2*EPS*scale+6e-6, '角形料图上量取值与模型不符')
        return round(size/scale, 5)

    def spacing(line, other, expected):
        values = [check(_distance(seen[line], p), expected) for p in seen[other]]
        return values[0]

    if profile:
        report = dict(thickness=spacing('inner', 'outer', item['thickness']), edges_mm=seen)
        if 'root_radius' in item:
            center, p, q = seen['root']
            for line, contact in [('inner', p), ('other_inner', q)]:
                check(min(dist(endpoint, contact) for endpoint in seen[line]), 0)
                check(dist(contact, center), item['root_radius'])
                report['root_radius'] = check(_distance(seen[line], center), item['root_radius'])
        return report
    report = dict(width=spacing('side0', 'side1', item['width']), edges_mm=seen)
    c = seen['cut0'][0]
    if 'across' in item:
        basis = 'side'+str(item['reference_side'])
        report['across'] = check(_distance(seen[basis], c), item['across']['size'])
    if 'along' in item:
        report['along'] = check(_distance(seen[item['reference_end']], c), item['along']['size'])
    kind = item['kind']
    if item.get('inner_view'):
        # At either cut end the straight side starts at the root tangent.
        ends = [max(_distance(seen['tip0'], q) for q in seen['side'+str(i)]) for i in (0, 1)]
        offset = _distance(seen['tip0'], c) if kind == 'bore' else 0
        for limit in ends:
            report['root_clearance_mm'] = check(limit-offset-item['radius']*scale,
                                                item['root_clearance_mm'])
    if kind == 'bore':
        report['diameter'] = check(2*dist(*seen['cut0']), item['diameter'])
    else:
        r = item['radius']
        for i in range(2 if kind == 'corners' else 1):
            center, start, stop = seen['cut'+str(i)]
            report['radius'] = check(dist(center, start), r)
            check(dist(center, stop), r)
            if kind == 'corners':
                check(_distance(seen['side'+str(i)], center), r)
                check(_distance(seen['tip0'], center), r)
            else:
                check(dist(start, stop), 2*r)
                check(_distance(seen['tip0'], center), 0)
                report['remaining_mm'] = [check(dist(*seen['tip'+str(j)]), width)
                                          for j, width in enumerate(item['remaining_mm'])]
    return report
