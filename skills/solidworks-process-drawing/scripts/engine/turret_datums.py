"""用三维面、实际孔口拓扑和孔向导数据推断支承/定位候选，单位为毫米。

不读取工程图，不按特征名称、面号、世界轴或面色选基准。A 是四块支承面；
A1 是有成对挡肩的一排，A2 是对侧。B 为靠 A2 的内侧肩，B_opposite 是
远侧肩（并非远侧肩的背面）。C 仅在有独立分段配合证据时给出候选面号。
置信等级是几何证据的强弱，不等于装配基准审批或公差设定。
"""
from collections import Counter, defaultdict
from itertools import combinations
from math import atan2, dist, hypot, pi


_PLANE, _CYLINDER, _CONE = 4001, 4002, 4003
_PARALLEL = 1.-1.e-6


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _delta(p, q):
    return tuple(x-y for x, y in zip(p, q))


def _offset(p, u, t):
    return tuple(x+t*d for x, d in zip(p, u))


def _unit(p):
    length = hypot(*p)
    return tuple(x/length for x in p) if length > 1.e-10 else (0., 0., 0.)


def _cross(p, q):
    x, y, z = p
    u, v, w = q
    return y*w-z*v, z*u-x*w, x*v-y*u


def _rounded(p):
    return [round(x, 6) for x in p]


def _mid(box):
    return tuple((a+b)/2 for a, b in zip(box[:3], box[3:]))


def _normal(f):
    return _unit(f["props"][:3])


def _axis(f):
    return _unit(f["props"][3:6])


def _own(f):
    return f["code"][0]


def _box(f):
    return f["code"][2]


def _perp(p, u):
    """轴线上距原点最近的点，仅用于同轴聚类及报告。"""
    return _offset(p, u, -_dot(p, u))


def _sides(f, u, v, eps):
    """由空间包围盒和面内两方向还原长宽，允许坐标系置换及斜装。"""
    a, b = tuple(map(abs, u)), tuple(map(abs, v))
    ext = _delta(_box(f)[3:], _box(f)[:3])
    common = _dot(a, b)
    if abs(common) >= _PARALLEL:
        # 特定角度仅靠 AABB 不能区分长宽，保留上界，不反推精确挡面。
        return
    x = (_dot(ext, a)-common*_dot(ext, b))/(1-common**2)
    y = (_dot(ext, b)-common*_dot(ext, a))/(1-common**2)
    error = hypot(*(p-x*t-y*s for p, t, s in zip(ext, a, b)))
    if min(x, y) <= eps or error > max(4*eps, .02*max(x, y)):
        return
    return x, y


def _degenerate(f, u, v, width, eps):
    """两方向投影等长时，用已确认的肩面偏距与孔阵列复核另一条边。"""
    a, b = tuple(map(abs, u)), tuple(map(abs, v))
    if _dot(a, b) < _PARALLEL or width <= eps:
        return
    extent = _delta(_box(f)[3:], _box(f)[:3])
    length = _dot(extent, a)-width
    if length <= eps or f["code"][1] > (width+eps)*(length+eps):
        return
    return width, length


def _entry(f, cyl, eps):
    """孔轴与实际相邻端面的交点，复核投影方向、包围盒及圆柱终端。"""
    axis, normal = _axis(cyl), _normal(f)
    if abs(_dot(axis, normal)) < _PARALLEL:
        return
    base = cyl["props"][:3]
    p = _offset(base, normal, _dot(normal, _delta(_mid(_box(f)), base)))
    if any(not box[i]-eps <= p[i] <= box[i+3]+eps
           for box in (_box(f), _box(cyl)) for i in range(3)):
        return
    mid = _mid(_box(cyl))
    # 沿轴的中心由圆柱段本身确定，排除沿同一无限长轴线误配的另一层台阶。
    if _dot(normal, _delta(p, mid)) < -eps:
        return
    i = max(range(3), key=lambda j: abs(axis[j]))
    if abs(axis[i]) >= _PARALLEL and min(abs(_box(cyl)[k]-p[i]) for k in (i, i+3)) > eps:
        return
    return p


def _annular_step(cyl, face, by_radius, fs, eps):
    """部分导出只登记小径一侧。由完整环形台阶的面积、共轴及端面补齐大径。"""
    if _own(face) != _PLANE:
        return
    n, plane_center = _normal(face), _mid(_box(face))
    if (abs(_dot(n, _axis(cyl))) < _PARALLEL or
            hypot(*_perp(_delta(cyl["props"][:3], plane_center), n)) > eps):
        return
    r = cyl["props"][6]
    radius = (face["code"][1]/pi+r*r)**.5
    key = round(radius/eps)
    found = []
    for slot in (key-1, key, key+1):
        for i in by_radius.get(slot, ()):
            outer = fs[i]
            rp = outer["props"][6]
            if (rp <= r+eps or abs(rp-radius) > eps or abs(_dot(n, _axis(outer))) < _PARALLEL
                    or hypot(*_perp(_delta(outer["props"][:3], plane_center), n)) > eps):
                continue
            height = 2*_dot(_delta(_mid(_box(outer)), plane_center), n)
            if height > eps and abs(outer["code"][1]/(2*pi*rp)-height) <= eps:
                found.append(i)
    if len(found) == 1:
        return found[0]


def _topology(fs, bores, wizards, eps):
    by_feature = {int(i): w for w in wizards for i in w.get("codes", ())}
    adjacent = defaultdict(set)
    plane_holes = defaultdict(set)
    by_radius = defaultdict(list)
    for i, f in fs.items():
        if _own(f) == _CYLINDER and f.get("rev") and len(f.get("props") or ()) >= 7:
            by_radius[round(f["props"][6]/eps)].append(i)
    for key, pairs in bores.items():
        i = int(key)
        if i not in fs or _own(fs[i]) != _CYLINDER:
            continue
        for pair in pairs:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2 or i not in pair:
                continue
            j = pair[0] if pair[1] == i else pair[1]
            if j == i or j not in fs:
                continue
            adjacent[i].add(j)
            if _own(fs[j]) == _PLANE:
                plane_holes[j].add(i)
    entries = defaultdict(list)
    for face, holes in plane_holes.items():
        for i in sorted(holes):
            cyl = fs[i]
            if cyl.get("rev") is False or len(cyl.get("props") or []) < 7:
                continue
            p = _entry(fs[face], cyl, eps)
            if p is None:
                continue
            radius = cyl["props"][6]
            other = adjacent[i]-{face}
            path = []
            for j in other:
                for t in plane_holes.get(j, ()):
                    if (t == i or fs[t]["props"][6] <= radius+eps or
                            abs(_dot(_axis(cyl), _axis(fs[t]))) < _PARALLEL):
                        continue
                    if hypot(*_perp(_delta(fs[t]["props"][:3], p), _axis(cyl))) <= eps:
                        path.append(t)
            basis = "topology" if path else None
            if not path and len(other) == 1:
                t = _annular_step(cyl, fs[next(iter(other))], by_radius, fs, eps)
                if t is not None:
                    path, basis = [t], "annular_geometry"
            thread = by_feature.get(i, {}).get("ThreadDiameter") or 0.
            if thread and abs(thread-2*radius) > eps and thread > 2*radius:
                form = "tapped"
            elif path:
                form = "counterbored"
            elif any(_own(fs[j]) == _CONE for j in other):
                form = "drill"
            elif any(_own(fs[j]) == _PLANE for j in other):
                form = "open"
            else:
                form = "unknown"
            entries[face].append(dict(face=i, center=_rounded(p), diameter=round(2*radius, 6),
                                      kind=form, larger_steps=sorted(set(path)), step_basis=basis,
                                      thread_diameter=thread or None, other=sorted(other)))
    return entries, set(by_feature) | set(adjacent)


def _signature(entries, eps):
    """按孔对的规格和实测距离比较，允许某块缺少一对辅助孔。"""
    def key(e):
        return (e["kind"], round(e["diameter"]/eps))
    hist = Counter(key(e) for e in entries)
    pairs = Counter((*sorted([key(a), key(b)]), round(dist(a["center"], b["center"])/eps))
                    for a, b in combinations(entries, 2))
    return hist, pairs


def _similar(a, b):
    if not (a[0].keys() <= b[0].keys() or b[0].keys() <= a[0].keys()):
        return False
    for left, right in zip(a, b):
        count = sum((left & right).values())
        if count < .78*min(sum(left.values()), sum(right.values())):
            return False
    return True


def _pad_pair(entries, i, j, eps):
    """双排支承可能一排全用通孔，另一排将同一侧的两个孔改作螺纹孔。

    仅放宽同一矩形四角的工序差异。成对复现、孔距、长宽、剖面挡肩另行核实。
    """
    rows = [entries[i], entries[j]]
    if any(len(row) != 4 for row in rows):
        return False
    counts = [Counter(h["kind"] for h in row) for row in rows]
    if sorted(c.get("counterbored", 0) for c in counts) != [2, 4]:
        return False
    if sum(c.get("tapped", 0) for c in counts) != 2:
        return False
    common = [h["diameter"] for row in rows for h in row if h["kind"] == "counterbored"]
    if max(common)-min(common) > eps:
        return False
    lengths = [sorted(dist(a["center"], b["center"]) for a,b in combinations(row,2))
               for row in rows]
    if any(abs(x-y) > 2*eps for x,y in zip(*lengths)):
        return False
    for a,b,c,d,e,f in lengths:
        if max(abs(a-b), abs(c-d), abs(e-f), abs(hypot(a,c)-e)) > 2*eps:
            return False
    return True


def _clusters(fs, entries, eps):
    planes = []
    signatures = {}
    for i, holes in entries.items():
        if len(holes) < 4:
            continue
        normal, center = _normal(fs[i]), _mid(_box(fs[i]))
        if not any(hypot(*_cross(_delta(b["center"], a["center"]),
                                 _delta(c["center"], a["center"]))) > eps**2
                   for a, b, c in combinations(holes, 3)):
            continue
        signatures[i] = _signature(holes, eps)
        found = next((keys for n, p, keys in planes if _dot(normal, n) > _PARALLEL and
                      abs(_dot(n, _delta(center, p))) <= eps), None)
        if found is None:
            planes.append((normal, center, [i]))
        else:
            found.append(i)
    for n, p, group in planes:
        if len(group) < 4:
            continue
        compatible = {i: set() for i in group}
        for i, j in combinations(group, 2):
            if _similar(signatures[i], signatures[j]) or _pad_pair(entries,i,j,eps):
                compatible[i].add(j)
                compatible[j].add(i)
        for keys in combinations((i for i in group if len(compatible[i]) >= 3), 4):
            if all(j in compatible[i] for i, j in combinations(keys, 2)):
                yield n, _dot(n, p), keys


def _span(points, u):
    values = [_dot(p, u) for p in points]
    return min(values), max(values)


def _basis(fs, keys, normal, entries):
    # 孔中心的包络中点比偏心铸造轮廓的包围盒中心更稳定。
    trial = [_normal(f) for f in fs.values() if _own(f) == _PLANE]
    for i in keys:
        trial.extend(_unit(_delta(a["center"], b["center"]))
                     for a, b in combinations(entries[i], 2))
    saved = []
    for u in trial:
        if hypot(*u) < .9999 or abs(_dot(normal, u)) > 1.e-5:
            continue
        if any(abs(_dot(a, u)) > _PARALLEL for a in saved):
            continue
        saved.append(u)
        yield u, _unit(_cross(normal, u))


def _pattern(entries, keys, u, v, eps):
    centers = {}
    for i in keys:
        points = [t["center"] for t in entries[i]]
        low, high = _span(points, u)
        left, right = _span(points, v)
        if min(right-left, high-low) <= eps:
            return
        centers[i] = ((low+high)*.5, (left+right)*.5, high-low, right-left)
    order = sorted(keys, key=lambda i: centers[i][0])
    rows = [sorted(pair, key=lambda i: centers[i][1]) for pair in (order[:2], order[2:])]
    a, b, c, d = (centers[i] for pair in rows for i in pair)
    du, dv = ((c[0]+d[0]-a[0]-b[0])*.5, (b[1]+d[1]-a[1]-c[1])*.5)
    if du <= max(z[2] for z in centers.values()) or dv <= max(z[3] for z in centers.values()):
        return
    skew = max(abs(a[0]-b[0]), abs(c[0]-d[0]), abs(a[1]-c[1]), abs(b[1]-d[1]))
    if skew > max(2*eps, .01*min(du, dv)):
        return
    return centers, rows, du, dv, skew


def _shoulders(fs, entries, row, centers, n, u, v, origin, eps):
    """按每个支座的实际宽边识别台阶，区分定位面、退刀边和挡边背面。"""
    found = defaultdict(list)
    for pad in row:
        measured = _sides(fs[pad], u, v, eps)
        seat = _mid(_box(fs[pad]))
        for i, f in fs.items():
            if _own(f) != _PLANE:
                continue
            m = _normal(f)
            sense = _dot(m, u)
            if abs(sense) < _PARALLEL:
                continue
            mid = _mid(_box(f))
            x, y = _dot(mid, u), _dot(mid, v)
            delta = x-_dot(seat, u)
            lengths = measured or _degenerate(fs[pad], u, v, 2*abs(delta), eps)
            if not lengths:
                continue
            if not measured and any(abs(_dot(_delta(h["center"], seat), axis)) > length/2+eps
                                    for h in entries[pad] for axis, length in zip((u, v), lengths)):
                continue
            width = _sides(f, n, v, eps)
            if not width:
                # 一端共边、另一端略有延伸时，取肩边沿支承方向的投影宽度。
                across = lengths[1]+2*abs(_dot(_delta(mid, seat), v))
                rev = _degenerate(f, v, n, across, eps)
                width = rev[::-1] if rev else _degenerate(f, n, v, 2*(_dot(mid, n)-origin), eps)
            if not width:
                continue
            height = _dot(mid, n)-origin+.5*width[0]
            if (abs(abs(delta)-.5*lengths[0]) > 3*eps or sense*delta > 0 or
                    height-width[0] > 3*eps or height < .5*width[0]):
                continue
            # 面必须横跨本座的孔阵列。排除局部小凸耳和其它工序的邻台阶。
            center = centers[pad]
            if (abs(y-center[1])+.5*center[3] > width[1]*.5+eps
                    or height < .02*lengths[0] or f["code"][1] < .4*height*width[1]):
                continue
            role = "inner" if sense > 0 else "outer"
            through = []
            back = set()
            for h in entries.get(i, ()):
                backs = [j for j in h["other"] if _own(fs[j]) == _PLANE and
                         _dot(m, _normal(fs[j])) < -_PARALLEL]
                if backs:
                    through.append(h["face"])
                    back.update(backs)
            found[role, pad].append(dict(face=i, seat=pad, station=x, height=height,
                                        through=through, back=sorted(back)))
    result = []
    for role in ("inner", "outer"):
        for a in found[role, row[0]]:
            for b in found[role, row[1]]:
                if (a["face"] == b["face"] or abs(a["station"]-b["station"]) > eps):
                    continue
                result.append(dict(role=role, faces=sorted([a["face"], b["face"]]),
                                   station=round((a["station"]+b["station"])*.5, 6),
                                   holes=sorted(a["through"]+b["through"]),
                                   back=sorted(set(a["back"]+b["back"])),
                                   heights=_rounded([a["height"], b["height"]])))
    return result


def _mounts(fs, entries, eps):
    choices = {}
    for n, origin, keys in _clusters(fs, entries, eps):
        for direction, tangent in _basis(fs, keys, n, entries):
            for sign in (1, -1):
                u, v = [tuple(sign*a for a in row) for row in (direction, tangent)]
                lattice = _pattern(entries, keys, u, v, eps)
                if not lattice:
                    continue
                centers, (a2, a1), du, dv, error = lattice
                # 每一列的工序构成必须在远端支承上复现，单个孔的误判不准决定主列。
                if any(not _similar(*(_signature(entries[i], eps) for i in pair))
                       for pair in (a1, a2)):
                    continue
                sides = _shoulders(fs, entries, a1, centers, n, u, v, origin, eps)
                # 两排挡肩证据相当时，不能因为其中一侧的穿孔更多就指定装配基准。
                rank = (len({x["role"] for x in sides}), -round(error/eps))
                key = tuple(sorted(keys)), tuple(sorted(a1))
                if key in choices and choices[key][0] >= rank:
                    continue
                pads = []
                for i in sorted(keys):
                    pos = [origin*p+centers[i][0]*x+centers[i][1]*y for p, x, y in zip(n, u, v)]
                    pads.append(dict(face=i, center=_rounded(pos), holes=entries[i]))
                choices[key] = rank, dict(A=sorted(keys), A1=sorted(a1), A2=sorted(a2),
                                          pads=pads, B_candidates=sides,
                                          frame=dict(normal=_rounded(n), toward_A1=_rounded(u),
                                                     transverse=_rounded(v), offset=round(origin, 6)),
                                          pitch=dict(rows=round(du, 6), across=round(dv, 6)),
                                          skew=round(error, 6))
    return sorted(choices.values(), key=lambda z: z[0], reverse=True)

def _length(f, u, frame):
    ext = _delta(_box(f)[3:], _box(f)[:3])
    estimates = []
    radius = f["props"][6]
    if frame:
        # 还原斜放的包围盒在局部三轴上的跨度。若投影退化，使用圆柱半径下界。
        x, y, z = [tuple(map(abs, frame[k])) for k in ("toward_A1", "normal", "transverse")]
        det = _dot(x, _cross(y, z))
        if abs(det) > .0001:
            value = _dot(ext, _cross(y, z))/det
            if value > 0:
                return value
        # 斜置的旧包围盒与旋转后重新测得的圆柱盒，径向投影范围不同。
        estimates.append(max((ext[i]-2*radius*(y[i]+z[i]))/abs(d)
                             for i, d in enumerate(u) if abs(d) > .1))
    estimates.append(max((ext[i]-2*radius*max(0., 1-d*d)**.5)/abs(d)
                         for i, d in enumerate(u) if abs(d) > .1))
    equivalent = f["code"][1]/(2*pi*radius)
    return min((s for s in estimates if s >= equivalent*.995), default=0.)


def _bolt_circles(fs, entries, ref, u, eps):
    rings = []
    for i, rows in entries.items():
        if len(rows) < 3 or abs(_dot(_normal(fs[i]), u)) < _PARALLEL:
            continue
        clusters = []
        for h in rows:
            radius = hypot(*_perp(_delta(h["center"], ref), u))
            if radius <= h["diameter"]:
                continue
            found = next((group for r, d, group in clusters if abs(r-radius) <= eps
                          and abs(d-h["diameter"]) <= eps), None)
            if found is None:
                clusters.append((radius, h["diameter"], [h]))
            else:
                found.append(h)
        for radius, diameter, group in clusters:
            if len(group) < 3:
                continue
            radial = [_unit(_perp(_delta(h["center"], ref), u)) for h in group]
            angles = sorted(atan2(_dot(_cross(radial[0], v), u), _dot(radial[0], v))
                            for v in radial)
            gaps = [b-a for a, b in zip(angles, angles[1:]+[angles[0]+2*pi])]
            if min(gaps) < .0001 or max(gaps) > 1.5*pi:
                continue
            rings.append(dict(plane=i, pitch_diameter=round(2*radius, 4),
                              hole_diameter=diameter, holes=sorted(h["face"] for h in group)))
    return sorted(rings, key=lambda r: -r["pitch_diameter"])


def _bands(rows, eps):
    """同直径同轴面的轴向区间并集。周向切成多片、微小退刀间隙不算多处支承。"""
    bands = []
    for item in sorted(rows, key=lambda r: r["interval"]):
        lo, hi = item["interval"]
        if not bands or lo > bands[-1][1]+eps:
            bands.append([lo, hi])
        else:
            bands[-1][1] = max(hi, bands[-1][1])
    diameter = rows[0]["diameter"]
    gaps = [right[0]-left[1] for left, right in zip(bands, bands[1:])]
    # 仅把有明确轴向间隔且具备足够工作宽度的圆柱段提升为定位候选。
    substantial = [b for b in bands if b[1]-b[0] >= .05*diameter]
    separate = [substantial[0][:]] if substantial else []
    for low, high in substantial[1:]:
        if low-separate[-1][1] > max(3*eps, .01*diameter):
            separate.append([low, high])
        else:
            separate[-1][1] = high
    return dict(faces=sorted(r["face"] for r in rows), diameter=diameter,
                bands=bands, gaps=_rounded(gaps), independent_bands=len(separate))


def _axes(fs, entries, excluded, frame, eps):
    toward = _unit(frame["toward_A1"]) if frame else None
    grouped = []
    for i, f in fs.items():
        p = f.get("props") or ()
        if (_own(f) != _CYLINDER or not f.get("rev") or i in excluded or
                len(p) < 7 or p[6] <= eps):
            continue
        direction = _axis(f)
        if hypot(*direction) < .99 or (toward and abs(_dot(direction, toward)) < _PARALLEL):
            continue
        u = toward or direction
        center = _perp(p[:3], u)
        same = next((r for r in grouped if abs(_dot(r[0], u)) > _PARALLEL
                     and dist(r[1], center) <= eps), None)
        if not same:
            same = (u, center, [])
            grouped.append(same)
        u, _, rows = same
        length = _length(f, u, frame)
        if length <= eps:
            continue
        t = _dot(_mid(_box(f)), u)
        coverage = f["code"][1]/(2*pi*p[6]*length)
        if coverage < .60 or coverage > 1.05:
            continue
        rows.append(dict(face=i, diameter=round(2*p[6], 6),
                         interval=_rounded((t-length*.5, t+length*.5)),
                         circumference_fraction=round(coverage, 4)))
    result = []
    for u, center, rows in grouped:
        if len(rows) < 2:
            continue
        by_diameter = []
        for r in rows:
            family = next((g for g in by_diameter
                           if abs(g[0]["diameter"]-r["diameter"]) <= eps*.2), None)
            if family is None:
                by_diameter.append([r])
            else:
                family.append(r)
        segments = sorted((_bands(g, eps) for g in by_diameter),
                          key=lambda s: (-s["independent_bands"], -s["diameter"]))
        effective = [r for r in rows if r["interval"][1]-r["interval"][0] > .01*r["diameter"]]
        if len(effective) < 2:
            continue
        rings = _bolt_circles(fs, entries, center, u, eps)
        low, high = (min(r["interval"][0] for r in effective),
                     max(r["interval"][1] for r in effective))
        result.append(dict(axis=_rounded(u), line_point=_rounded(center),
                           axial_span=round(high-low, 6),
                           diameters=len({r["diameter"] for r in effective}),
                           faces=sorted(r["face"] for r in rows),
                           profile=sorted(rows, key=lambda r: r["interval"]),
                           equal_diameter=[s for s in segments if len(s["faces"]) > 1],
                           bolt_circles=rings))
    # 主轴排序与配合段判定分开；长的多阶轴孔并不能直接指定配合公差。
    return sorted(result, key=lambda c: (-c["diameters"], -c["axial_span"], -len(c["bolt_circles"])))


def infer(faces, bores, wizards=()):
    """返回 JSON 可序列化的几何候选。面号仅用于追踪同件模型的拓扑关系。"""
    fs = {int(f["j"]): f for f in (faces.values() if isinstance(faces, dict) else faces)}
    span = max((dist(_box(f)[:3], _box(f)[3:]) for f in fs.values()), default=0.)
    eps = max(.0006, span*4.e-6)
    entries, holes = _topology(fs, bores, wizards, eps)
    mounts = _mounts(fs, entries, eps)
    confidence = {k: "none" for k in ("A", "A1", "A2", "B", "C")}
    issues = []
    result = dict(A=[], A1=[], A2=[], B=[], B_opposite=[], C=[], pads=[],
                  pitch=None, frame=None, B_candidates=[], C_candidates=[],
                  confidence=confidence, ambiguities=issues)
    if not mounts:
        issues.append("no_verified_four_pad_pattern")
    else:
        top = [value for rank, value in mounts if rank == mounts[0][0]]
        best = top[0]
        common = {tuple(v["A"]) for v in top}
        if len(common) == 1:
            result.update(A=best["A"], pads=best["pads"])
            confidence["A"] = "high" if best["B_candidates"] else "medium"
        if len(top) != 1 or not best["B_candidates"]:
            issues.append("multiple_mounting_groups" if len(common) > 1 else "ambiguous_shoulder_row")
            result["mount_candidates"] = [dict(A=v["A"], A1=v["A1"], A2=v["A2"]) for v in top]
        else:
            result.update(best)
            sides = best["B_candidates"]
            inner = [x for x in sides if x["role"] == "inner"]
            outer = [x for x in sides if x["role"] == "outer"]
            confidence["A1"] = confidence["A2"] = "high" if inner and outer else "medium"
            if len(inner) == 1:
                result["B"] = inner[0]["faces"]
                confidence["B"] = "medium"
            else:
                issues.append("no_unique_inner_shoulder")
            if len(outer) == 1:
                result["B_opposite"] = outer[0]["faces"]
            if len(inner) == len(outer) == 1:
                result["seat_width"] = round(outer[0]["station"]-inner[0]["station"], 6)
                if not inner[0]["holes"] and outer[0]["holes"]:
                    result["shoulder_evidence"] = "solid_inner_perforated_outer"
                else:
                    issues.append("unconfirmed_shoulder_function")
    axes = _axes(fs, entries, holes, result["frame"], eps)
    result["C_candidates"] = axes
    eligible = [(axis, band) for axis in axes for band in axis["equal_diameter"]
                if band["independent_bands"] >= 2]
    if len(eligible) == 1 and eligible[0][0] is axes[0] and result["frame"]:
        axis, band = eligible[0]
        result["C"] = band["faces"]
        result["C_diameter"] = band["diameter"]
        confidence["C"] = "high" if band["independent_bands"] >= 3 and axis["diameters"] >= 3 else "medium"
    else:
        issues.append("multiple_coaxial_candidates" if len(axes) > 1 or len(eligible) > 1
                      else "no_unique_segmented_bore")
    return result
