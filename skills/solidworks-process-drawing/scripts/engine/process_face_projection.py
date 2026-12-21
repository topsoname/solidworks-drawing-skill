"""Plane types and unobstructed directions for an orthographic setup."""
from process_chain import fmt, pair, require, sqrt_interval
from process_compare import geometry_signature
from process_facets import dot
from process_material import _det, _fan, _pieces, _surface, _triangles, _trim
from process_projection import vector


def _cast(loop, n, offset, eye, forward, axis):
    """Project only the portion strictly ahead of the target onto its plane."""
    def depth(p):
        return dot(n, p)-offset
    if max(map(depth, loop)) <= 0:
        return
    for tri in _fan(loop):
        if max(map(depth, tri)) <= 0:
            continue
        clip = _trim(tri, depth)
        projected = []
        for p in clip:
            t = depth(p)/forward
            projected.append(tuple(x-d*t for x, d in zip(p, eye)))
        yield from _triangles(projected, axis)


def _screen(name, surfaces, eye):
    (n, offset), axis, area, loop = surfaces[name]
    forward = dot(n, eye)
    require(forward > 0, '观察方向应朝向被查面的外侧')
    target = list(_triangles(loop, axis))
    blockers = {}
    for key, ((outward, _), _, _, contour) in surfaces.items():
        if key == name or dot(outward, eye) <= 0:
            continue
        shadow = list(_cast(contour, n, offset, eye, forward, axis))
        if not shadow:
            continue
        common = sum(sign*_det(*tri) for sign, poly in _pieces(target, shadow)
                     for tri in _fan(poly))
        require(0 <= common <= area, '遮挡面积超出投影边界')
        if common:
            blockers[key] = fmt(common/area)
    return dict(unobstructed=not blockers, blocked_by=blockers)


def _cross(u, v):
    return tuple(u[i]*v[j]-u[j]*v[i] for i, j in ((1, 2), (2, 0), (0, 1)))


def _direction(v):
    scale = max(map(abs, v))
    return [fmt(x/scale) for x in v]

def _coordinate(p, v):
    # Signed distance to a perpendicular line, enclosed before decimal display.
    value = dot(p, v)
    lo, hi = sqrt_interval(value**2 / dot(v, v))
    return pair((-hi, -lo) if value < 0 else (lo, hi))


def _outline(loop, right, up):
    origin = min(loop)
    i = loop.index(origin)
    points = []
    for p in loop[i:]+loop[:i]:
        relative = tuple(x-y for x, y in zip(p, origin))
        points.append(dict(model_mm=list(map(fmt, p)), x_mm=_coordinate(relative, right),
                           y_mm=_coordinate(relative, up)))
    return points


def _face(name, surfaces, axes, observed):
    (n, offset), _, scale, loop = surfaces[name]
    require(all(bool(x) == bool(y) for x, y in zip(n, observed)),
            '轮廓与实面法向对平行关系的判断不一致，需核实读回精度')
    count = sum(bool(v) for v in n)
    kind = {1: 'principal', 2: 'inclined', 3: 'oblique'}[count]
    edge_on, facing, clear = [], {}, {}
    for role, (_, _, view) in axes.items():
        eye = vector(view)
        cos_scale = dot(eye, n)
        if not cos_scale:
            edge_on.append(role)
        elif cos_scale > 0:
            visibility = _screen(name, surfaces, eye)
            area = scale*cos_scale/2
            facing[role] = dict(visibility, projected_area_mm2=fmt(area))
            if visibility['unobstructed']:
                clear[role] = area
    # For an auxiliary direction, preserve the projected paper up direction.
    # A principal face already has a conventional view with its own paper axes.
    if kind == 'principal':
        role, = facing
        r, u, _ = axes[role]
        right, up = vector(r), vector(u)
        canonical = dict(role=role, unobstructed=facing[role]['unobstructed'],
                         blocked_by=facing[role]['blocked_by'])
    else:
        right = _cross(vector(axes['F'][1]), n)
        up = _cross(n, right)
        canonical = dict(_screen(name, surfaces, n), role=None)
    canonical.update(eye_ratio=_direction(n), right_ratio=_direction(right),
                     up_ratio=_direction(up), face_outline=_outline(loop, right, up))
    return dict(kind=kind, normal_ratio=_direction(n), offset_mm=fmt(offset), edge_on=edge_on,
                facing=facing, normal_view=canonical,
                largest_clear_views=[k for k, a in clear.items() if a == max(clear.values())])


def analyze(report, shape, axes):
    """Classify the last solid. Area visibility does not establish tool access."""
    try:
        surfaces = {k: _surface(loop) for k, loop in shape[2].items()}
        observed = {geometry_signature([face]): face['props'] for face in report['faces']}
        faces = {k: _face(k, surfaces, axes, observed[k]) for k in sorted(surfaces)}
        counts = {kind: sum(r['kind'] == kind for r in faces.values())
                  for kind in ('principal', 'inclined', 'oblique')}
        return dict(status='review_only', released=False, counts=counts, faces=faces)
    except ValueError as exc:
        return dict(status='hold', released=False, reason=str(exc))
