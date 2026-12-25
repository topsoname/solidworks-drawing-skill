"""Use geometric evidence to choose what a section would actually add.

All offsets are in the part frame. Only convert to drawing directions with
the current document's cameras. Suggestions are not machining approvals.
"""
from collections import Counter, defaultdict
from math import dist, hypot, isfinite, pi

from feature_views import _ok
from half_sections import check_plane

EPS = .0002
XYZ = 'XYZ'


def _principal(u):
    k = max(range(3), key=lambda j: abs(u[j]))
    if abs(abs(u[k])-1.) < 1.e-7 and all(abs(u[j]) < 1.e-7 for j in range(3) if j != k):
        return k


def _station(s, d):
    return sum(p[d] for p in s['origins'])/2.


def _eligible(slot, faces):
    return all(_ok(faces[i], 'location') for i in slot['ends'] + slot['flanks'])


def _runs(slots, faces):
    """Same size is insufficient. Require a common axis line and entry levels.

    Two separated pads need not have the same face ID. A grid is not silently
    flattened. Each collinear row is kept separate and must have a real gap.
    """
    groups = defaultdict(list)
    for s in slots:
        if s['kind'] != 'obround' or not _eligible(s, faces):
            continue
        d = _principal(s['direction'])
        if d is None or d == s['axis']:
            continue
        entries = tuple(i for i, k in enumerate(s['planes']) if k in s['entries'])
        code = s['axis'], d, tuple(s['interval']), s['width'], s['run'], entries
        groups[code].append(s)
    for (_, d, _, w, run, _), same in groups.items():
        n = 3-d-same[0]['axis']
        same.sort(key=lambda s: _station(s, n))
        rows = []
        for slot in same:
            if not rows or _station(slot, n)-_station(rows[-1][0], n) > .00001:
                rows.append([])
            rows[-1].append(slot)
        for line in rows:
            if len(line) < 2:
                continue
            line.sort(key=lambda s: _station(s, d))
            pitch = [round(_station(b,d)-_station(a,d), 6) for a,b in zip(line,line[1:])]
            if min(pitch) > w+run+EPS:
                yield line, d, n, pitch


def _proposals(line, pitch, keys, unique):
    ends = [[keys[i] for i in s['ends']] for s in line]
    if any(unique[k] != 1 for pair in ends for k in pair):
        return []
    s = line[0]
    actions = [dict(kind='slot', ends=ends[0], same_operation=ends[1:], measure=mode, value=value)
               for mode,value in [('width',s['width']), ('overall',round(s['width']+s['run'],6))]]
    actions.extend(dict(kind='slot', ends=a, other=b, measure='pitch', value=p)
                   for a,b,p in zip(ends,ends[1:],pitch))
    return actions


def _outer(face, slot, side):
    """Only a complete, coaxial OUTER half cylinder facing the same way."""
    axis, c = slot['axis'], slot['origins'][0]
    kind, area, b = face['code']
    p = face.get('props') or ()
    if kind != 4002 or face.get('rev') is not False or len(p) != 7:
        return
    if not all(map(isfinite, (*p, *b, area))) or len(b) != 6:
        return
    length = hypot(*p[3:6])
    if (length <= EPS or abs(p[3+axis])/length < 1.-1.e-12 or
            any(abs(p[i]-c[i]) > EPS for i in range(3) if i != axis)):
        return
    a, z, r = b[axis], b[axis+3], p[6]
    if z-a <= EPS or r <= slot['width']/2 + EPS or abs(pi*r*(z-a)-area) > .0005*(1+r+z-a):
        return
    v = slot['direction']
    expected = [c[i] + r*sgn*(1. if sgn*v[i] >= 0 else abs(side[i]))
                for sgn in (-1,1) for i in range(3)]
    expected[axis], expected[axis+3] = a, z
    if dist(expected, b) <= .0018:
        return a, z, r, face['j']


def _hidden_step(slot, faces, keys, planes):
    if slot['kind'] != 'round_end' or not slot['through']:
        return
    n = slot['axis']
    side = faces[slot['flanks'][0]]['props']
    dim = _principal(side)
    if dim is None or n == dim or dim not in planes or n not in planes:
        return
    if abs(planes[dim]-slot['origins'][0][dim]) > EPS:
        return
    rows = sorted(t for f in faces.values() if (t := _outer(f, slot, side)) is not None)
    if len(rows) != 3:
        return
    (lo, a, r1, _), (x, y, r2, _), (b, hi, r3, _) = rows
    if (dist((lo,hi),slot['interval']) > EPS or max(abs(a-x), abs(y-b)) > EPS
            or r2+EPS >= min(r1,r3) or not x+EPS < planes[n] < y-EPS):
        return
    return dict(kind='half', normal=XYZ[n], offset=planes[n],
                divider_normal=XYZ[dim], divider_offset=planes[dim],
                bore=keys[slot['ends'][0]], inside_radius=slot['width']/2,
                outside=[dict(interval=[a,b], radius=r, face=keys[i]) for a,b,r,i in rows],
                evidence='occluded_between_lips', requires_trim_check=True)


def _section(line, n, slots, faces, keys):
    """A cut along several centers can also expose an otherwise hidden step."""
    s = line[0]
    h = s['axis']
    since = _station(s, n)
    left, right = (_station(t, 3-h-n) for t in (s,line[-1]))
    openings = [t for t in slots if t['kind'] == 'round_end' and t['through'] and
                t['axis'] == n and t['interval'][0]+EPS < since < t['interval'][1]-EPS and
                left < t['origins'][0][3-h-n] < right]
    if len(openings) != 1:
        return
    # Test the underside only. The top of a boss above the pads is not
    # evidence of a cavity below them. Look for one inset floor common
    # to the slots and a broader support plane facing the same way.
    vector = openings[0]['direction']
    if _principal(vector) != h or not s['through']:
        return
    ix = int(vector[h] > 0)
    floors = {t['planes'][ix] for t in line}
    if len(floors) != 1:
        return
    floor = floors.pop()
    v = 2*ix-1
    x = 3-h-n
    supports = [f for f in faces.values() if f['code'][0] == 4001 and
                f['props'][h]*v > .999999 and
                v*(f['code'][2][h]-s['interval'][ix]) > EPS and
                f['code'][2][x] < left and f['code'][2][x+3] > right and
                f['code'][2][n] < since < f['code'][2][n+3]]
    if len(supports) != 1:
        return
    return dict(kind='full', normal=XYZ[n], offset=round(since,6), retain_projection=XYZ[h],
                openings=[keys[t['ends'][0]] for t in openings],
                slot_ends=[[keys[j] for j in t['ends']] for t in line],
                floor=keys[floor], support=keys[supports[0]['j']],
                evidence='section_through_slot_row_and_recess', requires_trim_check=True)


def suggestions(faces, slots, keys, *, native=False, symmetry=None):
    """No actions are emitted from other kernels or partial identity maps."""
    ff = faces if isinstance(faces,dict) else {f['j']:f for f in faces}
    hints, sections = [], []
    if not slots:
        return dict(slot_rows=hints, section_candidates=sections)
    counts = Counter(keys.values())
    for row,d,n,pitches in _runs(slots,ff):
        s = row[0]
        hint = dict(axis=XYZ[d], projection=XYZ[s['axis']], count=len(row),
                    width=s['width'], overall=round(s['width']+s['run'],6),
                    pitches=pitches, ends=[[keys[j] for j in t['ends']] for t in row],
                    requires_same_operation=True)
        if native:
            hint['proposed_actions'] = _proposals(row,pitches,keys,counts)
        hints.append(hint)
        candidate = _section(row,n,slots,ff,keys)
        if candidate:
            sections.append(candidate)
    if symmetry is None:
        symmetry = [p for d in range(3)
                    if not (p := check_plane(list(ff.values()),d))['unmatched']]
    planes = {XYZ.index(r['normal']):r['offset'] for r in symmetry}
    for slot in slots:
        half = _hidden_step(slot,ff,keys,planes)
        if half:
            sections.append(half)
    return dict(slot_rows=hints, section_candidates=sections)


def half_options(candidate, cameras):
    """Translate the model plane only when the actual camera axes are known."""
    if candidate['kind'] != 'half':
        return []
    n = XYZ.index(candidate['normal'])
    d = XYZ.index(candidate['divider_normal'])
    out = []
    for k, m in sorted(cameras.items()):
        if k not in tuple('FBLRUD') or _principal(m[2:9:3]) != n:
            continue
        for i, sides in enumerate((('left','right'),('bottom','top'))):
            if _principal(m[i:9:3]) == d:
                out.extend(dict(view=k, side=side) for side in sides)
    return out
