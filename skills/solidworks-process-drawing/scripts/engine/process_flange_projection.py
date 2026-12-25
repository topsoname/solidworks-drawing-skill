"""Compare finite axial cuts through a stepped annular blank, layer by layer."""
from itertools import combinations
from math import acos, cos, degrees, dist, fsum, isclose, pi, sin, tau

from process_chain import require
from process_compare import AXES
from process_edge_projection import project_point
from process_flange_edges import patches, read, transverse
from process_meridian import meridian
from process_projection import frames

_TOL = 1e-6


def _footprint(d, outer, r):
    """Station separation, original outer radius and cut radius."""
    gap = outer-d-r
    require(min(abs(gap), abs(gap+2*r)) > _TOL, '孔与外圆相切或太接近相切，另核原生几何')
    if gap > 0:
        return 'full', tau, pi*r*r
    if gap+2*r < 0:
        return 'air', 0., 0.
    # Two circular segments. The retained cut wall faces towards the shaft axis.
    def angle(x, y):
        return acos(max(-1., min(1., (d*d+x*x-y*y)/(2*d*x))))
    a, b = angle(outer, r), angle(r, outer)
    area = outer**2*(a-sin(a)*cos(a)) + r*r*(b-sin(b)*cos(b))
    return 'open', 2*b, area


def _radius(edges, z):
    found = [e for e in edges if e.a[0] < z < e.b[0]]
    require(len(found) == 1, '该轴向区间无唯一的来料圆柱')
    return float(found[0].a[1])


def _stock(old, active, k):
    profile = old['walls']
    require(all(not e.center and e.a[1] == e.b[1] for group in profile.values() for e in group),
            '仅核实直台阶，锥面和圆角需另核')
    require(len(profile['outer']) > 1, '需有外圆台肩')
    center = transverse(tuple(map(float, old['origin'])), k)
    datums = {float(p[0]) for p in old['joints']}
    levels = sorted(set(active['planes'].values()))
    require(datums <= set(levels) and levels[0] == min(datums) and levels[-1] == max(datums),
            '工序前后实际端面、台阶或总长不符')
    require(all(v-u > _TOL for u, v in zip(levels, levels[1:])), '法兰台面过于接近')
    cuts = {}
    bore = max(float(e.a[1]) for e in profile['inner'])
    for key, wall in active['walls'].items():
        d = dist(wall.xy, center)
        if d <= 1e-8:
            continue
        require(active['specs'][key]['rev'] and d > bore+wall.radius+_TOL,
                '偏置面不属于轴向内壁或可能与中心孔相交')
        cuts[wall] = d
    require(cuts, '没有可核实的偏置轴向孔或缺口')
    for p, q in combinations(cuts, 2):
        require(dist(p.xy, q.xy) > p.radius+q.radius+_TOL,
                '轴向孔相交、相切或同站改径，不能按分离孔处理')
    return center, levels, dict(sorted(cuts.items()))


def _band(active, walls, z, stock, cuts, center):
    outside = _radius(stock['outer'], z)
    inside = _radius(stock['inner'], z)
    outer, bore, tools = [], [], {}
    for key, windows in walls.items():
        wall = active['walls'][key]
        if wall in cuts:
            require(wall not in tools, '同一层有多个孔壁争用同一轴线')
            tools[wall] = key
        elif active['specs'][key]['rev']:
            require(abs(wall.radius-inside) < 1e-8, '原有中心孔被改变')
            bore.append(key)
        else:
            require(abs(wall.radius-outside) < 1e-8, '原有外圆被改变')
            outer.append(key)
    require(len(bore) == 1 and outer, '台肩外壁或中心内孔缺失')
    _circle(walls, bore, tau)
    removed = 0.
    left = tau
    detail = {}
    for cut, d in cuts.items():
        kind, arc, area = _footprint(d, outside, cut.radius)
        key = tools.get(cut)
        state = kind if key or kind == 'air' else 'uncut'
        detail[cut] = (state, key, arc if key else 0., area if key else 0.)
        if key is None:
            continue
        require(kind != 'air', '孔壁位于来料外')
        _circle(walls, [key], arc)
        if kind == 'open':
            left -= 2*acos(max(-1., min(1., (d*d+outside**2-cut.radius**2)/(2*d*outside))))
            require(all(dist(center, cut.point((a+b)/2)) < outside for a, b in walls[key]),
                    '开口圆弧位于材料外侧')
        removed += area
    _circle(walls, outer, left)
    require(all(dist(active['walls'][key].point((a+b)/2), cut.xy) > cut.radius
                for key in outer for a, b in walls[key] for cut in tools),
            '外圆残边越过轴向孔')
    return dict(detail=detail, outside=outside, inside=inside,
                removed=removed, area=pi*(outside**2-inside**2)-removed)


def _circle(walls, keys, sweep):
    spans = sorted(span for key in keys for span in walls[key])
    require(all(a[1] <= b[0]+1e-9 for a, b in zip(spans, spans[1:]))
            and abs(fsum(b-a for a, b in spans)-sweep) <= 1e-7,
            '实际圆弧重复或与相交范围不符')


def _stations(active, levels, bands, cuts, before_volume, axis):
    """Reconstruct the contact area of adjacent levels, including partial stops."""
    def common(p, q):
        outside = min(p['outside'], q['outside'])
        inside = max(p['inside'], q['inside'])
        require(outside > inside, '相邻材料层不连接')
        return pi*(outside**2-inside**2)-fsum(
            _footprint(d, outside, cut.radius)[2] for cut, d in cuts.items()
            if p['detail'][cut][1] or q['detail'][cut][1])

    def area_at(z, sign):
        return fsum(active['specs'][key]['code'][1] for key, level in active['planes'].items()
                    if z == level and sign*active['specs'][key]['props'][axis] > 0)

    for j, z in enumerate(levels):
        left = bands[j-1] if j else None
        right = bands[j] if j < len(bands) else None
        same = common(left, right) if left and right else 0.
        for sign, layer in ((1, left), (-1, right)):
            expected = layer['area']-same if layer else 0.
            require(isclose(expected, area_at(z, sign), abs_tol=.0001, rel_tol=1e-6),
                    '工序前后各层实际端面、材料交集与台阶范围不符')
    amount = fsum(b['removed']*(v-u) for b, u, v in zip(bands, levels, levels[1:]))
    delta = before_volume-active['mass'][0]
    require(delta > 0 and isclose(delta, amount, rel_tol=1e-7, abs_tol=.0002),
            '圆柱切除范围与前后实体体积差不符')
    return delta


def _track(cut, bands, levels, k, basis):
    point = list(cut.xy)
    point.insert(k, 0.)
    xy = project_point(point, basis)[:2]
    forward = basis[2][0] == '-'
    start = levels[0] if forward else levels[-1]
    layers = []
    for b, u, v in zip(bands, levels, levels[1:]):
        kind, face, arc, area = b['detail'][cut]
        a, end = sorted((round(abs(u-start), 8), round(abs(v-start), 8)))
        layers.append(dict(depth_mm=[a, end], state=kind, wall=face,
                           outer_diameter_mm=2*b['outside'],
                           sweep_deg=round(degrees(arc), 8), removed_area_mm2=round(area, 8)))
    if not forward:
        layers.reverse()
    active = [r for r in layers if r['wall']]
    # A continuous union of full circular sections, never bridged over a relief or notch.
    full = []
    for row in layers:
        if row['state'] == 'full':
            a, b = row['depth_mm']
            if full and full[-1][1] == a:
                full[-1][1] = b
            else:
                full.append([a, b])
    kinds = [r['state'] for r in layers]
    return dict(center_uv_mm=list(xy), diameter_mm=2*cut.radius, layers=layers,
                full_spans_mm=full,
                full_length_mm=round(fsum(b-a for a, b in full), 8),
                full_walls=len({r['wall'] for r in active if r['state'] == 'full'}),
                has_open_edge='open' in kinds, has_uncut_stock='uncut' in kinds,
                first_cut_depth_mm=active[0]['depth_mm'][0],
                last_cut_depth_mm=active[-1]['depth_mm'][1],
                cut_length_mm=round(fsum(r['depth_mm'][1]-r['depth_mm'][0] for r in active), 8))


def project(before, setup, after, *, same_frame=False):
    """View along the shared axis. Do not infer the intended entry, exit or tool travel."""
    require(same_frame is True, '须核实两模型轴向、原点和单位一致')
    basis = frames(setup)['F']
    old = meridian(before)
    require(basis[2][1] == old['axis'], '法兰分层投影需沿回转轴观察')
    k = AXES.index(old['axis'])
    active = read(after, k)
    center, levels, cuts = _stock(old, active, k)
    slices = patches(active, levels, center, k)
    bands = [_band(active, walls, (a+b)/2, old['walls'], cuts, center)
             for walls, a, b in zip(slices, levels, levels[1:])]
    delta = _stations(active, levels, bands, cuts, old['volume_mm3'], k)
    tracks = [_track(cut, bands, levels, k, basis) for cut in cuts]
    return dict(status='review_only', released=False, units='mm', basis=list(basis),
                before=old['source'], after=active['source'], mode='flange',
                removed_mm3=round(delta, 8), model_axis=old['axis'],
                axis_uv_mm=list(map(float, project_point(old['origin'], basis)[:2])),
                stations=sorted(tracks, key=lambda t: t['center_uv_mm']),
                process_confirmed=False)
