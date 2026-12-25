"""Longitudinal center section of an open straight groove with a circular recess."""
from math import pi

from process_channel import channel
from process_projection import vector


def to_model(basis, p):
    return [sum(x*i for x, i in zip(p, row)) for row in zip(*(vector(d) for d in basis))]


def _boundary(ch):
    """Only this loop bounds the material intersected by the cutting plane."""
    l, r, _, _, t = ch.outside
    x, a, d, h = ch.x, ch.radius, ch.depth, ch.floor
    corners = [(l, d)]
    if h > d:
        corners.extend([(x-a, d), (x-a, h), (x+a, h), (x+a, d)])
    corners.extend([(r, d), (r, t), (l, t)])
    path = [[u, ch.z(w)] for u, w in corners]
    return [dict(ends_mm=[p, q]) for p, q in zip(path, path[1:]+path[:1])]


def _visible(ch, supports):
    """Trace rear edges to their actual supporting walls, clipping at the cut."""
    l, r, _, _, _ = ch.outside
    x, a, d, h = ch.x, ch.radius, ch.depth, ch.floor
    v, b = ch.far.at, ch.far.half_chord
    rows = []

    def add(label, first, last, parent, other, arc=False):
        ends = [[u, ch.z(depth), -y] for u, y, depth in (first, last)]
        rows.append(dict(kind=label, curve='arc' if arc else 'line',
                         ends_mm=[p[:2] for p in ends],
                         model_ends_mm=[to_model(ch.basis, p) for p in ends],
                         supports=sorted((supports[parent], supports[other]))))

    # A straight edge from each open end of the slot reaches the original land.
    for name, end, sign in [('left', l, -1), ('right', r, 1)]:
        side = 'far_'+name if b and h >= d else 'far_wall'
        add('end_'+name, (end, v, d), (end, v, 0), name, side)
        if not b:
            continue
        u = x+sign*b
        wall = 'recess_wall' if h > d else 'far_arc'
        add('land_'+name, (end, v, 0), (u, v, 0), 'far_land', side)
        add('junction_'+name, (u, v, 0), (u, v, min(d, h)), side, wall)
        if h > d:
            # Only the small arc between the diameter and the wall is visible
            # on each side. The gap between these arcs has no floor at depth d.
            add('ledge_'+name, (x+sign*a, ch.y, d), (u, v, d), 'floor_'+name, wall, True)
    if b:
        add('land_rim', (x-b, v, 0), (x+b, v, 0), 'far_land',
            'recess_wall' if h > d else 'far_arc', True)
        if h < d:
            add('floor_chord', (x-b, v, h), (x+b, v, h), 'far_wall', 'far_floor')
        # At equal depth the rear arc projects onto the material boundary.
    else:
        add('land', (l, v, 0), (r, v, 0), 'far_land', 'far_wall')
        add('inside_rim', (x-a, ch.y, d), (x+a, ch.y, d), 'slot_floor', 'recess_wall', True)
    return rows


def _volume(ch, rear):
    l, r, n, f, t = ch.outside
    d, h = ch.depth, ch.floor
    width = f-ch.y if rear else ch.y-n
    side = ch.far if rear else ch.near
    removed = (r-l)*side.offset*d+side.segment*min(d, h)+pi*ch.radius**2*max(h-d, 0)/2
    return (r-l)*width*t-removed


def project(report, setup):
    ch, supports = channel(report, setup)
    l, r, _, _, t = ch.outside
    d, h = ch.depth, ch.floor
    back, front = _volume(ch, True), _volume(ch, False)
    if not ch.far.half_chord:
        overlap = 'inside'
    else:
        overlap = 'deeper' if h > d else ('shallower' if h < d else 'flush')
    return dict(status='review_only', released=False, units='mm', source=ch.source,
                basis=list(ch.basis), section='channel', cut_plane_depth_mm=-ch.y,
                opening_side='top' if ch.sign < 0 else 'bottom',
                opening_mm=ch.opening, channel_depth_mm=round(d, 8),
                width_mm=round(ch.near.offset+ch.far.offset, 8),
                pocket_depth_mm=round(h, 8), pocket_diameter_mm=round(2*ch.radius, 8),
                pocket_relation=overlap, pocket_center_mm=[ch.x, ch.z(h)],
                near_chord_mm=round(2*ch.near.half_chord, 8) if ch.near.arc else None,
                rear_chord_mm=round(2*ch.far.half_chord, 8) if ch.far.arc else None,
                section_area_mm2=round((r-l)*(t-d)-2*ch.radius*max(0, h-d), 8),
                volume_mm3=round(front+back, 8), retained_volume_mm3=round(back, 8),
                section_boundary=_boundary(ch), rear_visible=_visible(ch, supports),
                faces=supports)
