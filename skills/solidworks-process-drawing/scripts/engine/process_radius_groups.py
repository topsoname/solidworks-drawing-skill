"""Measure actual turned roots and plan native radius labels on the process sheet.

Use the physical ring count, independent of top/bottom section traces, tool
direction, surface side or the enumeration order. All lengths are in mm.
"""
from math import atan2, dist, isclose, isfinite, pi
from itertools import combinations


def _near(a, b):
    return abs(a-b) <= 0.0001


def _area(a, b):
    return isclose(a, b, rel_tol=0.000002, abs_tol=0.0005)


def _full(box, axis, center, radius):
    return all(_near(box[i], center[i]-radius) and _near(box[i+3], center[i]+radius)
               for i in range(3) if i != axis)


def _ids(faces):
    result = {}
    if isinstance(faces, dict):
        faces = faces.values()
    for f in faces:
        j = f['j']
        if isinstance(j, bool) or not isinstance(j, int) or j < 0 or j in result:
            raise ValueError('one unique face id per model face')
        kind, area, box = f['code']
        if kind not in (4001, 4002, 4005):
            continue
        p = f['props']
        if (not p or len(p) < {4001: 3, 4002: 7, 4005: 8}[kind] or len(box) != 6 or
                not all(isinstance(x, (int, float)) and not isinstance(x, bool) and isfinite(x)
                        for x in [area, *box, *p]) or area <= 0 or any(box[i] > box[i+3] for i in range(3))):
            raise ValueError(f'invalid native face geometry {j}')
        result[j] = f
    return result


def _parallel(p, axis):
    return abs(p[axis+3]) > 0 and all(abs(p[i+3]) <= 1e-7*abs(p[axis+3])
                                      for i in range(3) if i != axis)


def _resolve(f, candidates, axis):
    _, area, box = f['code']
    p = f['props']
    major, radius = p[6:8]
    cx = p[axis]
    if not _parallel(p, axis) or radius <= 0 or major <= radius:
        return None, 'not a coaxial ring'
    lo, hi = box[axis], box[axis+3]
    sign = 1 if _near(lo, cx) else -1 if _near(hi, cx) else 0
    if not sign or not _near(hi-lo, radius):
        return None, 'arc is not a full root quadrant'
    end = cx+sign*radius
    found = []
    for side, name in ((-1, 'external'), (1, 'internal')):
        wall = major+side*radius
        if not _full(box, axis, p, max(major, wall)) or not _area(area, 2*pi*radius*(major*pi/2+side*radius)):
            continue
        cylinders, shoulders = [], []
        for h in candidates:
            kind, a, b = h['code']
            q = h['props']
            left, right = b[axis], b[axis+3]
            if kind == 4002:
                if (not _parallel(q, axis) or not _near(q[6], wall) or
                        not all(_near(q[i], p[i]) for i in range(3) if i != axis) or
                        not _near(right if sign == 1 else left, cx) or not _full(b, axis, p, wall) or
                        right <= left or not _area(a, 2*pi*wall*(right-left)) or
                        h.get('rev') is not (side == 1)):
                    continue
                cylinders.append(h['j'])
            if kind == 4001 and _near(left, end) and _near(right, end) and _near(q[axis], -sign):
                outer = max(b[i+3]-p[i] for i in range(3) if i != axis)
                if outer <= 0 or not _full(b, axis, p, outer):
                    continue
                if side == -1 and outer > major and _area(a, pi*(outer**2-major**2)):
                    shoulders.append(h['j'])
                if side == 1 and _near(outer, major) and a <= pi*outer**2+0.0005:
                    shoulders.append(h['j'])
        if len(shoulders) == len(cylinders) == 1:
            found.append(dict(face=f['j'], cx=cx, major=major, radius=radius, side=name,
                              axis=axis, origin=list(p[:3]), direction=sign, station=end, wall=wall,
                              cylinder=cylinders[0], shoulder=shoulders[0]))
    if len(found) != 1:
        return None, 'verify ring extent, tangent wall and shoulder'
    return found[0], None


def measure(faces, *, axis=0):
    """Identify continuous 360 degree roots from a SOLIDWORKS scan, once per torus."""
    if isinstance(axis, bool) or axis not in (0, 1, 2):
        raise ValueError('coordinate axis required')
    data = _ids(faces)
    roots, checks = [], []
    for f in data.values():
        if f['code'][0] != 4005:
            continue
        root, reason = _resolve(f, data.values(), axis)
        if root is None:
            checks.append(dict(face=f['j'], location=f['props'][:3], reason=reason))
        else:
            roots.append(root)
    roots.sort(key=lambda v: (v['station'], v['major'], v['radius'], v['face']))
    return dict(roots=roots, checkpoints=checks)

def _pt2(point):
    return len(point) == 2 and all(isinstance(n, (int, float)) and not isinstance(n, bool)
                                   and isfinite(n) for n in point)


def _split(rows, pitch):
    """Minimise both separate labels and distance to search on paper.

    The pitch is a layout preference in paper mm. It is not a machining limit.
    Local compact groups win over a single count spanning distant details.
    """
    rows = sorted(rows, key=lambda v: (v['station'], v['major'], v['face']))
    out = []
    while rows:
        start = rows.pop(0)
        group = [start]
        while rows:
            def cost(r):
                return (max(dist(r['point'], g['point']) for g in group),
                        dist(r['point'], start['point']), r['station'], r['major'], r['face'])
            best = min(rows, key=cost)
            if cost(best)[0] > pitch:
                break
            rows.remove(best)
            group.append(best)
        out.append(group)
    return out

def plan(measured, anchors, *, font=3.5, reach=None):
    """Choose a compact, unambiguous representative for each visible group.

    Anchors are true candidate projections (one per ring) with an optional
    ordered tuple describing the tolerances and other text conveyed by the
    callout. Differing machine motions are not part of the label. Candidate
    coordinates are on paper, not model coordinates. Reach is adjustable.
    """
    if isinstance(font, bool) or not isinstance(font, (int, float)) or not isfinite(font) or font <= 0:
        raise ValueError('positive lettering height required')
    pitch = 4.5*font if reach is None else reach
    if isinstance(pitch, bool) or not isinstance(pitch, (float, int)) or not isfinite(pitch) or pitch <= 0:
        raise ValueError('positive reading span required')
    roots = measured['roots']
    checks = list(measured['checkpoints'])
    candidates, buckets, labels = [], {}, []
    if len({v['face'] for v in roots}) != len(roots):
        raise ValueError('duplicate physical ring')
    if set(anchors) - {v['face'] for v in roots}:
        raise ValueError('unknown projected face')
    for v in roots:
        a = anchors.get(v['face'])
        if not a:
            checks.append(dict(face=v['face'], location=v['origin'], reason='missing visible arc'))
            continue
        point = a['point']
        if not _pt2(point) or not isinstance(a['view'], str) or not a['view'].strip():
            raise ValueError('a real view and arc centre are required')
        spec = a.get('requirement', '')
        if not isinstance(spec, str):
            raise ValueError('expected a resolved callout specification')
        row = dict(v, view=a['view'], point=list(point), requirement=spec)
        candidates.append(row)
        buckets.setdefault((a['view'], v['radius'], spec), []).append(row)
    for (view, radius, spec), rows in buckets.items():
        for group in _split(rows, pitch):
            ids = {v['face'] for v in group}
            others = [v for v in candidates if v['view'] == view and v['face'] not in ids]
            def score(r):
                far = max(dist(r['point'], x['point']) for x in group)
                near = min((dist(r['point'], x['point']) for x in others), default=1e9)
                return (max(far-near, 0), far, -near, -r['major'], -r['station'])
            ordered = sorted(group, key=score)
            count = len(group)
            labels.append(dict(radius=radius, count=count, prefix=f'{count}-' if count > 1 else '',
                               view=view, requirement=spec, faces=sorted(ids),
                               representatives=[q['face'] for q in ordered],
                               span=round(max((dist(x['point'], y['point'])
                                               for x,y in combinations(group, 2)), default=0), 5)))
    flattened = [j for a in labels for j in a['faces']]
    if not checks and sorted(flattened) != sorted(v['face'] for v in roots):
        raise ValueError('fillet coverage mismatch')
    return dict(groups=labels, checkpoints=checks, complete=not checks)

def _positive(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and isfinite(x) and x > 0


def _validate_arc(center, radius, quadrant, tip):
    if not (_pt2(center) and _pt2(tip) and _positive(radius) and len(quadrant)==2 and
            all(v in (-1,1) and type(v) is int for v in quadrant)):
        raise ValueError('quarter arc needs a true projection, radius and two direction signs')


def arc_landing(center, radius, quadrant, tip, *, margin=.1, tolerance=.01):
    """Check the actual tip on a projected quarter arc. All coordinates in sheet mm."""
    _validate_arc(center, radius, quadrant, tip)
    if not _positive(margin) or not _positive(tolerance):
        raise ValueError('positive landing margin and measurement tolerance required')
    radial = abs(dist(center,tip)-radius)
    x,y = [(t-c)*sign for t,c,sign in zip(tip,center,quadrant)]
    # A point may lie exactly at radial distance r yet miss the drawing arc.
    angle = atan2(min(x,y),max(x,y))
    room = radius*angle
    reason = ('away_from_circle' if radial >= tolerance else
              'outside_arc' if min(x,y) < 0 else
              'endpoint' if room <= margin else None)
    return dict(ok=reason is None,reason=reason,clearance=round(room,6),
                radial_error=round(radial,6),angular_room=round(angle,7))


def choose_leader(options, *, margin=.1):
    """Compare representative arcs and native shelf positions. No write or approval.

    Each option uses its actual projected bend (from the dimension style) and
    a signed arrow direction. Missing/ambiguous attachment is a separate check.
    Prefer a clear route, then an aligned row with a readable middle-of-arc hit.
    """
    choices, rejected, ids = [], [], set()
    for op in options:
        key, center, elbow = op['key'], op['center'], op['elbow']
        quadrant, radius = op['quadrant'], op['radius']
        _validate_arc(center, radius, quadrant, elbow)
        direction = op['direction']
        if (not isinstance(key,str) or not key or key in ids or type(direction) is not int or
                direction not in (-1,1)):
            raise ValueError('candidate id and native leader direction required')
        ids.add(key)
        flags = [op.get(k,0) for k in ('obstructions','crossings','row_offset')]
        if any(type(i) not in (float,int) or not isfinite(i) or i < 0 for i in flags):
            raise ValueError('invalid leader path evidence')
        length = dist(center,elbow)
        if not isfinite(length) or length <= radius:
            rejected.append(dict(key=key,reason='bend_inside_arc'))
            continue
        tip = [c+direction*(v-c)*radius/length for c,v in zip(center,elbow)]
        check = arc_landing(center,radius,quadrant,tip,margin=margin)
        if flags[0] or not check['ok']:
            rejected.append(dict(key=key,reason='obstruction' if flags[0] else check['reason']))
            continue
        # Within the central half there is no benefit to gaining a fraction
        # more angular clearance at the expense of a long or crossed leader.
        angle = check['angular_room']
        rank = (flags[1], max(pi/8-angle,0), flags[2], dist(tip,elbow), -angle, key)
        choices.append((rank,dict(key=key,tip=tip,clearance=check['clearance'])))
    choices.sort()
    return dict(selected=choices[0][1] if choices else None, alternatives=[r for _,r in choices[1:]],
                rejected=rejected)
