"""Can opposed blades contact the bottom diameter of an external groove?

Coaxial cylinders, square shoulders and tangent root quadrants only.
Upper envelopes include both aligned blades. All dimensions are in mm.
"""
from process_chain import bounds, fields, fmt, number, pair, require, sqrt_interval


def _profile(probe):
    fields(probe, ('range', 'bands'))
    span = bounds(probe['range'])
    require(span[0] >= 0, '量程下限不能为负')
    entries = probe['bands']
    require(isinstance(entries, list) and entries, '需从测量面向外逐段给测头外形')
    start = thick = number(0)
    bands = []
    for item in entries:
        fields(item, ('reach', 'max_thickness'))
        stop, t = number(item['reach']), number(item['max_thickness'])
        require(stop > start and t >= thick and t > 0, '伸出长度须逐段递增，包络厚度须为正且不减')
        bands.append((start, stop, t))
        start, thick = stop, t
    return span, bands


def _land(side, diameter):
    fields(side, ('diameter', 'root_radius'))
    d = bounds(side['diameter'], True)
    r = bounds(side['root_radius'])
    depth = (d[0]-diameter[1])/2, (d[1]-diameter[0])/2
    require(depth[0] > 0 and 0 <= r[0] <= r[1] <= depth[0], '槽深须为正且容得下槽根圆角')
    return depth, r


def root_clearance(space, z, radius, margin):
    """Axial clearance at height z above an ideal tangent groove floor."""
    # At radial height z the root occupies r - sqrt(2rz - z^2) axially.
    # Occupancy increases with r, decreases with z, and vanishes at z=r.
    # Test the irrational gap by squaring only after checking the sign.
    if z >= radius:
        return space, space > 0 and space >= margin
    base = space-radius
    squared = z*(2*radius-z)
    lower = base+sqrt_interval(squared)[0]
    need = margin-base
    ok = need < 0 or squared > need*need or (margin > 0 and squared == need*need)
    return lower, ok


def _side(land, room, bands, gap, radial):
    depth, radius = land
    rows = []
    for i, (z, _, t) in enumerate(bands, 1):
        setback = z-depth[1]
        # A thick section may clear either radially above the shoulder
        # or axially beside it. A small positive setback alone may not suffice.
        if setback > 0 and setback >= radial:
            break
        # This band is closest to the root at final contact, at its
        # innermost edge. A step exactly at the shoulder must also clear.
        lower, ok = root_clearance(room-t/2, z, radius[1], gap)
        rows.append(dict(band=i, start=fmt(z), max_thickness=fmt(t),
                         above_shoulder=fmt(setback), gap_lower=fmt(lower), clear=ok))
    reach = bands[-1][1]-depth[1]
    return dict(depth=pair(depth), root_radius=pair(radius), bands=rows,
                reach_margin=fmt(reach), reach_ok=reach > 0 and reach >= radial)


def groove_probe(spec):
    fields(spec, ('method', 'units', 'width', 'diameter', 'left', 'right', 'probe',
                  'center_shift', 'side_gap', 'radial_gap'))
    require(spec['method'] == 'groove_probe' and spec['units'] == 'mm', '外圆槽底径测量需 mm')
    width, diameter = bounds(spec['width'], True), bounds(spec['diameter'], True)
    left, right = (_land(spec[s], diameter) for s in ('left', 'right'))
    shift = bounds(spec['center_shift'])
    gap, radial = number(spec['side_gap']), number(spec['radial_gap'])
    require(min(gap, radial) >= 0, '测头所需净距不能为负')
    span, bands = _profile(spec['probe'])
    flat = width[0]-left[1][1]-right[1][1], width[1]-left[1][0]-right[1][0]
    result = dict(method='groove_probe', units='mm', scope='ideal_coaxial_od_contact',
                  status='hold', feasible=False, released=False, approved=False,
                  width=pair(width), diameter=pair(diameter), flat_width=pair(flat),
                  center_shift=pair(shift), side_gap=fmt(gap), radial_gap=fmt(radial),
                  reach=fmt(bands[-1][1]), probe_range=pair(span))
    issues = []
    if not span[0] <= diameter[0] <= diameter[1] <= span[1]:
        issues.append('量程未覆盖槽底直径范围')
    if flat[0] <= 0:
        issues.append('槽根圆角间不能保证有直段接触面')
    for name, face, room, label in (('left', left, width[0]/2+shift[0], '左'),
                                    ('right', right, width[0]/2-shift[1], '右')):
        info = _side(face, room, bands, gap, radial)
        result[name] = info
        if not info['reach_ok']:
            issues.append(f'{label}侧测头有效伸出不足')
        for row in info['bands']:
            if not row['clear']:
                issues.append(f"{label}侧第 {row['band']} 段不能保证避开槽壁或槽根")
    if issues:
        return dict(result, reason='。'.join(issues))
    return dict(result, status='review_only', feasible=True)
