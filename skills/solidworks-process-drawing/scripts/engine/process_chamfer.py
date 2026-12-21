"""Equal-leg external chamfers on a turned bar. Retain the original axial datum."""
from process_chain import bounds, fields, fmt, identifier, number, pair, require


def cut(bar, name, step):
    fields(step, ('method', 'feature', 'source', 'end', 'size'))
    source, face = identifier(step['source']), identifier(step['end'])
    require(name not in bar.journals+bar.faces+[bar.bore] and name not in bar.chamfers,
            '倒角名与已有要素重名')
    require(source in bar.journals, '倒角需要已有外圆')
    i = bar.journals.index(source)
    require(face in bar.faces[i:i+2], '指定端面不属于待倒角轴段')
    sign = '-' if face == bar.faces[i] else '+'
    require(bar.normal(face)[0] == sign, '不得将轴肩内角当作外圆倒角')
    require(not any(obj['end'] == face for obj in bar.chamfers.values()), '该端已有外倒角')
    size = pair(bounds(step['size'], True))
    spec = dict(source=source, end=face, size=size, direction=sign+bar.axis)
    bar.chamfers[name] = spec
    return spec


def decorate(bar, state):
    """The side closest to the small end still needs a real flat shoulder or annulus."""
    loss = {}
    for key, chamfer in bar.chamfers.items():
        source, face = chamfer['source'], chamfer['end']
        wall = state[source]
        sign = chamfer['direction'][0]
        left = sign == '-'
        require(key not in state and key != bar.bore and wall['ends'][int(not left)] == face
                and bar.normal(face)[0] == sign, f'{key} 倒角换段或轴肩归属改变，需另核轮廓')
        i = bar.journals.index(source) + (-1 if left else 1)
        small = number(0)
        shift = number(0)
        if 0 <= i < len(bar.journals):
            other = bar.journals[i]
            small = bar.diameters[other][1]
            a, b = bar.offsets[source], bar.offsets[other]
            shift = sum(abs(a.get(k, 0)-b.get(k, 0)) for k in a.keys() | b.keys())
        size = bounds(chamfer['size'], True)
        remaining = (bar.diameters[source][0]-small)/2 - size[1] - shift
        require(remaining > 0, f'{key} 倒角后没有足够的平面')
        state[key] = dict(kind='od_chamfer', **chamfer)
        wall.setdefault('chamfers', {})[face] = dict(feature=key, size=chamfer['size'])
        loss[source] = max(loss.get(source, 0), size[1])
    for name in loss:
        wall = state[name]
        lo, hi = bounds(wall['length'])
        for edge in wall['chamfers'].values():
            a, b = bounds(edge['size'])
            lo -= b
            hi -= a
        require(lo > 0, f'{name} 扣除倒角后没有完整直段')
        wall['straight_length'] = pair((lo, hi))
    return loss


def bind(proof):
    """Track the flat station on its smaller circle and the straight limit on the larger one."""
    ends = {(e['journal'], e['face']): e for e in proof['profile_edges']}
    targets = {}
    for name, edge in proof['outgoing'].items():
        if edge.get('kind') != 'od_chamfer':
            continue
        journal, face = edge['source'], edge['end']
        small = ends[journal, face]
        for key in ('center', 'diameter', 'sweep'):
            small[key] = edge['flat'][key]
        small.update(chamfer_faces=edge['flat']['faces'], taper_wall=edge['wall'])
        large = dict(feature=name, journal=name, face=face, role='od_limit', entry=edge['direction'],
                     center=edge['od']['center'], diameter=edge['od']['diameter'], sweep=360.,
                     chamfer_faces=edge['od']['faces'], taper_wall=edge['wall'])
        targets[name] = [large, small]
    proof['chamfer_edges'] = targets
