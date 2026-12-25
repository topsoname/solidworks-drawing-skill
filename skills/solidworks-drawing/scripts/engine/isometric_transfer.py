"""Construction elevations for a true-length isometric exercise.

Only project the uncut part. The upright outlines share true heights, not
the foreshortened screen ordinates of the isometric section.
"""
from math import isfinite
from step_sight import _encode_edges, _project
from study_views import strokes, path, _extent


def elevations(solid, eye, scale, center, baseline):
    # Choose the upright front and end faces belonging to the viewing octant.
    # Their left-to-right order is set by the registered plan corner.
    u,v,_ = eye
    pair = ('L' if u < 0 else 'R', 'F' if v < 0 else 'B')
    if u*v < 0:
        pair = pair[::-1]
    source = _encode_edges(solid)
    frames = []
    for view in pair:
        segments, other = _project(source, view, prepared=True)
        if other:
            raise ValueError('辅助投影缺少完整曲线，核对原实体')
        edges = [e for e in strokes(segments) if e['visible']]
        if not edges:
            raise ValueError('原实体没有可见轮廓')
        points = [(x*scale, -z*scale) for e in edges for x,z in _extent(e)]
        if not all(isfinite(t) for pt in points for t in pt):
            raise ValueError('辅助轮廓坐标有误')
        bounds = [f(a) for f in (min,max) for a in zip(*points)]
        frames.append((edges, points, bounds))
    gap = 12.
    (x0,y0,x1,y1),(a0,b0,a1,b1) = (f[2] for f in frames)
    width = x1-x0 + gap + a1-a0
    left = center-width/2
    y = baseline-max(b1,y1)
    origins = (left-x0,left+x1-x0+gap-a0)
    box = [left, y+min(b0,y0), left+width, baseline]
    out = ['<g id="elevations" stroke="#637789" stroke-width=".16">']
    levels = []
    for view, dx, (edges, pts, _) in zip(pair, origins, frames):
        out.append(f'<g id="elevation-{view}" transform="translate({dx:.6f} {y:.6f})">')
        out.extend(f'<path d="{path(edge,scale)}"/>' for edge in edges)
        out.append('</g>')
        levels.append(sorted({round(b,6) for _,b in pts}))
    common = []
    for z in levels[0]:
        if not any(abs(z-k) <= 2.e-6 for k in levels[1]):
            continue
        if common and z-common[-1] < .6:
            continue
        common.append(z)
        # The construction line ends on actual projected extrema or vertices.
        x = origins[0]+max(a for a,b in frames[0][1] if abs(b-z)<=3.e-6)
        end = origins[1]+min(a for a,b in frames[1][1] if abs(b-z)<=3.e-6)
        out.append(f'<path d="M{x:.6f} {y+z:.6f}H{end:.6f}" stroke-width=".105"/>')
    out.append('</g>')
    report = dict(views=list(pair), height_links=len(common), width_mm=width,
                  height_mm=baseline-box[1], scale=scale)
    return out, box, report
