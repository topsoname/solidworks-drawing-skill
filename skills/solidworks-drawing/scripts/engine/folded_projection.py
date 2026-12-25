"""Recover points, lines and flat faces from two *registered* projections.

X follows the common XY axis. Depth is positive behind VP, height above HP.
Projectors must refer to the same physical landmark in both views. The
visible direction of a face cannot be inferred from these distances alone.
"""
from math import asin, atan2, degrees, dist, hypot, ulp
from projector_marks import registered
from projection_intervals import number, xy

_VIEWS = {'side': 0, 'front': 1, 'plan': 2}
_REGIONS = {(-1, 1): 'I', (1, 1): 'II', (1, -1): 'III', (-1, -1): 'IV',
            (-1, 0): 'HP', (1, 0): 'HP', (0, 1): 'VP', (0, -1): 'VP', (0, 0): 'XY'}


def _delta(p, q):
    return tuple(b - a for a, b in zip(p, q))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


def _unit(v):
    h = hypot(*v)
    return tuple(x/h for x in v)


def _allowed(obj, names):
    if not isinstance(obj, dict) or set(obj) - set(names):
        raise ValueError('展开投影字段无效')


def _frame(item, eps):
    axis = item.get('axis', [[0, 0], [1, 0]])
    down = item.get('y_down', False)
    k = number(item.get('mm_per_unit', 1))
    if type(down) is not bool or k <= 0 or not isinstance(axis, (tuple, list)) or len(axis) != 2:
        raise ValueError('须明确公共轴的两点、正向及统一比例')
    origin, end = map(xy, axis)
    if dist(origin, end) == 0 or ('axis' in item and dist(origin, end)*k <= 2*eps):
        raise ValueError('投影轴方向不明')
    u = _unit(_delta(origin, end))
    v = (u[1], -u[0]) if down else (-u[1], u[0])

    def read(pt):
        a = _delta(origin, xy(pt))
        return number(k*_dot(a, u)), number(k*_dot(a, v))
    return read


def _point(info, read, eps):
    _allowed(info, ('front', 'plan', 'quadrant'))
    if 'front' not in info or 'plan' not in info:
        raise ValueError('需同一要素的正面和水平投影')
    if 'quadrant' in info and info['quadrant'] not in _REGIONS.values():
        raise ValueError('须给 I、II、III、IV 或 HP、VP、XY')
    xf, z = read(info['front'])
    xp, y = read(info['plan'])
    if abs(xf - xp) > eps:
        return {'x_gap_mm': abs(xf - xp)}, 'misaligned'
    # Round floating noise only. Near-plane scan readings need confirmation.
    x = xf + (xp-xf)/2
    tiny = min(eps/128, 16*ulp(max(1., abs(x), abs(y), abs(z))))
    y, z = (t if abs(t) > tiny else 0. for t in (y, z))
    pos = {'xyz_mm': [x, y, z]}
    if any(0 < abs(t) <= eps for t in (y, z)):
        return pos, 'near_plane'
    pos['region'] = _REGIONS[(y > 0)-(y < 0), (z > 0)-(z < 0)]
    return pos, ('region_conflict' if info.get('quadrant', pos['region']) != pos['region'] else '')


def _trace(p, q, i, eps):
    # A line can meet a plane outside the finite edge, or lie wholly in it.
    e = q[i] - p[i]
    if not p[i] and not q[i]:
        return {'mode': 'contained'}
    if not e:
        return {'mode': 'parallel'}
    if abs(e) <= eps:
        return {'mode': 'uncertain'}
    t = -p[i]/e
    xyz = [number(x + t*(y-x)) for x, y in zip(p, q)]
    xyz[i] = 0.
    return {'mode': 'edge' if 0 <= t <= 1 else 'extension', 't': t, 'xyz_mm': xyz}


def _edge(p, q, info, eps, angular):
    mode = info.get('measure_in')
    if 'measure_in' in info and mode not in _VIEWS:
        raise ValueError('未识别的实长量取方向')
    d = _delta(p, q)
    length = number(hypot(*d))
    if length <= eps:
        return {}, ['short_edge']
    vals = {'true_mm': length, 'dx_mm': abs(d[0])}
    for key, i in _VIEWS.items():
        vals[key+'_mm'] = hypot(*(d[k] for k in range(3) if k != i))
    for key, i in [('hp', 2), ('vp', 1)]:
        vals[key+'_deg'] = degrees(asin(min(1., abs(d[i])/length)))
    err = []
    row = {'values': vals, 'true_views': [k for k, i in _VIEWS.items() if abs(d[i]) <= eps],
           'ht': _trace(p, q, 2, eps), 'vt': _trace(p, q, 1, eps)}
    if mode and mode not in row['true_views']:
        err.append('foreshortened')
    if any(row[k]['mode'] == 'uncertain' for k in ('ht', 'vt')):
        err.append('unstable_trace')
    if 'compare' in info:
        ref = info['compare']
        _allowed(ref, vals)
        if not ref:
            raise ValueError('缺少被复算的线段量')
        for k, v in ref.items():
            if number(v) < 0 or (k.endswith('_deg') and v > 90):
                raise ValueError('投影长度须为非负数，与投影面的夹角应在 0 到 90°')
            if abs(v - vals[k]) > (angular if k.endswith('_deg') else eps):
                err.append('conflict_'+k)
    return row, err


def _face(points, eps):
    # Use a long baseline and a third point well away from it. Consecutive
    # points on the same edge are permitted. Test the remaining vertices too.
    a = points[0]
    b = max(points, key=lambda p: dist(a, p))
    if dist(a, b) <= eps:
        return {}, 'collapsed'
    u = _unit(_delta(a, b))
    offsets = [_delta(a, x) for x in points]
    cross = max((_cross(u, d) for d in offsets), key=lambda t: hypot(*t))
    if hypot(*cross) <= eps:
        return {}, 'collinear'
    n = _unit(cross)
    gap = max(abs(_dot(n, d)) for d in offsets)
    if gap > eps:
        return {'gap_mm': gap}, 'nonplanar'
    v = _cross(n, u)
    views = [k for k, i in _VIEWS.items() if max(p[i] for p in points)-min(p[i] for p in points) <= eps]
    return {'normal_unsigned': n, 'true_views': views,
            'hp_deg': degrees(atan2(hypot(n[0], n[1]), abs(n[2]))),
            'vp_deg': degrees(atan2(hypot(n[0], n[2]), abs(n[1]))),
            'uv_mm': [(_dot(t, u), _dot(t, v)) for t in offsets]}, ''


@registered
def evaluate(item):
    _allowed(item, ('kind', 'id', 'points', 'axis', 'mm_per_unit', 'y_down', 'edges',
                    'faces', 'resolution_mm', 'angle_resolution_deg'))
    eps = number(item.get('resolution_mm', 1.e-6))
    angular = number(item.get('angle_resolution_deg', 1.e-5))
    if eps <= 0 or not 0 < angular < 90:
        raise ValueError('坐标与角度分辨率无效')
    read = _frame(item, eps)
    points = item.get('points')
    if not isinstance(points, dict) or not points or not all(
            isinstance(n, str) and n and n.strip() == n for n in points):
        raise ValueError('须按同一要素给出点名和成对投影')
    out = {'issues': [], 'points': {}}
    valid = {}
    for name, info in points.items():
        pos, why = _point(info, read, eps)
        out['points'][name] = pos
        if why:
            out['issues'].append(name+':'+why)
        if 'xyz_mm' in pos and why != 'near_plane':
            valid[name] = pos['xyz_mm']
    for field in ('edges', 'faces'):
        records = item.get(field, [])
        if not isinstance(records, list):
            raise ValueError('同一批投影的线段、面须分组列出')
        if records:
            out[field] = []
        edge = field == 'edges'
        for i, info in enumerate(records):
            _allowed(info, ('ends', 'measure_in', 'compare') if edge else ('vertices',))
            key = 'ends' if edge else 'vertices'
            names = info.get(key)
            if (not isinstance(names, list) or (len(names) != 2 if edge else len(names) < 3)
                    or any(not isinstance(x, str) or x not in points for x in names)
                    or len(set(names)) != len(names)):
                raise ValueError('须提供两个不同端点或至少三个不同面顶点，不重复写起点')
            if not all(k in valid for k in names):
                row, errors = {}, ['unresolved_points']
            elif edge:
                row, errors = _edge(valid[names[0]], valid[names[1]], info, eps, angular)
            else:
                row, why = _face([valid[k] for k in names], eps)
                errors = [why] if why else []
            row[key] = names
            out[field].append(row)
            out['issues'].extend(f'{field}[{i}]:{why}' for why in errors)
    return out
