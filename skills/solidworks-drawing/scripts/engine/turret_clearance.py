"""孔标注和直径尺寸的整图避让。输入为原生尺寸读回记录，单位为图纸毫米。

仅改变文字和尺寸线位置，保持原视图、原孔口、标注方向、实测值及引线形式。
必要时将挡住长孔标注的相邻平行尺寸链一起外移。无唯一孔口或安全位置则不动。
"""
from collections import defaultdict
from copy import deepcopy
from math import atan2, ceil, dist, hypot, isfinite, pi, radians

from sheet_layout import Layout, bounds, crosses, inside, overlap


def _union(boxes):
    x, y, u, v = zip(*boxes)
    return min(x), min(y), max(u), max(v)


def _pad(box, gap):
    x, y, u, v = box
    return x-gap, y-gap, u+gap, v+gap


def _shift(l, dx, dy):
    return l[0]+dx, l[1]+dy, l[2]+dx, l[3]+dy


def _boxes(a, pad=.35):
    return [bounds(t, 4, pad=pad) for t in a["text"] if t[0].strip()]


def canonical_leader(row):
    """原生凭证会把线段按坐标排序。只在肩线和斜引线的公共端唯一时还原方向。"""
    ls = row.get('line',())
    if len(ls)!=2 or row.get('type') not in (5,6):
        return ls
    bars = [l for l in ls if abs(l[1]-l[3])<.002]
    if len(bars)!=1:
        return ls
    bar, = bars
    ray = next(l for l in ls if l is not bar)
    options = [(p,q) for p in (ray,ray[2:]+ray[:2]) for q in (bar,bar[2:]+bar[:2])
               if dist(p[2:],q[:2])<.01]
    if len(options)==1:
        return list(options[0])
    return ls


def bind_half_arcs(data, refs, call):
    """Only referenced semicircles need two extra edge queries, once per batch.

    Endpoints and sweep alone cannot distinguish opposite halves. Work from
    the original trimmed edge, never from the current (possibly misplaced)
    arrow. The result lives only as long as this view scan.
    """
    from turret_scan import _projector
    from trimmed_arc import middle
    for k,meta in data.views.items():
        meta.pop('half_mids',None)
        sources={i for row in refs.get(k,{}).values() for i in row if type(i) is int}
        for i in sorted(sources):
            g=data.G[k].get(i)
            if (not g or len(g)!=10 or g[1]!='c' or abs(abs(g[5])-180.)>.0005
                    or any(abs(p[2]-g[6])>.001 for p in g[7:9])):
                continue
            if not data.E.get(k,{}).get(i):continue
            edge=data.E[k][i]
            try:
                curve=call(edge.GetCurve)
                params=call(curve.CircleParams)
                cp=call(edge.GetCurveParams3)
                sweep=abs(call(cp.UMaxValue)-call(cp.UMinValue))
                if abs(sweep-pi)>1.e-5 or not params:continue
                p,q=call(cp.StartPoint),call(cp.EndPoint)
                mid=middle(edge,params,p,q,sweep)
                if mid is None:continue
                project=_projector(meta['mat'])
                if (abs(params[-1]*2000-g[4])>.0005 or
                    dist([v*1000 for v in params[:3]],g[9])>.0005 or
                    min(max(dist(project(a),b) for a,b in zip(points,g[7:9]))
                        for points in ((p,q),(q,p)))>.0005):continue
                meta.setdefault('half_mids',{})[i]=project(mid)
            except Exception as exc:
                if not isinstance(exc,(TypeError,AttributeError,ValueError,ArithmeticError)) and type(exc).__name__ not in ('com_error','COMError'):
                    raise


def _half_start(g,mids,center,radius,tip):
    p=(mids or {}).get(g[0])
    if (not p or len(p)!=3 or not all(map(isfinite,p)) or abs(p[2]-g[6])>.001 or
            abs(dist(p[:2],center)-radius)>.001 or
            abs(dist(g[7],g[8])-2*radius)>.002 or
            any(abs(dist(p,end)-radius*2**.5)>.002 for end in g[7:9])):
        return
    a=atan2(p[1]-center[1],p[0]-center[0])-pi/2
    t=(atan2(tip[1]-center[1],tip[0]-center[0])-a)%(2*pi)
    if 0<t<pi and min(t,pi-t)*radius>.01:return a


def _arrow(row, edges, scale, support, matrix=None, half_mids=None):
    """从实测圆和投影箭头还原。不能从同心圆、相邻同径孔或剖切截圆借半径。"""
    lines = canonical_leader(row)
    radial = row.get("type") == 5
    if (row["t"] != 4 or row.get("type") not in (5, 6) or row.get("over") or row.get("ref")
            or len(lines) not in (2, 3) or not row.get("text")
            or not all(abs(t[5] % pi) < .0001 or abs(t[5] % pi-pi) < .0001
                       for t in row["text"])):
        return
    ray, bar = lines[0], lines[-1]
    if abs(bar[1]-bar[3]) > .001 or dist(ray[2:], bar[:2]) > .015:
        return
    tip, elbow = ray[:2], ray[2:]
    candidates = []
    indices = edges if support is None else [i for i in support if type(i) is int]
    for i in indices:
        g = edges.get(i)
        if not g or g[1] != "c" or g[0] != i or len(g) < 9 or g[10:11]==['projected']:
            continue
        if matrix is not None:
            if len(matrix) < 13 or len(g) < 10 or abs(matrix[12]-scale) > 1e-7:
                continue
            xyz = [matrix[t+9]*1000+scale*sum(x*u for x, u in zip(g[9], matrix[t:9:3]))
                   for t in range(3)]
            if dist(xyz, (g[2], g[3], g[6])) > .015:
                continue
        center, radius = tuple(g[2:4]), g[4]*scale/2
        if radius <= 0 or abs(row.get("value", 0)*(2 if radial else 1)-g[4]) > .02:
            continue
        if any(abs(dist(center, p[:2])-radius) > .01 or abs(p[2]-g[6]) > .01
               for p in g[7:9]):
            continue
        if abs(dist(tip, center)-radius) > .015 or dist(center, elbow) <= radius+2:
            continue
        if abs(dist(tip, elbow)+radius-dist(center, elbow)) > .001:
            continue
        sweep = radians(g[5])
        if sweep < 2*pi-.0001:
            if abs(abs(sweep)-pi)<.00001:
                a=_half_start(g,half_mids,center,radius,tip)
                if a is None:continue
                sweep=pi
            else:
                if sweep<=0:continue
                a, b = [atan2(p[1]-center[1], p[0]-center[0]) for p in g[7:9]]
                if abs((b-a) % (2*pi)-sweep) > .0001:
                    if abs((a-b) % (2*pi)-sweep) > .0001:
                        continue
                    a = b
        else:
            a = 0.
        if len(lines) == 3:
            back = lines[1]
            limit = 0 if radial else radius
            if (dist(tip, back[2:]) > .015 or abs(dist(back[:2], center)-limit) > .015
                    or abs(dist(back[:2], tip)-radius-limit) > .02):
                continue
        candidates.append((i, center, radius, a, sweep))
    # 原生分布圆是视图内的草图对象。由关联尺寸和实测径向箭头反求圆心，
    # 仅用于同侧排版，不重选或重建该尺寸。
    if (support == [["obj", 1]] and not row.get("hole") and len(lines) == 2
            and row.get("value", 0) > 0 and dist(tip, elbow) > 2):
        radius = row["value"]*scale/2
        center = tuple(x+(x-u)*radius/dist(tip, elbow) for x, u in zip(tip, elbow))
        candidates.append((None, center, radius, 0., 2*pi))
    if len(candidates) != 1:
        return
    edge, center, radius, start, sweep = candidates[0]
    spans = _boxes(row, .62)
    if not spans:
        return
    spans.append(_pad((min(bar[0], bar[2]), bar[1], max(bar[0], bar[2]), bar[3]), .34))
    # 几乎竖直时，折点的微小舍入误差不能决定文字朝向，沿水平肩线判断。
    direction = elbow[0]-center[0]
    if abs(direction) < .3:
        direction = bar[2]-bar[0]
    return dict(edge=edge, center=center, radius=radius, start=start, sweep=sweep, radial=radial,
                bar=bar,ray=ray,
                side=1 if direction > 0 else -1, footprint=_union(spans))


def _pose(row, info, x, y):
    ox, oy = row["p"][:2]
    dx, dy = x-ox, y-oy
    cx, cy = info["center"]
    radius = info["radius"]
    bar = _shift(info.get('bar',row["line"][-1]), dx, dy)
    u, v = bar[0]-cx, bar[1]-cy
    length = hypot(u, v)
    if info["side"]*u < -.001 or length < radius+2:
        return
    ratio = radius/length
    if info["sweep"] < 2*pi-.0001:
        t = (atan2(v, u)-info["start"]) % (2*pi)
        if not 0 < t < info["sweep"] or min(t, info["sweep"]-t)*radius < .45:
            return
    tip = info.get('tip',(cx+u*ratio, cy+v*ratio))
    detail = info.get("detail")
    if detail and dist(tip, detail[:2]) > detail[2]-.3:
        return
    ray = tip+bar[:2]
    lines = [ray]
    if len(row["line"]) == 3:
        tail = (cx, cy) if info["radial"] else (cx-u*ratio, cy-v*ratio)
        lines.append(tail+tip)
    lines.append(bar)
    return _shift(info["footprint"], dx, dy), lines


def _linear(row):
    """仅处理具有明确界线起点和单条尺寸线的普通正交尺寸。"""
    lines = row.get("line", ())
    if (row["t"] != 4 or row.get("type") not in (2, 11, 12)
            or row.get("over") or row.get("ref") or not row.get("text")
            or len(lines) not in (2, 3)):
        return
    for n in (0, 1):
        c = row["p"][n]
        main = lines[-1]
        if any(abs(main[t]-c) > .01 for t in (n, n+2)):
            continue
        low, high = sorted((main[1-n], main[3-n]))
        if high-low < 12 or not low < row["p"][1-n] < high:
            continue
        side = 1 if lines[0][n] < c else -1
        if all(abs(l[1-n]-l[3-n]) < .005 and (c-l[n])*side > .1
               and -.02 <= (l[n+2]-c)*side < 4 for l in lines[:-1]):
            return dict(n=n, c=c, low=low, high=high, side=side)


def _line_pose(row, lane, coordinate, along):
    n = lane["n"]
    delta = coordinate-lane["c"]
    xy = (coordinate, along) if n == 0 else (along, coordinate)
    x, y = row["p"][:2]
    boxes = [_shift(b, xy[0]-x, xy[1]-y) for b in _boxes(row, .42)]
    lines = [list(l) for l in row["line"]]
    for line in lines:
        line[n+2] += delta
    lines[-1][n] += delta
    return xy, _union(boxes), lines


class _Index:
    def __init__(self, annotations, edges, views, exclusions, details, static=None):
        self.static = static or Layout({}, edges, {k: views[k]["scale"] for k in edges},
                                       details=details)
        self.layout = Layout(annotations, {}, {}, exclusions)
        self.index = defaultdict(list)
        self.rects = self.layout.rects
        for i, (_, box) in enumerate(self.rects):
            for cell in self.layout.cells(box):
                self.index[cell].append(i)

    def rects_near(self, box):
        return [self.rects[i] for i in {j for cell in self.layout.cells(box)
                                         for j in self.index[cell]}]

    def hit(self, box, ignore):
        hits = {key for key, b in self.rects_near(box)
                if key not in ignore and overlap(b, box)}
        hits.update(key for key, _, l in self.layout.near(box)
                    if key not in ignore and inside(l, box))
        hits.update(key for key, _, l in self.static.near(box) if inside(l, box))
        return hits

    def crosses_text(self, line, ignore):
        return any(key not in ignore and inside(line, box)
                   for key, box in self.rects_near(line))

    def score(self, lines, ignore):
        outline = set()
        dimensions = set()
        for line in lines:
            for key, role, seg in self.layout.near(line)+self.static.near(line):
                if key in ignore or not crosses(line, seg):
                    continue
                if role == "e":
                    outline.add(key)
                else:
                    dimensions.add(tuple(seg))
        return len(dimensions), len(outline)


def _coord(box, n, side):
    return box[n+2] if side > 0 else box[n]


def _intersects(a, b):
    return max(a["low"], b["low"]) < min(a["high"], b["high"])+.05


def _chain(rows, lanes, blockers, box, index, omit, rays, limits):
    """缺少文字留白时，把同向平行尺寸链按原顺序推开，保留原尺寸间隔和等位。"""
    first = lanes[next(iter(blockers))]
    n, side = first["n"], first["side"]
    eligible = {key: l for key, l in lanes.items()
                if key[0] == omit[0] and l["n"] == n and l["side"] == side}
    if not blockers <= eligible.keys():
        return
    # 界线本身穿过标注时，向外延长不会解决问题。
    if any(inside(l, box) for key in blockers for l in rows[key]["line"][:-1]):
        return
    group = dict.fromkeys(blockers)
    boundary = side*ceil((side*_coord(box, n, side)+.85)*2)/2
    for key in blockers:
        lane = lanes[key]
        group[key] = max(0., side*(boundary-lane["c"]))
    for _ in range(len(eligible)+1):
        changed = False
        for key, delta in list(group.items()):
            if delta > 40:
                return
            lane = lanes[key]
            for other, nxt in eligible.items():
                gap = (nxt["c"]-lane["c"])*side
                if other == key or gap < -.01 or not _intersects(lane, nxt):
                    continue
                need = delta if gap < .01 else delta+min(gap, 8.)-gap
                if need > max(0., group.get(other, 0.))+.01:
                    group[other] = need
                    changed = True
        if not changed:
            break
    else:
        return
    if len(group) > 10:
        return
    ignore = set(group) | {omit}
    poses = {}
    for key in sorted(group, key=lambda k: side*lanes[k]["c"]):
        row, lane = rows[key], lanes[key]
        c = lane["c"]+side*group[key]
        mid = (lane["low"]+lane["high"])*.5
        origin = row["p"][1-n]
        offsets = [origin, mid]
        for t in range(1, 16):
            offsets.extend((origin+t, origin-t))
        for along in offsets:
            xy, b, lines = _line_pose(row, lane, c, along)
            if b[1-n] < lane["low"]+1 or b[3-n] > lane["high"]-1:
                continue
            if limits and not _within(b, limits):
                continue
            if overlap(box, b) or any(inside(seg, box) for seg in lines):
                continue
            if any(inside(seg, b) for seg in rays) or index.hit(b, ignore):
                continue
            # 已有界线的原段保持不动，仅检查新延长的部分，原有干涉由相应标注单独处理。
            extensions = [tuple(l[2:])+tuple(new[2:])
                          for l, new in zip(row["line"][:-1], lines[:-1])]
            if any(index.crosses_text(seg, ignore) for seg in [lines[-1], *extensions]):
                continue
            if any(overlap(b, old) or any(inside(z, b) for z in other)
                   or any(inside(z, old) for z in lines) for _, old, other in poses.values()):
                continue
            poses[key] = xy, b, lines
            break
        else:
            return
    return poses


def _within(box, limits):
    return (limits[0] <= box[0] and limits[1] <= box[1] and
            limits[2] >= box[2] and limits[3] >= box[3])


def _distances(step, extent):
    top = int(extent/step)
    return sorted(((i*step, j*step) for i in range(-top, top+1)
                   for j in range(-top, top+1) if i*i+j*j <= top*top),
                  key=lambda p: (round(hypot(*p), 5), abs(p[0]), -p[1]))


def _concentric(rows, infos, pair, index, limits):
    """两条同心弧的单向直径引线共同选一排，避免后放的符号挤占前者的落点。"""
    ignore = set(pair)
    ordered = sorted(pair, key=lambda key: rows[key]["p"][0])
    for key in ordered:
        row, info = rows[key], infos[key]
        base = _pose(row, info, *row["p"][:2])
        if base and not index.hit(base[0], {key}) and not index.crosses_text(base[1][0], {key}):
            return
    y0 = sum(rows[key]["p"][1] for key in pair)*.5
    start = round(2*y0)
    best = None
    for j in sorted(range(start-44, start+45), key=lambda j: abs(j-start)):
        y = j*.5
        if best and 2*abs(y-y0) > best[0]:
            break
        options = []
        for key in ordered:
            row, info = rows[key], infos[key]
            choices = []
            center = round(row["p"][0]*2)
            for z in range(center-54, center+55):
                x = z*.5
                site = _pose(row, info, x, y)
                if not site:
                    continue
                box, lines = site
                if limits and not _within(box, limits):
                    continue
                if index.hit(box, ignore) or index.crosses_text(lines[0], ignore):
                    continue
                labels, outlines = index.score(lines[:-1], ignore)
                score = dist((x, y), row["p"][:2])+6*labels+.7*outlines
                choices.append((score, box, lines, x))
            if not choices:
                break
            options.append(sorted(choices))
        if len(options) != 2:
            continue
        for cost, b, ls, x in options[0]:
            if best and cost+options[1][0][0] >= best[0]:
                break
            for cost2, b2, ls2, x2 in options[1]:
                if best and cost+cost2 >= best[0]:
                    break
                if (b[2]+1 >= b2[0] or inside(ls[0], b2) or inside(ls2[0], b)
                        or crosses(ls[0], ls2[0])):
                    continue
                best = cost+cost2, [(x, y, ls), (x2, y, ls2)]
    if best:
        return [dict(view=k[0], name=k[1], kind="diameter", xy=(x, y), line=lines,
                     edge=infos[k]["edge"], point=lines[0][:2],
                     before=len(index.hit(infos[k]["footprint"], {k})), after=0)
                for k, (x, y, lines) in zip(ordered, best[1])]


def _joined(row, symbols):
    """原生位置度框与尺寸共用一条引线，不能独立移动其中一半。"""
    end = row["line"][-1][2:]
    return any(d["t"] in (2, 5) and any(inside(line, _pad((*end, *end), .03))
               for line in d.get("line", ())) for d in symbols)


def _search(rows, index, key, info, lanes, limits, offsets):
    row = rows[key]
    x, y = row["p"][:2]
    base = _pose(row, info, x, y)
    original, lines = base if base else (info["footprint"], row["line"])
    ignore = {key}
    before = index.hit(original, ignore)
    if base and not before and not any(index.crosses_text(l, ignore) for l in lines[:-1]) and (
            not limits or _within(original, limits)):
        return None, None
    best = None
    for dx, dy in offsets:
        distance = hypot(dx, dy)
        if best and distance > best[0]+.01:
            break
        pose = _pose(row, info, x+dx, y+dy)
        if not pose:
            continue
        box, lines = pose
        if limits and not _within(box, limits):
            continue
        hits = index.hit(box, ignore)
        if not hits <= lanes.keys():
            continue
        adjusted = {}
        if hits:
            if best and distance+7 >= best[0]:
                continue
            adjusted = _chain(rows, lanes, hits, box, index, key, lines, limits)
            if not adjusted:
                continue
        omit = ignore | adjusted.keys()
        if any(index.crosses_text(l, omit) for l in lines[:-1]):
            continue
        labels, contours = index.score(lines[:-1], omit)
        labels += sum(1 for _, _, ls in adjusted.values() for l in ls if crosses(l, lines[0]))
        length = dist(lines[0][:2], lines[0][2:])
        shift = sum(dist(rows[w]["p"][:2], p) for w, (p, _, _) in adjusted.items())
        cost = (distance+.2*abs(dx)+.10*length+3.5*labels+.17*contours+
                (5.+len(adjusted)+.13*shift if adjusted else 0.))
        if best is None or cost < best[0]:
            best = cost, (x+dx, y+dy), lines, adjusted
    if not best:
        return "no_clear_site", None
    _, xy, lines, adjusted = best
    moves = [dict(view=k, name=n, kind="linear", xy=p, line=ls)
             for (k, n), (p, _, ls) in adjusted.items()]
    kind = "radius" if info["radial"] else "diameter"
    moves.append(dict(view=key[0], name=key[1], kind=kind, xy=xy, point=lines[0][:2],
                      edge=info["edge"], line=lines, before=len(before), after=0))
    return None, moves


def _apply(row, move):
    x, y = move["xy"]
    dx, dy = x-row["p"][0], y-row["p"][1]
    row["p"] = [x, y, *row["p"][2:]]
    row["line"] = [list(l) for l in move["line"]]
    if "side" in move:
        row["side"] = move["side"]
    if "sector" in move:
        row.update(text=deepcopy(move["text"]), sector=dict(move["sector"]))
    else:
        row["text"] = [[t[0], t[1]+dx, t[2]+dy, *t[3:]] for t in row["text"]]


def project_moves(annotations, moves):
    """离线回放用于回归，正式出图仍以原生尺寸读回后的真实引线为准。"""
    copy = deepcopy(annotations)
    rows = {(k, r["n"]): r for k, ls in copy.items() for r in ls}
    for m in moves:
        _apply(rows[m["view"], m["name"]], m)
    return copy


def plan_dimensions(geometry, views, annotations, supports=None, *, targets=None,
                    exclusions=(), details=None, limits=None, step=1.):
    """按图纸毫米返回可应用于原生尺寸的 moves。targets 为可选 (视图, 名称) 列表。

    exclusions 为不能压住的区域列表，limits 为图框内界 (左,下,右,上)。
    自动模式仅对文字或标注线受遮挡的尺寸动手。保持同侧，优先局部小位移。
    """
    if not .5 <= step <= 3:
        raise ValueError("候选间距应为 0.5 至 3 毫米")
    ann = deepcopy(annotations)
    for seq in ann.values():
        for row in seq:
            if row.get('line') and row.get('type') in (5,6):
                row['line'] = canonical_leader(row)
    rows = {(k, d["n"]): d for k, ls in ann.items() for d in ls}
    geo = {k: ({int(i): g for i, g in ls.items()} if isinstance(ls, dict)
               else {g[0]: g for g in ls}) for k, ls in geometry.items() if k in views}
    selected = (list(dict.fromkeys(tuple(t) for t in targets)) if targets is not None else
                [key for key, row in rows.items() if key[0] in geo and row["t"] == 4 and
                 row.get("type") in (5, 6) and not row.get("ref") and not row.get("over")])
    blocked = []
    candidates = {}
    attached = []
    arcs = defaultdict(list)
    for k, name in selected:
        row = rows.get((k, name))
        support = None if supports is None else supports.get(k, {}).get(name, [])
        info = (_arrow(row, geo[k], views[k]["scale"], support, views[k].get("mat"),views[k].get("half_mids"))
                if row and k in geo else None)
        if info is None:
            blocked.append(dict(view=k, name=name, reason="unverified_arrow"))
        elif _joined(row, ann[k]):
            attached.append((k, name))
        else:
            info["detail"] = (details or {}).get(k)
            candidates[k, name] = info
            if not info["radial"] and info["sweep"] < 2*pi-.0001 and len(row["line"]) == 2:
                arcs[k, tuple(round(x, 4) for x in info["center"]), info["side"]].append((k, name))
    moves = {}
    index = None
    offsets = None
    static = Layout({}, geo, {k: views[k]["scale"] for k in geo}, details=details)
    for pair in arcs.values():
        if len(pair) != 2:
            continue
        index = _Index(ann, geo, views, exclusions, details, static)
        for move in _concentric(rows, candidates, pair, index, limits) or []:
            key = move["view"], move["name"]
            _apply(rows[key], move)
            moves[key] = move
    index = None
    for key, info in sorted(candidates.items(),
                            key=lambda item: item[1]["footprint"][0]-item[1]["footprint"][2]):
        if key in moves:
            continue
        if index is None:
            index = _Index(ann, geo, views, exclusions, details, static)
            lanes = {k: value for k, row in rows.items() if (value := _linear(row))}
        if offsets is None:
            offsets = _distances(step, 42.)
        reason, chosen = _search(rows, index, key, info, lanes, limits, offsets)
        if reason:
            blocked.append(dict(view=key[0], name=key[1], reason=reason))
        if chosen:
            for move in chosen:
                dest = move["view"], move["name"]
                _apply(rows[dest], move)
                moves[dest] = move
            index = None
    changes = list(moves.values())
    return dict(moves=changes, unresolved=blocked, attached=attached, stats=dict(
        scanned=len(selected), verified=len(candidates)+len(attached),
        attached=len(attached), unresolved=len(blocked),
        diameters=sum(x["kind"] == "diameter" for x in changes),
        radii=sum(x["kind"] == "radius" for x in changes),
        linear=sum(x["kind"] == "linear" for x in changes)))
