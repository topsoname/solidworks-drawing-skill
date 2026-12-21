"""Axial section through the centerline of one straight shaft or hub keyseat."""
from math import asin, cos, dist, pi, sin, sqrt

from process_edge_projection import project_point
from process_keyseat_faces import recognize


def _point(key, pt):
    return list(project_point(pt, key.basis)[:2])


def _material(key, source):
    high = key.outside if key.internal else key.floor
    upper = 'outside' if key.internal else 'floor'
    if key.bore:
        yield _loop(key, source, -key.outside, -key.bore, 'outside', 'bore')
        low = key.floor if key.internal else key.bore
        yield _loop(key, source, low, high, 'floor' if key.internal else 'bore', upper)
    else:
        yield _loop(key, source, -key.outside, high, 'outside', upper)


def _loop(key, source, low, high, first, last):
    a, b = key.span
    p = [key.point(u, v) for u, v in [(a, low), (b, low), (b, high), (a, high)]]
    rows = []
    for i, support in enumerate((first, 'high', last, 'low')):
        ends = [p[i], p[(i+1) % 4]]
        rows.append(dict(ends_mm=[_point(key, q) for q in ends], model_ends_mm=ends,
                         face=source[support]))
    return dict(boundary=rows, area_mm2=round((b-a)*(high-low), 8))


def _rear(key, source):
    # Axial edges of the floor and the cut have one projection. Only include
    # lines beyond the material boundary. Neither theoretical tangent is an edge.
    a, b = key.span
    m, f, q, r = key.mouth, key.floor, key.half, key.bore
    wall = 'bore' if key.internal else 'outside'

    def row(kind, p, t, first, second, arc=None):
        ends = [_point(key, v) for v in (p, t)]
        midpoint, length = (arc if arc else ([(x+y)/2 for x, y in zip(p, t)], dist(p, t)))
        return dict(kind=kind, curve='arc' if arc else 'line',
                    ends_mm=ends, model_ends_mm=[p, t], model_mid_mm=midpoint,
                    length_mm=round(length, 8), projected_mm=round(dist(*ends), 8),
                    supports=sorted((source[first], source[second])))

    yield row('junction', key.point(a, m, -q), key.point(b, m, -q), 'rear', wall)
    for end, u in [('low', a), ('high', b)]:
        yield row(end+'_side', key.point(u, f, -q), key.point(u, m, -q), 'rear', end)
        if r:
            angle = pi-asin(q/r) if key.internal else pi
            mid = key.point(u, -r*cos(angle/2), -r*sin(angle/2))
            finish = key.point(u, m, -q) if key.internal else key.point(u, r)
            yield row(end+'_rim', key.point(u, -r), finish, end, 'bore', (mid, r*angle))


def project(report, setup):
    key, faces = recognize(report, setup)
    a, b = key.span
    boundary = list(_material(key, faces))
    center = key.point((a+b)/2)
    span = key.floor+key.radius
    depth = abs(key.floor-key.radius)
    # The nearest remaining material may be at a slot corner, not on its axis.
    wall = (key.outside-sqrt(key.floor**2+key.half**2) if key.internal else
            key.floor-key.bore if key.bore else None)
    result = dict(status='review_only', released=False, units='mm', source=key.source,
                  basis=list(key.basis), section='keyseat', model_axis=key.axis,
                  direction=key.radial, slot_on='bore' if key.internal else 'shaft',
                  cut_plane_depth_mm=project_point(center, key.basis)[2], center_mm=center,
                  axial_span_mm=list(key.span), width_mm=round(2*key.half, 8),
                  outside_diameter_mm=round(2*key.outside, 8), bore_diameter_mm=round(2*key.bore, 8),
                  axis_to_floor_mm=key.floor, junction_projection_mm=round(key.mouth, 8),
                  tangent_depth_mm=round(depth, 8), side_height_mm=round(abs(key.floor-key.mouth), 8),
                  minimum_wall_mm=None if wall is None else round(wall, 8),
                  material=boundary, section_area_mm2=round(sum(k['area_mm2'] for k in boundary), 8),
                  retained_volume_mm3=round(key.end_area*(b-a)/2, 8),
                  rear_visible=list(_rear(key, faces)), faces=faces)
    result['across_bore_mm' if key.internal else 'across_shaft_mm'] = round(span, 8)
    return result
