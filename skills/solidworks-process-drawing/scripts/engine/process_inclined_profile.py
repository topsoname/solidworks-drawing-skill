"""Identify complete visible inclined outlines on one actual rough-stage solid."""
from collections import defaultdict
from fractions import Fraction

if __package__:
    from .process_chain import fmt, require
    from .process_projection import frames
else:
    from process_chain import fmt, require
    from process_projection import frames


def _point(raw, n):
    require(isinstance(raw, (tuple, list)) and len(raw) == n and
            all(type(x) in (str, int) for x in raw), '投影读数需保留精确坐标')
    return tuple(map(Fraction, raw))


def _on_sheet(p, basis):
    return tuple(p['XYZ'.index(d[1])] * (1 if d[0] == '+' else -1) for d in basis[:2])


def _outline(loop, basis, visible):
    # The whole face must collapse to one sloping line, with no uncovered
    # interval. Coincident ink from unrelated edges must not fill a gap.
    points = [_on_sheet(p, basis) for p in loop]
    a, b = min(points), max(points)
    dx, dy = b[0] - a[0], b[1] - a[1]
    require(dx and dy and all((y-a[1])*dx == (x-a[0])*dy for x,y in points),
            '斜面沿所给方向未投成斜线')
    segments = []
    for u,v in zip(loop, loop[1:]+loop[:1]):
        edge = tuple(sorted((u,v)))
        p, q = sorted((_on_sheet(u, basis), _on_sheet(v, basis)))
        for stroke in visible.get(edge, ()):
            s,t = sorted(_point(x,2) for x in stroke['line_mm'])
            require(p <= s < t <= q and all((y-a[1])*dx == (x-a[0])*dy for x,y in (s,t)),
                    '投影实线与所属斜面边不符')
            segments.append((s,t,stroke))
    past = a
    spans = []
    for s,t,row in sorted(segments, key=lambda r:r[:2]):
        if s > past:
            return None
        if t > past:
            spans.append(dict(edge_mm=row['edge_mm'], line_mm=row['line_mm']))
            past = t
    if past == b:
        return dict(line_mm=[list(map(fmt, p)) for p in (a,b)], spans=spans)
    return None


def profiles(stage):
    """Read one six-view projection after drawing selection, without ranking candidates."""
    if 'profile_projection' not in stage and 'profile_faces' not in stage:
        return None
    source = stage.get('source')
    report = stage.get('profile_projection')
    require(stage.get('drawing_kind') == 'rough' and isinstance(source, dict)
            and set(source) == {'model_digest','config','geometry_signature'}
            and all(isinstance(s,str) and s.strip() for s in source.values())
            and isinstance(report,dict) and report.get('sources') == [source]
            and report.get('units') == 'mm' and isinstance(stage.get('setup_view'),dict),
            '斜面复核需本序单一实体的投影、配置和视向')
    axes = frames(stage['setup_view'])
    faces = report['face_projection']
    require(faces.get('status') == 'review_only' and set(report['views']) == set(axes),
            '本序平面或六向投影资料不完整')
    found = {}
    ink = {}
    for key,basis in axes.items():
        view = report['views'][key]
        require(tuple(view['basis']) == basis, '斜面投影视向与本序不符')
        visible = ink[key] = defaultdict(list)
        for row in view['strokes']:
            require(row['style'] in ('visible','hidden'), '斜面投影线型无效')
            if row['style'] == 'visible':
                edge = tuple(sorted(_point(p,3) for p in row['edge_mm']))
                visible[edge].append(row)
    for face,info in faces['faces'].items():
        if info['kind'] != 'inclined':
            continue
        loop = [_point(row['model_mm'],3) for row in info['normal_view']['face_outline']]
        normal = _point(info['normal_ratio'],3)
        require(len(loop) >= 3 and sum(bool(x) for x in normal)==2 and
                len({sum(a*b for a,b in zip(normal,p)) for p in loop})==1,
                '斜面轮廓与法向不符')
        eligible = found[face] = {}
        for key,basis in axes.items():
            if normal['XYZ'.index(basis[2][1])]:
                continue
            proof = _outline(loop,basis,ink[key])
            if proof is not None:
                eligible[key] = proof
    required = stage.get('profile_faces', {})
    require(isinstance(required,dict) and all(isinstance(name,str) and name.strip()
            and isinstance(face,str) and face in found for name,face in required.items()),
            '须用本序实体单向倾斜面的实际标识指定轮廓')
    return found,required,axes


def review(stage, views):
    """Report only. Never require a different view, sheet or format."""
    prepared = profiles(stage)
    if prepared is None:
        return None
    found,named,axes = prepared
    directions = []
    unknown = []
    for i,view in enumerate(views):
        if view.get('kind','main') in ('main','end','projected'):
            key = view.get('projection')
            if key is None:
                unknown.append(i)
            else:
                require(key in axes, '斜面复核须指明实际基本视向')
                directions.append((i,key))
    seen = {}
    for face,possible in found.items():
        choices = [dict(view=i,projection=k,**possible[k]) for i,k in directions if k in possible]
        seen[face] = dict(directions=list(possible), shown=choices)
    pending = [dict(feature=name,face=face,directions=seen[face]['directions'])
               for name,face in named.items() if not seen[face]['shown']]
    return dict(faces=seen, unknown_views=unknown, checkpoints=pending,
                scope='basic_views_only', applied=False)
