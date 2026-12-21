"""Read-only half-section geometry for one annular, coaxial workpiece."""
from process_chain import fmt, require
from process_edge_projection import project_point
from process_meridian import meridian
from process_projection import frames


def _path(data, side):
    """Return meridian faces and the actual crosswise changes on this side."""
    walls = data['walls'][side]
    steps = data['steps']
    path = [walls[0]]
    rims, smooth = [], []
    for left, right in zip(walls, walls[1:]):
        a, b = left.b, right.a
        if a != b:
            plane = steps[side, a[0]]
            path.append(plane)
            rims.append([a, b])
        elif left.center or right.center:
            smooth.append(a)
        else:
            def slope(edge):
                return (edge.b[1]-edge.a[1])/(edge.b[0]-edge.a[0])
            if slope(left) == slope(right):
                smooth.append(a)
            else:
                rims.append([a])
        path.append(right)
    return path, rims, smooth


def project(report, setup, cut_side):
    data = meridian(report)
    basis = frames(setup)['F']
    axis, origin = data['axis'], data['origin']
    require(basis[2][1] != axis, '端视不能用于轴向半剖，请指定能显示回转轴的主视方向')
    k = int(basis[1][1] == axis)
    choices = ('left', 'right') if k else ('bottom', 'top')
    require(cut_side in choices, '剖开侧须在轴线的垂直方向，选用 '+' 或 '.join(choices))
    axial = 1 if basis[k][0] == '+' else -1
    radial = 1 if cut_side == choices[1] else -1
    center = project_point(origin, basis)

    def point(p, cut=True):
        z, r = p
        xy = list(center[:2])
        xy[k] = axial*z
        xy[1-k] += (radial if cut else -radial)*r
        return list(map(fmt, xy))

    def curve(e, reverse=False, cut=True):
        ends = (e.b, e.a) if reverse else (e.a, e.b)
        record = dict(face=e.face, kind='line', ends_mm=[point(p, cut) for p in ends])
        if e.center:
            record.update(kind='quarter_arc', center_mm=point(e.center, cut),
                          radius_mm=fmt(e.b[0]-e.a[0]))
        return record

    def rim(p):
        return dict(station_mm=fmt(p[0]), radius_mm=fmt(p[1]), faces=list(data['joints'][p]))

    def across(points, cut):
        # Inside a shoulder the rear contour is only visible through the smaller
        # opening. The remaining radial step belongs to the cut material itself.
        z, r = min(points) if cut else max(points)
        return dict(ends_mm=[point((z, 0)), point((z, r), cut)], rims=[rim(p) for p in sorted(points)])

    outer, outside, tangent_outer = _path(data, 'outer')
    inner, inside, tangent_inner = _path(data, 'inner')
    low, high = data['ends']
    boundary = [curve(low)]
    for side, edges, reverse in [('outer', outer, False), ('inner', inner[::-1], True)]:
        for edge in edges:
            if edge.a[0] != edge.b[0]:
                backward = reverse
            else:
                backward = boundary[-1]['ends_mm'][1] != point(edge.a)
            boundary.append(curve(edge, backward))
        if side == 'outer':
            boundary.append(curve(high, True))
    require(all(a['ends_mm'][1] == b['ends_mm'][0] for a, b in zip(boundary, boundary[1:]+boundary[:1])),
            '剖面材料边界不连续')
    start, stop = low.a[0], high.a[0]
    divider = dict(kind='symmetry_axis', line_style='thin_chain', is_material_edge=False,
                   ends_mm=[point((start, 0)), point((stop, 0))])
    exterior = [curve(e, cut=False) for e in outer if e.a[0] != e.b[0]]
    outer_rims = [across(points, False) for points in [[low.b], *outside, [high.b]]]
    visible = [across(points, True) for points in [[low.a], *inside, [high.a]]]
    return dict(status='review_only', released=False, units='mm', source=data['source'],
                basis=list(basis), cut_side=cut_side, model_axis=axis,
                axis_point_mm=list(map(fmt, origin)), cut_plane_depth_mm=fmt(center[2]),
                divider=divider, section_boundary=boundary, rear_visible=visible,
                exterior=exterior, outer_rims=outer_rims,
                smooth_joints=[rim(p) for p in sorted(tangent_inner+tangent_outer)],
                **{key: data[key] for key in ('volume_mm3', 'section_area_mm2', 'surface_area_mm2')})
