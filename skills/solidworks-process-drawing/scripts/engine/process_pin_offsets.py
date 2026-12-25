"""Bound signed transverse dimensions set by a round and a relieved locating pin."""
from fractions import Fraction
from math import ceil, floor

from process_chain import bounds, fields, fmt, identifier, pair, require, sqrt_interval
from process_fixture import vector


def _outward(interval):
    # Bound reported values too. Never compare the rounded display with a limit.
    scale = 10**12
    lo, hi = interval
    return pair((Fraction(floor(lo*scale), scale), Fraction(ceil(hi*scale), scale)))


def _geometry(fit, sizes):
    length = bounds(fit['hole_pitch'], True)[0]
    pitch = bounds(fit['pin_pitch'], True)
    (p, p_max), (q, q_max) = [bounds(fit[k], True) for k in ('round_diameter', 'diamond_diameter')]
    a, b = sizes
    require(2*length > a+b and 2*pitch[0] > p_max+q_max, '两定位孔或两销的最大外廓须相互分离')

    # C1=(0,0), C2=(P,0) are the pins. A and B are the workpiece hole centres.
    # Both opposed arc crowns (0,+/-q/2) about C2 lie in the second hole.
    # Hence |By| <= (b-q)/2 and |Bx-P| <= sqrt(b^2-q^2)/2.
    r, t = (a-p)/2, (b-q)/2
    bx = sqrt_interval(b*b-q*q)[1]/2
    require(pitch[0] > r+bx, '孔心连线可能翻转，需确认装入方向')
    sine = (r+t)/length
    cosine = sqrt_interval(1-sine*sine)[0]
    # Signed distance from C2 to line AB. A crown projects by q*cos(theta)/2
    # on the line normal, even when the usable arc ends before that normal.
    limit = (b-q*cosine)/2
    sine = min(sine, (r+limit)/pitch[0])
    cosine = sqrt_interval(1-sine*sine)[0]
    return pitch, sine, cosine, r, (b-q*cosine)/2


def _projection(x, y, relative, geometry):
    pitch, sine, cosine, r, t = geometry
    if relative:
        # One setup, so both translations cancel, even outside the pin span.
        error = abs(x)*sine
    else:
        # Distance to AB at (x,0) is affine in x. The bound is convex in
        # 1/P, including extrapolation beyond either pin. Try both pitch limits.
        bridge = max(abs(1-x/p)*r + abs(x/p)*t for p in pitch)
        error = min(bridge, r+abs(x)*sine, t+max(abs(x-p) for p in pitch)*sine)
    return min(y*cosine, y)-error, max(y*cosine, y)+error


def _guides(coords, controls, state, names, sizes, fit, geometry):
    points, centers = {}, {}
    _, _, cosine, r, _ = geometry
    t = (sizes[1]-bounds(fit['diamond_diameter'])[0])/2
    length = bounds(fit['hole_pitch'])
    # Bx = Ax + |AB|*cos(theta). Keep the new bores clear of the locating holes.
    low, high = length[0]*cosine-r, length[1]+r
    for row in coords['points']:
        name = row['feature']
        require(controls[name] == ['drill'], f'{name} 须为本序单独钻制的新孔')
        require(not any(obj.get('bore') == name for obj in state.values()), f'{name} 的轮廓已改变')
        x, y = vector(row['target'], 2)
        center = vector(state[name]['xy'], 2)
        diameter = bounds(state[name]['diameter'], True)[1]
        for key, size in zip(names, sizes):
            ref = vector(state[key]['xy'], 2)
            require(4*sum((u-v)**2 for u, v in zip(ref, center)) > (size+diameter)**2,
                    f'{name} 名义孔位与定位孔 {key} 的最大轮廓重叠或相切')
        dx, dy = max(0, low-x, x-high), max(0, abs(y)-t)
        require(4*(x*x+y*y) > (diameter+sizes[0]+2*r)**2
                and 4*(dx*dx+dy*dy) > (diameter+sizes[1])**2,
                f'{name} 不能保证与两定位孔的轮廓分离')
        for other, (old, size) in centers.items():
            d2 = min(sum((u-v)**2 for u, v in zip(center, old)),
                     sum((u-v)**2 for u, v in zip((x, y), points[other])))
            require(4*d2 > (diameter+size)**2, f'{name} 与 {other} 名义孔口可能相交')
        points[name], centers[name] = (x, y), (center, diameter)
    return points


def check(spec, pins, fixture, state, controls):
    fields(spec, ('setting', 'checks'))
    require(spec['setting'] == 'fixed_guides', '须明确为同一装夹下以圆销为原点的固定导向坐标')
    require(pins and fixture['pins']['clearance_checked'], '须先核对一圆一菱销配合')
    names = pins['round'], pins['diamond']
    coords = fixture.get('hole_coordinates')
    require(coords and coords['origin'] == names[0] and coords['positive_x'] == {'toward': names[1]},
            '孔心坐标须从圆销孔起算并指向削边销孔')
    sizes = tuple(bounds(state[n]['diameter'], True)[1] for n in names)
    geometry = _geometry(pins['fit'], sizes)
    points = _guides(coords, controls, state, names, sizes, pins['fit'], geometry)
    checks = spec['checks']
    require(isinstance(checks, list) and checks, '缺少横向尺寸复核项')
    results, seen = [], set()
    for item in checks:
        fields(item, ('to', 'limits'), ('from',))
        end = identifier(item['to'])
        start = identifier(item['from']) if 'from' in item else None
        require(end in points and (start is None or start in points), '仅能引用已核对导向坐标的新钻孔')
        key = frozenset((start, end))
        require(start != end and key not in seen, '横向尺寸起止重复或反向重列')
        seen.add(key)
        x, y = (a-b for a, b in zip(points[end], points.get(start, (0, 0))))
        lo, hi = _projection(x, y, start is not None, geometry)
        limits = bounds(item['limits'])
        span = _outward((lo, hi))
        title = f'{start} 至 {end}' if start else f'两孔连线至 {end}'
        require(limits[0] <= lo and hi <= limits[1],
                f'{title} 的横向尺寸包络 {span} mm 不能保证给定范围 {pair(limits)} mm')
        results.append(dict(item, limits=pair(limits), setting_delta=pair((x, y)),
                            transverse_mm=span, variation_upper_mm=_outward((0, hi-lo))[1],
                            translation_cancelled=start is not None))
    return dict(scope='free_pins_fixed_guides_transverse_only', entry=coords['entry'],
                baseline=list(names), sin_abs_upper=_outward((0, geometry[1]))[1],
                cos_lower=_outward((geometry[2], 1))[0], checks=results, released=False)
