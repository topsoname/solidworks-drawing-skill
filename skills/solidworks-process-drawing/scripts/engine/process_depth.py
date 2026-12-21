"""Select and re-read the actual edge ending a full-diameter axial cut."""
from math import dist

from process_chain import require
from process_compare import AXES, EPS, _axis, _cylinder, geometry_signature


def choose(measured, entries, axes, available, hints):
    """Axially opposite sight lines have the same lateral separation."""
    targets = {}
    for name, hint in hints.items():
        wall = measured[name]
        form = next((k for k in ('flat_bottom', 'drill_point', 'counterbore') if k in wall), None)
        require(form and name in entries, f'{name} 未对应本序可核实的深度')
        profile = wall[form]
        axis = wall['axis']
        entry = profile['entry']
        require(axes[entries[name]][2] == entry and entry[1] == axis, '深度检查的入口方向错误')
        candidates = [k for k in 'FRULDB' if k in available and axes[k][2][1] == hint['preferred'][1]]
        require(candidates, f'{name} 缺少可表达深度的投影')
        key = candidates[0]
        normal = axes[key][2]
        require(axis != normal[1], '不能从孔口端面量取孔深')
        stop = list(wall['center'])
        i = AXES.index(axis)
        stop.insert(i, profile['station'])
        start = list(stop)
        start[i] += (1 if entry[0] == '+' else -1)*profile['depth']
        separation = hint['projections']['+'+normal[1]]
        targets[name] = dict(view=key, sight=normal, entry=entry, form=form,
                             start=start, stop=stop, depth=profile['depth'],
                             diameter=profile.get('diameter', wall['diameter']),
                             needs_review=hint['needs_review'], **separation)
    return targets


def compact(entries, targets, measured):
    """A single clear side projection plus the entrance covers a simple plate drill."""
    if not targets or set(entries) != set(targets) or len(set(entries.values())) != 1:
        return False
    if any(t['needs_review'] for t in targets.values()):
        return False
    if any('axis_to_floor' in row or 'diameter' in row and 'entry_evidence' not in row
           for row in measured.values()):
        return False
    used = {'F', *entries.values(), *(t['view'] for t in targets.values())}
    return len(used) == 2 and 'B' not in used


def matches(target, circle, adjacent):
    """Side projection of a circular edge joining the wall to a planar floor or tip."""
    if (not circle or circle[1] != 'c' or len(adjacent) != 2
            or dist(circle[9], target['stop']) > EPS
            or abs(circle[4]-target['diameter']) > EPS or abs(circle[5]-360) > .002):
        return False
    axis = target['entry'][1]
    i = AXES.index(axis)
    high = int(target['entry'][0] == '+')
    stop = target['stop']
    center = [n for k, n in enumerate(stop) if k != i]
    for a, b in (adjacent, adjacent[::-1]):
        kind, area, box = a['code']
        if kind != 4002:
            continue
        wall = _cylinder(a, box, area)
        if (not wall or not wall['complete'] or wall['side'] != 'inner' or wall['axis'] != axis
                or dist(center, wall['center']) > EPS
                or abs(target['diameter']-wall['diameter']) > EPS
                or abs(target['start'][i]-wall['span'][high]) > EPS
                or abs(stop[i]-wall['span'][1-high]) > EPS):
            continue
        kind, _, box = b['code']
        props = b.get('props')
        if target['form'] == 'drill_point':
            return (kind == 4003 and b.get('rev') is True and _axis(props[3:6]) == i
                    and props[i+3]*(1-2*high) > 0 and dist(props[:3], stop) <= EPS
                    and abs(2*props[6]-target['diameter']) <= EPS)
        return (kind == 4001 and props[i]*(2*high-1) > 0 and _axis(props) == i
                and abs(box[i]-stop[i]) <= EPS and abs(box[i+3]-stop[i]) <= EPS)
    return False


def record(key, targets, circle, adjacent, matrix, project, found):
    """Verify the measured depth between projected centers. Never bind to a drill apex."""
    if not circle or circle[1] != 'c':
        return
    hits = [(k, t) for k, t in targets.items() if t['view'] == key and matches(t, circle, adjacent)]
    if not hits:
        return
    require(len(hits) == 1, '同一条孔深边对应多个工序要素')
    name, target = hits[0]
    start = project([v/1000 for v in target['start']])[:2]
    stop = circle[2:4]
    expected = project([v/1000 for v in target['stop']])[:2]
    scale = matrix[12]
    require(scale > 0 and dist(stop, expected) <= EPS*scale + 2e-6,
            f'{name} 的终止圆边没有投影到实测位置')
    length = dist(start, stop)
    require(abs(length-target['depth']*scale) <= EPS*scale + 2e-6,
            f'{name} 的孔深投影与有效孔壁不符')
    item = dict(feature=name, view=key, form=target['form'], faces=geometry_signature(adjacent),
                start_mm=start, stop_mm=stop, paper_span_mm=round(length, 6),
                depth_mm=target['depth'], needs_review=target['needs_review'])
    require(name not in found or found[name] == item, f'{name} 的孔深终止边不唯一')
    found[name] = item
