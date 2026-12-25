"""Select and re-read the actual edge ending a full-diameter axial cut."""
from math import dist

from process_chain import require
from process_compare import AXES, EPS, _axis, _cylinder, geometry_signature


_FORMS = ('flat_bottom', 'drill_point', 'counterbore')


def _stop(wall):
    # The measured circle is at the end of the cylindrical wall, never at the apex.
    form = next((k for k in _FORMS if k in wall), None)
    return form, wall.get(form, {}).get('station'), wall.get('counterbore', wall)['diameter']


def _covered(spans):
    """Union of clipped line segments. Two peers can obscure the same part."""
    total = 0.
    end = float('-inf')
    for a, b in sorted(spans):
        total += max(0., b-max(end, a))
        end = max(end, b)
    return round(total, 6)


def _projection(wall, peers, index):
    # Looking down one radial axis leaves the other coordinate on the sheet.
    _, station, width = _stop(wall)
    mid = wall['center'][index]
    gaps, crossings, spans, clearances = {}, {}, [], []
    foreground = {'+': [], '-': []}
    for name, peer in sorted(peers.items()):
        x = peer['center'][index]
        form, other, diameter = _stop(peer)
        gaps[name] = round(abs(mid-x)-(width+diameter)/2, 6)
        if gaps[name] > EPS or station is None or other is None:
            continue
        # A circular edge projects across the whole diameter, even on a shoulder.
        left = max(mid-width/2, x-diameter/2)
        right = min(mid+width/2, x+diameter/2)
        separation = round(abs(station-other), 6)
        if separation <= EPS:
            length = round(max(0., right-left), 6)
            crossings[name] = dict(form=form, station=other, shared_mm=length)
            if length:
                spans.append((left, right))
                # Disjoint parallel bores can coincide on paper. Only a nearer
                # one can take precedence over this edge in the native display.
                offset = peer['center'][1-index]-wall['center'][1-index]
                for sign, sense in (('+', 1), ('-', -1)):
                    if sense*offset >= -EPS:
                        foreground[sign].append((left, right))
        elif right > left:
            clearances.append(separation)
    result = dict(overlap=[k for k, g in gaps.items() if g <= EPS],
                  min_gap=min(gaps.values(), default=None))
    if crossings or clearances:
        result.update(stop_station=station, coincident_stops=crossings,
                      covered_mm=_covered(spans), axial_gap=min(clearances, default=None))
    if spans and result['covered_mm'] >= width-EPS:
        blocked = {sign: _covered(items) for sign, items in foreground.items()}
        result['nearer_mm'] = blocked
        result['hidden_from'] = [s for s, length in blocked.items() if length >= width-EPS]
    return result


def _priority(side):
    # Never trade a completely separate projection for a crowded one.
    gap = side.get('axial_gap')
    return (bool(side['overlap']), len(side.get('hidden_from', [])) == 2,
            side.get('covered_mm', 0.),
            len(side.get('coincident_stops', {})), -(gap if gap is not None else float('inf')),
            len(side['overlap']), -(side['min_gap'] or 0.))


def depth_views(state, measured, controls):
    """Rank on model-space separation. A best-effort view still needs review."""
    hints = {}
    holes = {k: measured[k] for k, obj in state.items() if obj['kind'] == 'hole'}
    for name in controls:
        wall = measured[name]
        if not any(k in wall for k in _FORMS):
            continue
        axial = wall['axis']
        radial = [a for a in AXES if a != axial]
        peers = {k: v for k, v in holes.items() if k != name and v['axis'] == axial}
        unresolved = any(h['axis'] != axial for h in holes.values())
        projections = {'+'+view: _projection(wall, peers, 1-index)
                       for index, view in enumerate(radial)}
        best = min(projections, key=lambda k: _priority(projections[k]))
        chosen = projections[best]
        hint = dict(preferred=best, projections=projections,
                    needs_review=unresolved or bool(chosen['overlap']))
        blocked = chosen.get('hidden_from', [])
        if len(blocked) == 1:
            hint['read_from'] = ('-' if blocked[0] == '+' else '+')+best[1]
        elif len(blocked) == 2:
            hint['section_review'] = True
        hints[name] = hint
    return hints


def choose(measured, entries, axes, available, hints):
    """Keep the selected entrance and choose a side where the actual stop can be read."""
    targets = {}
    for name, hint in hints.items():
        wall = measured[name]
        form = next((k for k in _FORMS if k in wall), None)
        require(form and name in entries, f'{name} 未对应本序可核实的深度')
        profile = wall[form]
        axis = wall['axis']
        entry = profile['entry']
        require(axes[entries[name]][2] == entry and entry[1] == axis, '深度检查的入口方向错误')
        candidates = [k for k in 'FRULDB' if k in available and axes[k][2][1] == hint['preferred'][1]]
        if 'read_from' in hint:
            candidates = [k for k in candidates if axes[k][2] == hint['read_from']]
        require(not hint.get('section_review'), f'{name} 孔深终止边四向均被遮住，需核实剖切方案')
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
        if form == 'counterbore' and 'back_height' in profile:
            rear = list(stop)
            rear[i] = profile['back_coordinate']
            targets[name]['back_reference'] = dict(
                view=key, sight=normal, entry=entry, form='pilot_exit', back=profile['back'],
                start=list(stop), stop=rear, depth=float(profile['back_height']),
                diameter=wall['diameter'], needs_review=hint['needs_review'])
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
        direction = 1-2*high if target['form'] == 'pilot_exit' else 2*high-1
        return (kind == 4001 and props[i]*direction > 0 and _axis(props) == i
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
    if target['form'] == 'pilot_exit':
        item['scale'] = scale
    require(name not in found or found[name] == item, f'{name} 的孔深终止边不唯一')
    found[name] = item


def attach_back_heights(references, exits, depths):
    """Both paper dimensions must meet at the same shoulder on the same axis."""
    require(set(exits) == set(references), '未能在孔深视图复核所有指定背面的底孔出口')
    for name, spec in references.items():
        shoulder, rear = depths[name], exits[name]
        epsilon = 2e-6 + EPS*rear['scale']
        require(shoulder['view'] == rear['view'] == spec['view']
                and dist(shoulder['stop_mm'], rear['start_mm']) <= epsilon,
                f'{name} 背面至台肩与入口深度的测量接点不一致')
        thickness = dist(shoulder['start_mm'], rear['stop_mm'])
        require(abs(thickness-shoulder['paper_span_mm']-rear['paper_span_mm']) <= epsilon+1e-6,
                f'{name} 入口、台肩与背面投影没有按轴向顺序接续')
        shoulder['back_reference'] = dict(
            feature=spec['back'], faces=rear['faces'], back_mm=rear['stop_mm'],
            shoulder_mm=shoulder['stop_mm'], paper_height_mm=rear['paper_span_mm'],
            height_mm=rear['depth_mm'], paper_thickness_mm=round(thickness, 6))
