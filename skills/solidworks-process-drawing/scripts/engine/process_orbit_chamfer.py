"""Independent limits for a conical tool orbiting over a straight round bore."""
from process_chain import bounds, fields, fmt, interval_add, interval_sub, number, pair, require
from process_point import point_height_lower, point_height_upper


def _setback(radial, angle):
    """Axial distance up a cone. The half angle is measured from its axis."""
    if angle[0] == angle[1] == 90:
        return radial
    return (point_height_lower(radial[0], angle[1]),
            point_height_upper(radial[1], angle[0]))


def _geometry(depth, basis, angle, flat, contact):
    # With a theoretical datum the radius at the work face and the
    # intersection with the bore wall are independent of the tip flat.
    # Converting to physical depth and then adding the flat would combine
    # two different tools. Work in the indicated datum throughout.
    growth = _setback(depth, (180-angle[1], 180-angle[0]))
    actual = depth
    if basis == 'apex':
        actual = interval_sub(depth, _setback(flat, angle))
    else:
        growth = interval_add(flat, growth)
    axial = None
    if contact[0] > flat[1]:
        delta = contact if basis == 'apex' else interval_sub(contact, flat)
        axial = interval_sub(depth, _setback(delta, angle))
    return growth, actual, axial


def orbit_chamfer(spec):
    fields(spec, ('method', 'units', 'bore_diameter_mm', 'tool', 'target',
                  'orbit_radius_mm', 'max_center_error_mm', 'depth_basis',
                  'depth_mm', 'clear_depth_mm', 'approach_radius_mm'))
    require(spec['method'] == 'orbit_chamfer' and spec['units'] == 'mm',
            '圆孔绕铣倒角用毫米核对')
    tool, goal = spec['tool'], spec['target']
    fields(tool, ('included_angle_deg', 'flat_diameter_mm', 'major_diameter_mm',
                  'documented_band_mm'))
    fields(goal, ('angle_to_axis_deg', 'basis', 'size_mm'))
    included = bounds(tool['included_angle_deg'], True)
    angle = bounds(goal['angle_to_axis_deg'], True)
    require(included[1] < 180 and angle[1] < 90, '检查刀具顶角和倒角相对孔轴的夹角')
    basis, control = spec['depth_basis'], goal['basis']
    require(basis in ('flat', 'apex'), '说明刀端按实际端面还是理论尖点测量')
    require(control in ('radial', 'axial'), '指定径向宽度或轴向深度')
    size = bounds(goal['size_mm'], True)
    minor = bounds(tool['flat_diameter_mm'])
    major = bounds(tool['major_diameter_mm'], True)
    band = bounds(tool['documented_band_mm'])
    require(0 <= minor[0] and minor[1] <= band[0] < band[1] <= major[0],
            '有依据的工作直径段必须在实际锥面内')
    bore = tuple(d/2 for d in bounds(spec['bore_diameter_mm'], True))
    flat = tuple(d/2 for d in minor)
    depth = bounds(spec['depth_mm'], True)
    space = bounds(spec['clear_depth_mm'], True)
    orbit = bounds(spec['orbit_radius_mm'], True)
    approach = bounds(spec['approach_radius_mm'])
    error = number(spec['max_center_error_mm'])
    require(0 <= error < orbit[0] and 0 <= approach[0] and approach[1] <= orbit[0],
            '绕铣半径须大于中心偏移，接近点须在轨迹以内')
    # Along the line of centres the outside envelope is closest and
    # farthest from the bore. These two rays also bound engagement on
    # the conical flank over a complete revolution.
    reach = orbit[0]-error, orbit[1]+error
    contact = interval_sub(bore, reach)
    upper, actual, axial = _geometry(depth, basis, included, flat, contact)
    radial = interval_sub(upper, contact)
    entry_gap = bore[0]-approach[1]-error-upper[1]
    bottom_gap = space[0]-actual[1]
    issues = []
    if included[0] < 2*angle[0] or included[1] > 2*angle[1]:
        issues.append('angle')
    cut = actual[0] > 0 and radial[0] > 0 and (axial is None or axial[0] > 0)
    if not cut:
        issues.append('incomplete')
    if axial is None:
        issues.append('flat_at_wall')
    on_cone = 2*upper[1] <= major[0]
    if not on_cone:
        issues.append('beyond_cone')
    if on_cone and entry_gap <= 0:
        issues.append('approach')
    if bottom_gap <= 0:
        issues.append('bottom')
    geometry = None
    if cut and on_cone and axial is not None:
        band_used = 2*contact[0], 2*upper[1]
        if band_used[0] < band[0] or band_used[1] > band[1]:
            issues.append('band_unverified')
        selected = axial if control == 'axial' else radial
        if selected[0] < size[0] or selected[1] > size[1]:
            issues.append('size')
        geometry = dict(radial_mm=pair(radial), axial_mm=pair(axial),
                        used_diameters_mm=pair(band_used),
                        mouth_diameter_mm=pair(2*z for z in interval_add(orbit, upper)))
    return dict(method='orbit_chamfer', units='mm', scope='round_bore_cone_only',
                depth_basis=basis, control_basis=control, physical_depth_mm=pair(actual),
                ideal_face_tool_diameter_mm=pair(2*z for z in upper),
                approach_gap_mm=fmt(entry_gap) if on_cone else None,
                bottom_gap_mm=fmt(bottom_gap),
                geometry=geometry, issues=issues, feasible=not issues,
                status='hold' if issues else 'review_only',
                applied=False, approved=False, released=False)
