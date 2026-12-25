"""从 SOLIDWORKS 读回数据规划粗糙度；几何和图纸坐标均为 mm。

纯计算，不调用 COM 或改动输入。边号只用于查表，按投影、深度、相邻面和实测尺寸
重新确定对象。输出 finishes 可交给 smart_dimensions.place_finishes 逐条核验写入。
"""
from collections import Counter, defaultdict
from math import atan2, cos, dist, hypot, isfinite, pi, radians, sin
import re

from sheet_layout import Layout, crosses, inside, overlap
from finish_tracks import reaches,span

_PLANE, _CYL, _TORUS = 4001, 4002, 4005
_EPS = .012
_RA = re.compile(r"\d+(?:\.\d+)?")


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def _unit(a):
    size = hypot(*a)
    return tuple(x/size for x in a) if size > 1e-10 else (0., 0., 0.)


def _rotate(m, p):
    return tuple(_dot(p, m[i:9:3]) for i in range(3))


def _project(m, p):
    return tuple(1000*m[9+i]+x*m[12] for i, x in enumerate(_rotate(m, p)))


def _arc(g, scale):
    """只有圆的正投影和端点能确认弧段时才生成径向引线。"""
    radius = scale*g[4]*.5
    sweep = radians(g[5])
    if radius <= .01 or sweep <= 0 or sweep > 2*pi+.0001:
        return
    if any(abs(dist(g[2:4], p[:2])-radius) > _EPS or abs(p[2]-g[6]) > _EPS
           for p in (g[7], g[8])):
        return
    if sweep > 2*pi-.0001:
        return radius, 0., 2*pi
    if abs(sweep-pi) < .0001:
        return
    a, b = [atan2(p[1]-g[3], p[0]-g[2]) for p in (g[7], g[8])]
    for x, y in ((a, b), (b, a)):
        if abs((y-x) % (2*pi)-sweep) < .0001:
            return radius, x, sweep


def _projection(g, v):
    m = v.get("mat", ())
    if (len(m) < 13 or m[12] <= 0 or abs(m[12]-v["scale"]) > 1e-7
            or len(g) < 10 or g[1] not in ("l", "c")):
        return False
    if g[1] == "c":
        return (_arc(g, m[12]) is not None
                and dist(_project(m, g[9]), (g[2], g[3], g[6])) <= _EPS)
    return (dist(g[2:4], g[4:6]) > .1 and
            all(dist(_project(m, g[8+i]), (g[2+2*i], g[3+2*i], g[6+i])) <= _EPS
                for i in (0, 1)))


def _in_box(point, box):
    return all(box[i]-_EPS <= p <= box[i+3]+_EPS for i, p in enumerate(point))


def _axial(p, origin, axis):
    v = _sub(p, origin)
    d = _dot(v, axis)
    return hypot(*(x-d*u for x, u in zip(v, axis)))


def _belongs(g, f, m, section):
    kind, _, box = f["code"]
    props = f.get("props") or []
    if kind == _TORUS and g[1] == "c" and section and len(props) >= 8:
        # 过轴剖面中的圆弧需同时匹配环面大小半径及轴向位置。
        axis = _unit(props[3:6])
        return (abs(_rotate(m, axis)[2]) < .0001 and
                abs(_dot(_sub(g[9], props[:3]), axis)) <= _EPS and
                abs(g[4]/2-props[7]) <= _EPS and
                abs(_axial(g[9], props[:3], axis)-props[6]) <= _EPS)
    if kind not in (_PLANE, _CYL) or len(props) < (3 if kind == _PLANE else 7):
        return False
    if g[1] == "l" and any(not _in_box(p, box) for p in g[8:10]):
        return False
    if kind == _PLANE:
        if g[1] != "l":
            return False
        normal = _unit(props[:3])
        nx, ny, nz = _rotate(m, normal)
        if abs(nz) > .0001 or hypot(nx, ny) < .9999:
            return False
        if abs(_dot((nx, ny), _sub(g[2:4], g[4:6]))) > _EPS:
            return False
        # 任意斜面的包围盒中心不一定在面上。无拓扑时仅接受轴对齐平面。
        idx = max(range(3), key=lambda i: abs(normal[i]))
        if abs(normal[idx]) < .999999:
            return not section
        return (abs(box[idx]-box[idx+3]) <= _EPS and
                abs(g[8][idx]-box[idx]) <= _EPS)
    direction = _unit(props[3:6])
    nz = abs(_rotate(m, direction)[2])
    if g[1] == "c":
        return (not section and nz > .999999 and abs(g[4]/2-props[6]) <= _EPS
                and _axial(g[9], props[:3], direction) <= _EPS
                and all(box[i]-_EPS <= g[9][i] <= box[i+3]+_EPS for i in range(3)
                        if abs(direction[i]) > .999999))
    radial = _sub(g[8], props[:3])
    off_axis = _dot(radial, direction)
    normal = tuple(r-off_axis*d for r, d in zip(radial, direction))
    return (nz < .0001 and abs(_rotate(m, normal)[2]) <= _EPS
            and abs(_dot(_unit(_sub(g[8], g[9])), direction)) > .999999
            and all(abs(_axial(p, props[:3], direction)-props[6]) <= _EPS
                    for p in g[8:10]))


def _axis(g):
    if g[1] == "l":
        for n in (0, 1):
            if abs(g[n+2]-g[n+4]) < .001:
                return n


def _measure(g, d, scale):
    """确认直径或线性尺寸的两条界线，排除孔中心定位尺寸误作孔壁直径。"""
    val = d.get("value")
    if not val or val <= 0 or d.get("ref") or d.get("over") or d.get("hole"):
        return
    if g[1] == "c":
        if d.get("type") == 6 and abs(val-g[4]) < _EPS:
            return []
        return
    n = _axis(g)
    if n is None or d.get("type") not in (2, 11, 12):
        return
    matching = []
    for line in d.get("line", ()):
        if abs(line[n]-line[n+2]) < .001 and abs(line[1-n]-line[3-n]) > .1:
            matching.append(line)
    return next((l for l in matching if abs(l[n]-g[2+n]) < _EPS
                 and any(abs(abs(l[n]-b[n])-scale*val) < _EPS for b in matching)), None)


def _coplanar(f, other):
    if f["code"][0] != _PLANE or other["code"][0] != _PLANE:
        return False
    v = _unit(f["props"][:3])
    i = max(range(3), key=lambda j: abs(v[j]))
    return (abs(v[i]) > .999999 and _dot(v, _unit(other["props"][:3])) > .999999
            and abs(f["code"][2][i]-other["code"][2][i]) < .001)


def _context(view):
    return (str(view.get("ref", "")).replace("/", "\\").casefold(),
            view.get("configuration", view.get("config", view.get("cfg", ""))))


def _same_grade(left, right):
    # Only a simple Ra value can be consolidated. Other process fields or
    # multiple parameters need their own registration and are never stripped.
    from decimal import Decimal
    a,b=str(left).strip(),str(right).strip()
    return bool(_RA.fullmatch(a) and _RA.fullmatch(b) and Decimal(a)==Decimal(b)>0)


def _finish_value(a):
    from surface_process import ra_value
    text = a.get("text", ())
    if (a.get("kind") == 1 and len(text) == 1 and len(a.get("targets", ())) == 1
            and len(a.get("leader", ())) <= 1 and a.get("cnt", 1) == 1):
        return ra_value(text[0][0],a.get("process"))


def _attached(a, g, view, pair):
    """核实存档附着和实际箭头，错位签名先由关联修复处理。"""
    if (not g or not _projection(g, view)
            or ("adj" in a and sorted(pair) != sorted(a["adj"]))):
        return False
    leader = a.get("leader")
    p = leader[0][-3:] if leader else a["p"]
    if g[1] == "l":
        along = _unit(_sub(g[4:6], g[2:4]))
        delta = _sub(p[:2], g[2:4])
        if abs(delta[0]*along[1]-delta[1]*along[0]) > .05:
            return False
        return not leader or -.05 <= _dot(along, delta) <= dist(g[2:4], g[4:6])+.05
    radius, start, sweep = _arc(g, view["scale"])
    theta = (atan2(p[1]-g[3], p[0]-g[2])-start) % (2*pi)
    return abs(dist(p[:2], g[2:4])-radius) < .05 and theta <= sweep+.001


def _fits(box, rects, lines, omit, share=None):
    if any(key != omit and overlap(box, r) for key, r in rects):
        return False
    for key, role, line in lines:
        if key == omit or not inside(line, box):
            continue
        if share:
            n, station, view, names = share
            if (key[0] == view and key[1] in names and abs(line[n]-station) < .005
                    and abs(line[n+2]-station) < .005):
                continue
        return False
    return True


def _region(layout, window):
    return ([(who, r) for who, r in layout.rects if overlap(window, r)],
            [item for item in layout.near(window) if inside(item[2], window)])


def _sign(g, view, f):
    """截面圆柱母线按径向确定外侧，内孔法向与径向相反。"""
    n = _axis(g)
    if n is None:
        return
    if f["code"][0] == _PLANE:
        normal = _rotate(view["mat"], f["props"])[n]
        if abs(normal) > .999999:
            return 1 if normal > 0 else -1
    if f["code"][0] == _CYL and "rev" in f:
        distance = g[2+n]-_project(view["mat"], f["props"][:3])[n]
        return (-1 if f["rev"] else 1)*(1 if distance > 0 else -1)


def _lane(n,sign,height,label):
    """Axial space either side of a vertex. Positive normal is on the air side."""
    from surface_process import reach
    s=height/3.5
    right=reach(label,height)
    angle=(0. if sign>0 else pi) if n else (1.5*pi if sign>0 else .5*pi)
    if not right:return 6.9*s,6.9*s,dict(angle=angle)
    direction=sign if n else -sign
    left=3.8*s
    before,after=(left,right) if direction>0 else (right,left)
    return before,after,dict(angle=angle)


def _linear_site(g, v, face, witness, view, dims, layout, omit, height, label=''):
    """顺着已经存在的尺寸界线向外排，保留符号一整侧的空间。"""
    n = _axis(g)
    sign = _sign(g, v, face)
    if n is None or not witness or not sign:
        return
    s = height/3.5
    c = g[2+n]
    lo, hi = sorted((g[3-n], g[5-n]))
    w1, w2 = sorted((witness[1-n], witness[3-n]))
    if w1 > hi+.1 or w2 < lo-.1:
        return
    before,after,turn=_lane(n,sign,height,label)
    lateral = sorted((c-.7*sign*s, c+11*sign*s))
    def xy(x, y):
        return (x, y) if not n else (y, x)
    for reach, base, direction in sorted(((lo-w1, lo, -1), (w2-hi, hi, 1)), reverse=True):
        if reach < before+after+.2*s:
            continue
        a, b = sorted((base, base+direction*reach))
        region = _region(layout, xy(lateral[0], a)+xy(lateral[1], b))
        for i in sorted(range(1+int(reach*2)), key=lambda i: abs(.5*i-.4*reach)):
            d = .5*i
            y = base+direction*d
            if y-a<before+.1*s or b-y<after+.1*s:
                continue
            box = xy(lateral[0], y-before)+xy(lateral[1], y+after)
            if _fits(box, *region, omit, (n, c, view, dims)):
                p = xy(c, y)
                return dict(xy=p, direct=True, length=d, outside=True, **turn), box, ()


def _round_site(g, v, layout, omit, height, label=''):
    """径向指向真实弧段中部。先避字、尺寸与其它引线，再尽量少穿轮廓。"""
    radius, start, sweep = _arc(g, v["scale"])
    x, y = g[2:4]
    s = height/3.5
    from surface_process import reach
    right=reach(label,height) or 7*s
    if radius*sweep < 2.3*s:
        return
    candidates = []
    for step in range(17):
        t = (step+.5)/17
        if sweep < 2*pi and min(t, 1.-t)*sweep*radius < 1.15*s:
            continue
        angle = start+sweep*t
        u, w = cos(angle), sin(angle)
        if abs(u) < .12 or abs(w) < .19:
            continue
        px, py = x+radius*u, y+radius*w
        region = _region(layout, (px-39*s, py-38*s, px+32*s+right, py+38*s))
        rects, lines = region
        side = 1 if u > 0 else -1
        for gap in (6., 8., 10., 12., 14., 16., 19., 22., 25.):
            if abs(gap*w) < 2.8:
                continue
            knee = px+gap*s*u, py+gap*s*w
            sx, sy = knee[0]+side*6.35*s, knee[1]
            box = (sx-(7 if side > 0 else 4)*s, sy-.7*s,
                   sx+right, sy+10.9*s)
            if not _fits(box, rects, lines, omit):
                continue
            ray = knee+(px, py)
            if any(inside(ray, r) for key, r in rects if key != omit):
                continue
            hits = [role for key, role, line in lines
                    if key != omit and crosses(ray, line)]
            if any(role != "e" for role in hits):
                continue
            result = dict(xy=(sx, sy), point=(px, py), direct=False,
                          length=gap*s, outside=True)
            score = (len(hits), gap+abs(.5-t)*6, step)
            candidates.append((score, result, box, ray))
            if not hits:
                break
    if candidates:
        _, site, box, ray = min(candidates, key=lambda item: item[0])
        return site, box, ray


def _on_contour(g, view, f, dimension, layout, source, height, label=''):
    """尺寸界线太短时，检查轮廓中部及符号实际朝向一侧的净空。"""
    n = _axis(g)
    sign = _sign(g, view, f)
    if n is None or not sign:
        return
    scale = height/3.5
    low, high = sorted((g[3-n], g[5-n]))
    before,after,turn=_lane(n,sign,height,label)
    if high-low < before+after+.2*scale:
        return
    c = g[n+2]
    start, end = sorted((c-.6*scale*sign, c+11*scale*sign))
    def xy(x, y):
        return (x, y) if not n else (y, x)
    region = _region(layout, xy(start, low)+xy(end, high))
    for frac in (.5, .4, .6, .3, .7, None):
        t = low+frac*(high-low) if frac is not None else (low+before+high-after)*.5
        if t-low<before+.1*scale or high-t<after+.1*scale:
            continue
        box = xy(start, t-before)+xy(end, t+after)
        if _fits(box, *region, source,
                 (n, c, dimension["view"], {dimension["edge"], dimension["dimension"]})):
            return dict(xy=xy(c, t), direct=True, length=0., outside=True, **turn), box, ()


def _extend(g, view, f, layout, source, height, label=''):
    """无合适界线时，先试沿实际轮廓向外延长，整段不穿字、引线或其它轮廓。"""
    n = _axis(g)
    sign = _sign(g, view, f)
    if n is None or not sign:
        return
    c = g[n+2]
    low, high = sorted((g[3-n], g[5-n]))
    s = height/3.5
    start, end = sorted((c-.7*sign*s, c+11*sign*s))
    def xy(x, y):
        return (x, y) if not n else (y, x)
    before,after,turn=_lane(n,sign,height,label)
    for amount in ((9., 12., 16., 20., 25., 30.) if turn else (9., 12., 16., 20.)):
        for base, direction in ((low, -1), (high, 1)):
            t = base+direction*amount*s
            box = xy(start, t-before)+xy(end, t+after)
            if min(box) < 0 or not _fits(box, *_region(layout, box), source):
                continue
            ray = xy(c, base+.15*direction)+xy(c, t+2*s*direction)
            if any(inside(ray, r) for _, r in layout.rects):
                continue
            if any(crosses(ray, line) for _, _, line in layout.near(ray)):
                continue
            return dict(xy=xy(c, t), direct=True, length=amount*s, outside=True, **turn), box, ray


def analyze_surfaces(geometry, adjacency, faces, views, annotations, supports, *,
                     requirements=None, wizards=(), exclusions=(), details=None,
                     groups=None, light_rgb=((255, 255, 255),), limits=None, height_mm=3.5,
                     explicit_ra=False):
    """处理单个模型/配置。输入为工程图读回数据，不按旧零件的编号、视图名或 Ra 套用。

    requirements 可传 {本件面号: 已确认Ra}，groups 为已确认的
    {(视图,符号名): (附着边, Ra, 面号列表)}。两者均可省略。非白色加工面可通过
    light_rgb 指定本件配色。details 按 Layout 传局部图可见圆。additions 只含
    有本件明确工艺值但尚无源符号的新项，宜用 rsym 写入。返回的 datums
    是对已有基准的还原，datum_candidates 仅列设计建议，不自动指定基准或公差。
    """
    requirements = {int(i): str(val) for i, val in (requirements or {}).items()}
    groups = groups or {}
    fs = {f["j"]: f for f in (faces.values() if isinstance(faces, dict) else faces)}
    colors = set(map(tuple, light_rgb))
    # The legacy palette is only for inputs with no local case. No automatic
    # class or finish value follows from the colour of a user's part.
    scoped = any('shop_uses' in f for f in fs.values())
    if scoped:
        light = {i for i,f in fs.items() if 'finish' in f.get('shop_uses',()) and f.get('shop_machined')}
    else:
        light = {i for i, f in fs.items() if tuple(f.get("fc") or f.get("ftc") or ()) in colors}
    priority = {i for i in light if fs[i].get('shop_important')}
    drilled = {i for w in wizards for i in w.get("codes", ()) if i in fs}
    valid = {i for i, grade in requirements.items()
             if _RA.fullmatch(grade) and 0 < float(grade) < float("inf")}
    machined = light | drilled | (fs.keys() & valid)
    stock = {i for i,f in fs.items() if 'finish' in f.get('shop_uses',()) and f.get('shop_stock')}
    machined -= stock
    light -= stock
    priority -= stock
    geo = {k: ({int(i): g for i, g in rows.items()} if isinstance(rows, dict)
               else {g[0]: g for g in rows}) for k, rows in geometry.items() if k in views}
    adj = {k: {int(i): tuple(pair) for i, pair in adjacency.get(k, {}).items()}
           for k in geo}
    plans, review, datums, rebindings, additions = [], [], [], [], []
    measures = defaultdict(list)
    controls = defaultdict(list)
    marks = []
    lookup = {}

    def in_bounds(box):
        return limits is None or (box[0] >= limits[0] and box[1] >= limits[1]
                                  and box[2] <= limits[2] and box[3] <= limits[3])

    def identify(k, i):
        if (k, i) in lookup:
            return lookup[k, i]
        edge = geo[k].get(i)
        if edge is None or edge[0] != i or not _projection(edge, views[k]):
            return None
        near = [f for f in adj[k].get(i, ()) if f in fs]
        section = not near and -2 in adj[k].get(i, ())
        pool = fs if section else near
        found = [f for f in pool if _belongs(edge, fs[f], views[k]["mat"], section)]
        face = found[0] if len(found) == 1 else None
        lookup[k, i] = face
        return face

    control_edges=set()
    for k in geo:
        for a in annotations.get(k, ()):
            name, kind = a["n"], a["t"]
            indices = [j for j in supports.get(k, {}).get(name, ()) if type(j) is int]
            if kind == 7:
                marks.append((k, a))
            if kind == 4:
                for i in indices:
                    f = identify(k, i)
                    if f is None:
                        continue
                    witness = _measure(geo[k][i], a, views[k]["scale"])
                    if witness is not None:
                        measures[f].append(dict(view=k, edge=i, dimension=name,
                                               precision=a.get("tol", 0) > 1,
                                               witness=witness))
            if kind in (2, 5):
                idx = indices[0] if len(indices) == 1 else None
                if type(a.get('control_edge')) is int:
                    idx=a['control_edge'] if not indices or idx==a['control_edge'] else None
                f = identify(k, idx) if idx is not None else None
                if f is not None:
                    controls[f].append((k, name))
                    if a.get('control_edge')==idx:control_edges.add((k,idx))
                if kind == 2:
                    label = "".join(t[0] for t in a.get("text", ()))
                    datums.append(dict(view=k, edge=idx, name=name, label=label, face=f))
    def same_process(f,other):
        return (f in machined and other in machined and
                bool(fs[f].get("ft")) and fs[f]["ft"]==fs[other].get("ft") and
                (f in priority)==(other in priority) and
                (f in light)==(other in light) and
                (scoped or fs[f].get("fc")==fs[other].get("fc")) and
                _coplanar(fs[f],fs[other]))

    def track(k,j):
        g=geo[k].get(j)
        axis=_axis(g) if g else None
        if axis is not None:
            return (k,axis,round(g[axis+2],3))

    assigned = Counter()
    reserved = set()
    symbols = []
    conflicts = []
    for k, a in marks:
        source = (k, a["n"])
        for i in a.get("targets", ()):
            if type(i) is int:
                f = identify(k, i)
                if f is not None:
                    reserved.add(f)
                else:
                    reserved.update(adj[k].get(i, ()))
        if source in groups:
            reserved.update(groups[source][2])
        if a.get("ref"):
            review.append(dict(source=source, reason="stale_attachment"))
            continue
        if len(a.get('targets',()))>1 or len(a.get('leader',()))>1:
            from finish_branches import trace
            row=trace(a,geo[k],views[k],lambda i:identify(k,i))
            if source in groups:
                previous,grade,expected=groups[source]
                if (row.get('reason') or previous not in row.get('edges',()) or
                        not _same_grade(grade,row.get('ra')) or set(expected)!=set(row.get('faces',()))):
                    review.append(dict(source=source,reason='group_mismatch'))
                    continue
            if 'reason' in row:
                review.append(dict(source=source,**row))
                continue
            ids=row['faces']
            if any(f not in machined for f in ids):
                review.append(dict(source=source,reason='no_machining_evidence',faces=ids))
                continue
            assigned.update(ids)
            symbols.append((source,row['edges'][0],ids[0],ids,row['ra'],a))
            continue
        val = _finish_value(a)
        if not val:
            review.append(dict(source=source, reason="compound_symbol"))
            continue
        i = a["targets"][0]
        if type(i) is int and not _attached(a, geo[k].get(i), views[k], adj[k].get(i, ())):
            review.append(dict(source=source, reason="stale_attachment"))
            continue
        explicit = isinstance(i, str) and i.startswith("face") and i[4:].isdigit()
        root = int(i[4:]) if explicit else identify(k, i) if type(i) is int else None
        if root not in fs:
            root = None
        if source in groups:
            prev, grade, ids = groups[source]
            ids = sorted(set(ids))
            if (not _same_grade(grade,val) or i != prev or not ids or any(f not in fs or f in stock for f in ids)
                    or (root is not None and root not in ids)):
                review.append(dict(source=source, reason="group_mismatch"))
                if (_same_grade(grade,val) and i == prev and len(ids) == 1 and ids[0] in light
                        and root is not None and root not in ids and root not in machined
                        and not explicit and -2 in adj[k].get(i, ())):
                    conflicts.append((source, i, root, ids[0], val, a))
                continue
        elif root is not None:
            ids = [root]
            # 已有贯通延长线指向同特征、同平面、同色的多块台阶时，保留整组。
            if (root in light and not a.get("leader") and not explicit
                    and fs[root].get("ft") and fs[root]["code"][0] == _PLANE):
                edge = geo[k][i]
                n = _axis(edge)
                if n is not None:
                    for j, row in geo[k].items():
                        if (_axis(row) != n or abs(row[n+2]-edge[n+2]) > .001
                                or not reaches(a,edge,row,n)):
                            continue
                        f = identify(k, j)
                        if (f in light and f not in ids and same_process(f,root)
                                and _same_grade(requirements.get(f,val),val)):
                            ids.append(f)
                    ids.sort()
        else:
            review.append(dict(source=source, reason="ambiguous_projection"))
            continue
        if root not in machined and source not in groups and root in fs:
            # 不用毛坯边上的旧标注来反推设计要求。
            review.append(dict(source=source, reason="no_machining_evidence", face=root))
            continue
        assigned.update(ids)
        symbols.append((source, i, root, ids, val, a))
    # Do not move a common symbol to a view that cannot show every member.
    # The track includes the actual projection line, not just the view name.
    members={f for _,_,_,ids,_,_ in symbols if len(ids)>1 for f in ids}
    tracks=defaultdict(set)
    if members:
        for k,edges in geo.items():
            for j in edges:
                line=track(k,j)
                if line is None or (members.isdisjoint(adj[k].get(j,())) and -2 not in adj[k].get(j,())):
                    continue
                f=identify(k,j)
                if f in members:
                    tracks[f].add(line)
    approved = []
    for source, i, root, ids, val, a in symbols:
        if any(assigned[f] > 1 for f in ids):
            review.append(dict(source=source, reason="shared_or_zoned", faces=ids))
            continue
        if any(f in requirements and (not _RA.fullmatch(requirements[f]) or
                                      float(requirements[f]) != float(val)) for f in ids):
            review.append(dict(source=source, reason="grade_conflict", faces=ids))
            continue
        # An existing fork is a unit. Never move just its first attachment.
        if len(a.get('targets',()))>1:continue
        if root is None or type(i) is not int or root not in adj[source[0]].get(i, ()):
            continue
        k = source[0]
        if (root not in machined or root in drilled or
                any(f != root and not _coplanar(fs[root], fs[f]) for f in ids)):
            continue
        def measure_priority(d):
            same_view = any(p[0] == d["view"] for p in controls.get(root, ()))
            return (2*int(same_view)+int(d["precision"]),
                    int(geo[d["view"]][d["edge"]][1] == "c"))
        current = max((measure_priority(d) for d in measures[root] if d["view"] == k),
                      default=(-1, -1))
        for d in measures[root]:
            dest, idx = d["view"], d["edge"]
            if (dest == k or root not in adj[dest].get(idx, ()) or measure_priority(d) <= current
                    or _context(views[k]) != _context(views[dest])):
                continue
            if len(ids)>1 and not all(track(dest,idx) in tracks[f] for f in ids):
                continue
            if current != (-1, -1) and measure_priority(d)[0] != 3:
                # 原视图已经直接量取时保留。仅将带偏差的尺寸与同视图形位控制配对。
                continue
            if (views[dest].get("type") == 3 and dest not in (details or {})):
                continue
            # 仅改善实际定尺寸的配合面、基准面、受控面或单独量取的直径。
            if not (measure_priority(d)[0] or geo[dest][idx][1] == "c"):
                continue
            approved.append((measure_priority(d), source, i, root, ids, val, a, d))

    scales = {k: views[k]["scale"] for k in geo}
    layout = None
    done = set()
    # 旧符号与已登记的工艺面冲突，且剖面无真实拓扑邻接。只生成独立修复建议，
    # 不混入需要两端拓扑相同的 place_finishes 写入清单。
    counts = Counter(t[3] for t in conflicts)
    for source, i, actual, f, val, a in conflicts:
        if (counts[f] != 1 or assigned[f] or not _same_grade(requirements.get(f, val),val)
                or fs[f]["code"][0] != _PLANE):
            continue
        opts = [d for d in measures.get(f, ()) if
                _context(views[d["view"]]) == _context(views[source[0]]) and
                views[d["view"]].get("type") == 2 and
                -2 in adj[d["view"]].get(d["edge"], ())]
        if len({(d["view"], d["edge"]) for d in opts}) != 1:
            continue
        d = opts[0]
        k, j = d["view"], d["edge"]
        g = geo[k][j]
        if layout is None:
            layout = Layout(annotations, geo, scales, exclusions, details=details)
        height = a["text"][0][4]
        chosen = _linear_site(g, views[k], fs[f], d["witness"], k, {d["dimension"]},
                              layout, source, height, a["text"][0][0])
        if not chosen:
            chosen = _on_contour(g, views[k], fs[f], d, layout, source, height, a["text"][0][0])
        if chosen and in_bounds(chosen[1]):
            site, box, _ = chosen
            site.update(view=k, edge=j, face=f, dimension=d["dimension"])
            rebindings.append(dict(source=source, edge=i, actual_face=actual, faces=[f],
                                   ra=a["text"][0][0], sites=[site]))
            layout.rects.append((source, box))
    for _, source, i, root, ids, val, a, d in sorted(
            approved, key=lambda z: (z[0], -float(z[5])), reverse=True):
        if source in done:
            continue
        if layout is None:
            layout = Layout(annotations, geo, scales, exclusions, details=details)
        k, j = d["view"], d["edge"]
        g, v = geo[k][j], views[k]
        height = a["text"][0][4]
        if not isfinite(height) or not 1.5 <= height <= 10:
            continue
        if g[1] == "c":
            chosen = _round_site(g, v, layout, source, height, a["text"][0][0])
        else:
            names = {t["dimension"] for t in measures[root] if t["view"] == k}
            chosen = _linear_site(g, v, fs[root], d["witness"], k, names,
                                  layout, source, height, a["text"][0][0])
        if chosen is None or not in_bounds(chosen[1]):
            continue
        site, box, ray = chosen
        site.update(view=k, edge=j, face=root, dimension=d["dimension"])
        if len(ids)>1 and not all(any(identify(k,t)==f and
                reaches({'p':site['xy']},g,h,_axis(g)) for t,h in geo[k].items()
                if track(k,t)==track(k,j)) for f in ids):
            continue
        if k in (details or {}):
            cx, cy, radius = details[k]
            if dist(site.get("point", site["xy"]), (cx, cy)) >= radius-.5:
                continue
        plans.append(dict(source=source, edge=i, faces=ids, ra=a["text"][0][0], sites=[site]))
        layout.rects.append((source, box))
        if ray:
            layout.add(source, "l", ray)
        done.add(source)

    for source in sorted({row[1] for row in approved} - done):
        review.append(dict(source=source, reason="no_clear_site"))
    missing = requirements.keys()-assigned.keys()-reserved
    tasks = []
    visible = defaultdict(list)
    measured_section = control_edges | {(d["view"], d["edge"]) for f in valid for d in measures.get(f, ())}
    if missing:
        for k, edges in geo.items():
            if views[k].get("type") == 3 and k not in (details or {}):
                continue
            for j, edge in edges.items():
                if (valid.isdisjoint(adj[k].get(j, ())) and
                        not (views[k].get("type") in (2, 3) and (k, j) in measured_section)):
                    continue
                f = identify(k, j)
                if f not in valid:
                    continue
                measured = [d for d in measures.get(f, ()) if d["view"] == k and d["edge"] == j]
                d = max(measured, key=lambda d: d["precision"], default=None)
                length = (dist(edge[2:4], edge[4:6]) if edge[1] == "l" else
                          radians(edge[5])*views[k]["scale"]*edge[4]*.5)
                # Opposite generators of the very same cylinder can carry the
                # same requirement. Prefer upright, straight-on material sides
                # before reaching for a circular edge or turning the symbol.
                n=_axis(edge)
                sign=_sign(edge,views[k],fs[f]) if n is not None else None
                pose=2 if sign and (n==1)==(sign>0) else 1 if sign else 0
                rank = (bool(d), bool(d and d["precision"]), (k,j) in control_edges, bool(controls.get(f)), pose, length)
                visible[f].append((rank, k, j, d))

    available={f:{track(k,j) for _,k,j,_ in choices if track(k,j) is not None}
               for f,choices in visible.items()}
    destinations={p["source"]:(p["sites"][0]["view"],p["sites"][0]["edge"]) for p in plans}

    def same_series(f,other):
        return (other in valid and same_process(f,other) and
                _same_grade(requirements[f],requirements[other]))

    def common_tracks(ids):
        return set.intersection(*(available.get(i,set()) for i in ids))

    def can_share(f, source, edge, root, ids, value, mark):
        if (source in groups or not _same_grade(value,requirements[f]) or
                not same_series(f,root) or mark.get("leader") or type(edge) is not int
                or assigned[root]!=1):
            return False
        if source in destinations:return False
        k,j=source[0],edge
        line=track(k,j)
        return (line is not None and line in common_tracks([*ids,f]) and
                any(v==k and track(k,t)==line and reaches(mark,geo[k][j],geo[k][t],line[1])
                    for _,v,t,_ in visible[f]))

    for f in sorted(missing, key=lambda i:(i not in priority,i)):
        if f not in fs or f not in valid:
            review.append(dict(face=f, reason="missing_face" if f not in fs else "invalid_grade"))
            continue
        if f in stock:
            review.append(dict(face=f, reason="stock_finish_conflict"))
            continue
        if not visible[f]:
            review.append(dict(face=f, reason="no_verified_edge"))
            continue
        # 同工序、同分类、同方向共面且在本件可见于同一投影。工艺不同不合并。
        # 原生符号只能直接附着一条代表边。复跑时用同一判据还原该符号已覆盖的面。
        covered = [item[3] for item in symbols if can_share(f,*item)]
        if len(covered) == 1:
            covered[0].append(f)
            covered[0].sort()
            continue
        if covered:
            review.append(dict(face=f, reason="ambiguous_series"))
            continue
        row = next((ids for ids in tasks if same_series(f,ids[0]) and common_tracks([*ids,f])), None)
        if row is None:
            tasks.append([f])
        else:
            row.append(f)
    for ids in tasks:
        if layout is None:
            layout = Layout(annotations, geo, scales, exclusions, details=details)
        shared=common_tracks(ids) if len(ids)>1 else None
        options = [(rank, f, k, j, d) for f in ids for rank, k, j, d in visible[f]
                   if shared is None or track(k,j) in shared]
        contexts = {_context(views[k]) for _, _, k, _, _ in options}
        if len(contexts) != 1:
            review.append(dict(faces=ids, reason="mixed_models"))
            continue
        for _, f, k, j, d in sorted(options, key=lambda x: x[0], reverse=True):
            g, v = geo[k][j], views[k]
            source = ("new_surface", f)
            label = "Ra "+requirements[f] if explicit_ra else ""
            if g[1] == "c":
                chosen = _round_site(g, v, layout, source, height_mm, label)
            else:
                chosen = None
                if d:
                    names = {t["dimension"] for t in measures[f] if t["view"] == k}
                    chosen = _linear_site(g, v, fs[f], d["witness"], k, names, layout, source, height_mm, label)
                if not chosen:
                    chosen = _extend(g, v, fs[f], layout, source, height_mm, label)
                if not chosen:
                    mark = d or dict(view=k, edge=j, dimension=None)
                    chosen = _on_contour(g, v, fs[f], mark, layout, source, height_mm, label)
            if not chosen or not in_bounds(chosen[1]):
                continue
            site, box, ray = chosen
            if k in (details or {}):
                cx, cy, radius = details[k]
                if dist(site.get("point", site["xy"]), (cx, cy)) >= radius-.5:
                    continue
            if len(ids)>1:
                shared_site=span(options,geo,track,k,j,site,layout)
                if not shared_site:continue
                (_, f, k, j, d),ray=shared_site
                site['length']=dist(ray[:2],ray[2:4])
            site.update(view=k, edge=j, face=f, faces=ids, ra=requirements[f],
                        dimension=d["dimension"] if d else None,
                        section_trace=f not in adj[k].get(j, ()))
            additions.append(site)
            layout.rects.append((source, box))
            if ray:
                layout.add(source, "l", ray)
            break
        else:
            if len(ids)>1:
                # Split once if there is no clear continuous line across the set.
                tasks.extend([[f] for f in ids])
            else:
                review.append(dict(faces=ids, reason="no_clear_site"))
    existing = {d["face"] for d in datums}
    important = priority if scoped else {f for f in machined-drilled if f in controls or
                 any(d["precision"] for d in measures.get(f, ()))}
    candidates = [dict(face=f, area=fs[f]["code"][1], controls=controls.get(f, []),
                       dimensions=[(d["view"], d["dimension"]) for d in measures[f]])
                  for f in sorted(important-existing)
                  if measures.get(f) and fs[f]["code"][0] == _PLANE]
    candidates.sort(key=lambda c: (bool(c["controls"]), len(c["dimensions"]), c["area"]),
                    reverse=True)
    mapped = [dict(source=src, edge=i, face=f, faces=ids, ra=ra)
              for src, i, f, ids, ra, _ in symbols]
    from finish_tracks import receipt
    from finish_direction import outward,issue
    native_checks=[]
    directions=[]
    direct_checks=[]
    unproven=set()
    for row,(src,i,base_face,ids,_,mark) in zip(mapped,symbols):
        if len(mark.get('targets',()))>1:row['edges']=list(mark['targets'])
        k=src[0]
        if (base_face in fs and type(i) is int and len(mark.get('targets',()))==1
                and identify(k,i)==base_face and assigned[base_face]==1):
            direction=outward(geo[k][i],views[k],fs[base_face])
            native='sf_angle' in mark
            leader=bool(mark.get('leader'))
            if direction:
                record=dict(view=views[k].get('name',k),name=src[1],direction=direction)
                problem=None
                if not leader and native:
                    text=mark['text'][0]
                    problem=issue(direction,mark['p'],mark['sf_angle'],text[5] if len(text)>5 else None)
                    if problem:
                        unproven.update(ids)
                        review.append(dict(source=src,reason=problem,faces=list(ids)))
                    else:direct_checks.append(record)
                if (len(ids)==1 and src not in groups and base_face in machined
                        and _same_grade(requirements.get(base_face,row['ra']),row['ra'])
                        and (leader or problem)):
                    directions.append(dict(source=src,edge=i,direction=direction,repair=problem))
            elif native and not leader and fs[base_face]['code'][0] in (_PLANE,_CYL):
                unproven.update(ids)
                review.append(dict(source=src,reason='unknown_finish_side',faces=list(ids)))
        if len(ids)>1 and src not in groups and mark.get('process'):
            proof=receipt(k,mark,i,ids,identify,geo[k],views[k].get('name',k))
            if proof:native_checks.append(proof)
            else:
                unproven.update(ids)
                review.append(dict(source=src,reason='incomplete_finish_track',faces=list(ids)))
    # Count covered faces independently of symbol count. A proposal is not a
    # verified annotation. Only a subsequent native readback can close the gap.
    by_face=defaultdict(list)
    for row in mapped:
        for f in row["faces"]:
            by_face[f].append(row["ra"])
    resolved={i for i,values in by_face.items() if i in valid and i in machined
              and len(values)==1 and _same_grade(values[0],requirements[i])}
    # The captured visible track must survive its own proof before a
    # multi-face mark is credited, even if its nominal grade matches.
    resolved.difference_update(unproven)
    pending=set(requirements)-resolved
    proposed={f for site in additions for f in site["faces"]}
    coverage=dict(required=sorted(requirements),verified=sorted(resolved),planned=sorted(proposed),
                  outstanding=sorted(pending),unplanned=sorted(pending-proposed))
    return dict(finishes=plans, rebindings=rebindings, additions=additions, coverage=coverage,
                finish_directions=directions,direct_finishes=direct_checks,
                datums=datums, datum_candidates=candidates,
                machined=sorted(machined), important=sorted(important), symbols=mapped, shared_finishes=native_checks,
                measurements={f: rows for f, rows in measures.items() if rows},
                review=review, stats=dict(light=len(light), wizard_faces=len(drilled),
                    machined=len(machined), important=len(important), symbols=len(marks),
                    identified=len(symbols), moves=len(plans), rebindings=len(rebindings),
                    additions=len(additions),
                    review=len(review),
                    datums=len(datums), resolved_datums=sum(x["face"] is not None for x in datums)))
