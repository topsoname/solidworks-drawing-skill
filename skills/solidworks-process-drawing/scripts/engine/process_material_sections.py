"""Show where two registered planar bodies differ, including material behind a face.

The height order of planes of *different* bodies can change inside a projection
cell. Subdivide along the actual intersections before integrating each interval.
All values stay rational until formatted. No centroid of an entire concave
region is used as a purported point inside the solid.
"""
from collections import defaultdict
from fractions import Fraction

from process_chain import fmt, pair, require
from process_contact_regions import _boundary
from process_edge_projection import coords, project_point
from process_material import _det, _fan, _height, _integral6, _surface, _trim
from process_ray_sections import _order, _planes
from process_screen import _split
from process_screen import cells as strips


def _delta(planes, a, b):
    return tuple(x-y for x, y in zip(planes[a], planes[b]))


def _extreme(poly, planes, original, gap, sign):
    """Lower end is the larger level. Upper end is the smaller one."""
    if gap is None or planes[original] == planes[gap]:
        yield poly, original
        return
    d = _delta(planes, original, gap)
    for key, side in ((original, sign), (gap, -sign)):
        if any(side*_height(d, p) > 0 for p in poly):
            yield _trim(poly, lambda p: side*_height(d, p)), key


def _excess(poly, planes, solid, other):
    spaces = list(zip([None, *other[1::2]], [*other[::2], None], strict=True))
    for lower, upper in zip(solid[::2], solid[1::2]):
        for floor, ceiling in spaces:
            for part, a in _extreme(poly, planes, lower, floor, 1):
                for piece, b in _extreme(part, planes, upper, ceiling, -1):
                    depth = _delta(planes, b, a)
                    if any(_height(depth, p) > 0 for p in piece):
                        region = _trim(piece, lambda p: _height(depth, p))
                        volume = _integral6(region, depth)/6
                        require(volume > 0, '材料区间的局部体积应大于零')
                        yield (a, b), tuple(region), volume


def _connected(parts):
    """Faces can bound several separate patches. A corner touch cannot join them."""
    if len(parts) == 1:
        yield [parts[0]]
        return
    edges = defaultdict(list)
    for i, (poly, _, _) in enumerate(parts):
        for a, b in zip(poly, poly[1:]+poly[:1]):
            if a != b:
                edges[tuple(sorted((a, b)))].append(i)
    owner, links = {}, defaultdict(set)
    for edge, cuts in _split(edges).items():
        for span in zip(cuts, cuts[1:]):
            for i in edges[edge]:
                if span in owner:
                    j = owner[span]
                    links[i].add(j)
                    links[j].add(i)
                else:
                    owner[span] = i
    unseen = set(range(len(parts)))
    while unseen:
        todo, group = [min(unseen)], []
        while todo:
            i = todo.pop()
            if i in unseen:
                unseen.remove(i)
                group.append(parts[i])
                todo.extend(links[i])
        yield group


def _xyz(uv, z, axis):
    p = [None]*3
    p[(axis+1)%3], p[(axis+2)%3], p[axis] = uv[0], uv[1], z
    return tuple(p)


def _example(group, keys, planes, axis, basis, active):
    # A point strictly inside the largest convex piece remains a valid
    # witness for sloped, perforated, C-shaped and disconnected footprints.
    poly, _, layers = max(group, key=lambda row: (row[1], row[0]))
    uv = tuple(sum(col)/len(poly) for col in zip(*poly))
    z0, z1 = (_height(planes[k], uv) for k in keys)
    require(z0 < z1, '核查点不在有厚度的材料区间内')
    point = _xyz(uv, (z0+z1)/2, axis)
    spans = {}
    for role, order in layers.items():
        levels = [_height(planes[k], uv) for k in order]
        runs = list(zip(levels[::2], levels[1::2]))
        if role == active:
            require(sum(a <= z0 and z1 <= b for a, b in runs) == 1,
                    '读回的实面未包住核查区间')
        else:
            require(all(b <= z0 or a >= z1 for a, b in runs), '核查区间与另一实体重合')
        spans[role+'_mm'] = [pair(run) for run in runs]
    return dict(point_mm=list(map(fmt, point)), uv_mm=list(map(fmt, project_point(point, basis)[:2])),
                interval_mm=pair((z0, z1)), length_mm=fmt(z1-z0), **spans)


def _describe(group, keys, planes, axis, basis, active):
    polygons = [poly for poly, _, _ in group]
    edges = _boundary(polygons)
    lower, upper = keys
    area = sum(_det(*t) for poly in polygons for t in _fan(poly))/2
    depth = _delta(planes, upper, lower)
    values = [_height(depth, p) for poly in polygons for p in poly]
    volume = sum(v for _, v, _ in group)
    require(min(values) >= 0 and min(values)*area <= volume <= max(values)*area,
            '核查区域的厚度范围与体积不一致')
    sides = []
    for role, name in keys:
        f = planes[role, name]
        ends = [tuple(_xyz(q, _height(f, q), axis) for q in line) for line in edges]
        sides.append(dict(model=role, face=name, rim_mm=[coords(segment) for segment in ends]))
    return dict(volume_mm3=fmt(volume), projected_mm2=fmt(area),
                thickness_mm=pair((min(values), max(values))), limits=sides,
                sample=_example(group, keys, planes, axis, basis, active))


def _parts(shapes, axis):
    surfaces = {(role, key): _surface(loop)
                for role, (_, _, loops) in zip(('before','after'), shapes, strict=True)
                for key, loop in loops.items()}
    eye = tuple(Fraction(i == axis) for i in range(3))
    planes, areas, edges = _planes(surfaces, axis, eye)
    pieces = {'before': defaultdict(list), 'after': defaultdict(list)}
    for poly, hits in strips(edges):
        layers = {role: _order(poly, [k for k in hits if k[0] == role], planes, areas)
                  for role in pieces}
        for side, other in (('before','after'), ('after','before')):
            for keys, region, vol in _excess(poly, planes, layers[side], layers[other]):
                pieces[side][keys].append((region, vol, layers))
    return planes, pieces


def sections(shapes, basis, material):
    """Compare actual intervals to the independently integrated whole-solid totals."""
    axis = 'XYZ'.index(basis[2][1])
    result = dict(basis=list(basis), depth_axis='+'+'XYZ'[axis], released=False)
    try:
        require(len(shapes) == 2 and material['status'] == 'review_only', '两件材料对比未完成')
        planes, pieces = _parts(shapes, axis)
        for side, field in (('before','removed'), ('after','added')):
            rows = [_describe(group, keys, planes, axis, basis, side)
                    for keys, parts in sorted(pieces[side].items()) for group in _connected(parts)]
            total = sum(Fraction(g['volume_mm3']) for g in rows)
            require(total == Fraction(material[field+'_mm3']), '分区核查未还原实体差量 '+field)
            result[field] = sorted(rows, key=lambda g: (-Fraction(g['volume_mm3']),
                                                        tuple(map(Fraction, g['sample']['point_mm']))))
        return dict(result, status='review_only')
    except ValueError as exc:
        return dict(status='hold', released=False, reason=str(exc))
