"""Check indexing against the actual projected origin and hole mouths of one view."""
from math import atan2, cos, degrees, dist, radians, sin

from process_chain import require
from process_compare import EPS, geometry_signature
from process_projection import vector


def rim(row, measured, envelope, key, entry):
    from process_edges import edge_plan
    methods = row['control'].get(key, [])
    edges = edge_plan(dict(row, control={key: methods}), measured, {key: entry}, envelope)
    selected = [e for e in edges if e['role'] in ('outside', 'mouth', 'counterbore')]
    require(len(selected) == 1, f'{key} 孔口或定心外圆不唯一')
    return selected[0]


def index_edges(row, measured, directions, envelope):
    """Choose the actual datum and the entry rim for each indexed feature."""
    requested = {}
    for group in row['groups']:
        spec = group.get('indexing')
        if not spec:
            continue
        axis = spec['axis']
        origin = row['outgoing'][axis]
        require(origin['kind'] == 'shaft' or
                (origin['end'] == 'through' and 'counterbore' not in origin),
                '分度投影需可见的定心外圆或单层直通定心孔')
        entry = spec['entry']
        for key in [axis, *group['members']]:
            if (entry, key) in requested:
                continue
            require(key == axis or directions.get(key) == entry, '分度孔口未正确对应进刀端')
            requested[entry, key] = rim(row, measured, envelope, key, entry)
    return list(requested.values())


def capture(targets, shape, adjacent, matrix, project, found, *, spatial=False):
    from process_edges import matches
    if not shape or shape[1] != 'c':
        return
    for rim in targets:
        if not matches(rim, shape, adjacent):
            continue
        entry, name = rim['entry'], rim['feature']
        center = shape[2:4]
        reference = project([x/1000 for x in rim['center']])[:2]
        require(dist(center, reference) <= EPS*matrix[12]+2e-6, f'{name} 圆心投影与实体不一致')
        item = dict(feature=name, xy_mm=center, faces=geometry_signature(adjacent))
        if spatial:
            item['model_center'] = shape[9]
        key = (entry, name)
        require(key not in found or found[key] == item, f'{name} 圆边对应多个投影')
        found[key] = item


def on_paper(proof, roles, matrices, found):
    results = []
    for group in proof['groups']:
        spec = group.get('indexing')
        if not spec:
            continue
        entry, axis = spec['entry'], spec['axis']
        require((entry, axis) in found, '缺少分度轴心的原生圆边')
        origin = found[entry, axis]
        role = roles[group['members'][0]]
        matrix = matrices[role]
        zero = vector(spec['zero'])
        zx, zy = (sum(zero[i]*matrix[i*3+j] for i in range(3)) for j in (0, 1))
        require(abs(zx*zx+zy*zy-1) < 1e-7, '角向零位不在本投影平面内')
        start = degrees(atan2(zy, zx)) % 360
        sign = 1 if spec['sense'] == 'ccw' else -1
        order = []
        for station in spec['stations']:
            name = station['feature']
            require(roles[name] == role and (entry, name) in found,
                    f'{name} 缺少同视图内的实测孔口')
            circle = found[entry, name]
            x, y = (b-a for a, b in zip(origin['xy_mm'], circle['xy_mm']))
            radius = station['diameter']*matrix[12]/2
            angle = (start + sign*station['actual_deg']) % 360
            expected = radius*cos(radians(angle)), radius*sin(radians(angle))
            require(dist((x, y), expected) <= 2*EPS*matrix[12]+4e-6,
                    f'{name} 纸面分度相对零位或定心轴发生变化')
            order.append(dict(circle, paper_deg=round(degrees(atan2(y, x)), 5) % 360))
        results.append(dict(view=role, origin=origin, zero_deg=round(start, 5) % 360,
                            sense=spec['sense'], stations=order))
    return results
