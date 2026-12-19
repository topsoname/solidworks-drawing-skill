"""离线校核原生工程图的基准、公差框及粗糙度。模型和投影均以 mm 为单位。

挂在尺寸上的符号必须追溯到对应一侧的界线。相同孔径、共面、同一尺寸名都
不是重复标注的充分证据。剖切生成边无邻接时，用其它视图的真实边、圆柱轴向
范围及剖面的折转关系还原。仅输出候选，不删除符号或指定设计公差。
"""
from collections import Counter, defaultdict
from math import asin, cos, degrees, dist, hypot, sin
import re

from turret_datums import infer


def _sub(a, b):
    return tuple(x-y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _unit(v):
    h = hypot(*v)
    return tuple(x/h for x in v) if h > .000001 else tuple(0. for _ in v)


def _cross(a, b):
    u, v, w = a
    x, y, z = b
    return v*z-w*y, w*x-u*z, u*y-v*x


def _axis_gap(p, c, axis):
    return hypot(*_cross(_sub(p, c), axis))


def _project(m, p):
    return tuple(m[9+i]*1000+m[12]*_dot(m[i:9:3], p) for i in range(3))


def _kind(f):
    return f["code"][0]


def _in_box(f, p):
    box = f["code"][2]
    return all(box[i]-.01 <= x <= box[i+3]+.01 for i, x in enumerate(p))


def _fits_plane(f, points):
    if not all(_in_box(f, p) for p in points):
        return False
    n = _unit(f["props"][:3])
    return abs(_dot(_sub(*points), n)) < .005


def _text(row):
    return "".join(t[0] for t in row.get("text", ()))


def _projection(edge):
    """直线或侧向投影为一条线的圆弧。按实测投影端点给出保守可见区间。"""
    if edge[1] == "l":
        return edge[2:6]
    if edge[1] == "c":
        a, b, c = edge[7][:2], edge[8][:2], edge[2:4]
        w = _unit(_sub(a, b))
        if dist(a, b) > .01 and abs(_dot((w[1], -w[0]), _sub(c, a))) < .01:
            if abs(edge[7][2]-edge[8][2]) > .005 or abs(edge[5]-180) < .001:
                return list(a)+list(b)


def _on_line(line, p, segment=False):
    if not line:
        return False
    a, b = line[:2], line[2:]
    u = _unit(_sub(b, a))
    return (dist(a, b) > .01 and abs(_dot((u[1], -u[0]), _sub(p, a))) < .025 and
            (not segment or -.025 <= _dot(_sub(p, a), u) <= dist(a, b)+.025))


def _same_line(l, r):
    return bool(l and r and _on_line(l, r[:2]) and _on_line(l, r[2:]))


def _gdt_rows(z):
    """按行解析组合公差框。独立字母格是基准，不与上一行的基准引用拼接。"""
    table = []
    for (token, height), ((x, y), angle) in zip(z.get("text", ()), z.get("placement", ())):
        # 在公差框自己的坐标系分行，旋转框的末列字母仍为引用基准。
        u, v = x*cos(angle)+y*sin(angle), y*cos(angle)-x*sin(angle)
        row = next((items for level, items in table if abs(level-v) < .45*height), None)
        if row is None:
            row = []
            table.append((v, row))
        row.append((u, token))
    controls, labels = [], []
    for _, cells in sorted(table, reverse=True):
        words = [t for x, t in sorted(cells)]
        if len(words) == 1 and re.fullmatch(r"[A-Z][0-9]*", words[0]):
            labels.append(words[0])
        else:
            controls.append(words)
    return controls, labels


def _arrows(mark, selection):
    """用实际显示的末段量取角度，API 的原始控制点可能没有反映最后的折弯。"""
    for tip in mark.get("tips", ()):
        ends = [b if dist(a, tip) < .01 else a for a, b in mark.get("lines", ())
                if dist(a, b) > .01 and min(dist(a, tip), dist(b, tip)) < .01]
        at = [(row, line) for row, line, _ in selection if _on_line(line, tip)]
        if len(ends) != 1 or len(at) != 1:
            yield dict(tip=tip, status="unverified")
            continue
        row, line = at[0]
        u = _unit(_sub(line[:2], line[2:]))
        w = _sub(ends[0], tip)
        offset = _dot(u, w)
        # 两个读回端点各自舍入到 0.001 mm。
        error = degrees(asin(min(abs(offset)/hypot(*w), 1.)))
        result = dict(edge=row["edge"], tip=tip, error_deg=round(error, 4),
                      status="normal" if abs(offset) <= .003 else "align")
        if result["status"] == "align":
            result["elbow"] = [round(t-offset*d, 4) for t, d in zip(ends[0], u)]
        yield result


def _folds(view, axes):
    """折转剖面将偏心轴旋入同一平面；只允许绕主轴旋转，轴向坐标保持不变。"""
    if view["type"] != 2 or len(axes) < 2:
        return []
    a = axes[0]
    u = _unit(a["axis"])
    z = _unit(view["mat"][2:9:3])
    if abs(_dot(u, z)) > .00001:
        return []
    y = _unit(_cross(u, z))
    base = a["line_point"]
    out = []
    for other in axes[1:]:
        if abs(_dot(u, other["axis"])) < .99999:
            continue
        perp = _unit(_sub(other["line_point"], base))
        for sign in (-1, 1):
            e = tuple(sign*t for t in y)
            # Rodrigues 公式，角度由两个轴心的真实连线及剖面方向确定。
            cs, sn = _dot(e, perp), _dot(u, _cross(e, perp))
            if abs(cs-1.) < .000001:
                continue
            def rotate(p, c=cs, s=sn):
                v = _sub(p, base)
                w = _cross(u, v)
                return [base[j]+v[j]*c+w[j]*s+u[j]*_dot(u, v)*(1-c) for j in range(3)]
            out.append(rotate)
    return out


class _Faces:
    def __init__(self, part, geometries):
        faces = part["faces"]
        self.fs = {f["j"]: f for f in (faces.values() if isinstance(faces, dict) else faces)}
        self.prior = infer(faces, part.get("bores") or {}, part.get("wizards") or ())
        self.geo, self.adj, self.views = {}, {}, {}
        self.circles = defaultdict(list)
        self.bounds = defaultdict(list)
        self.planes = {}
        self.cache = {}
        for data in geometries:
            self.views.update(data["views"])
            for k, ls in data["geo"].items():
                if k in self.geo:
                    raise ValueError("同名视图需要分图纸批次解析")
                self.geo[k] = {int(i): g for i, g in ls.items()}
                self.adj[k] = {int(i): a for i, a in data["adj"][k].items()}
                for j, g in self.geo[k].items():
                    nearby = self.adj[k].get(j, ())
                    if g[1] == "l":
                        for i in nearby:
                            f = self.fs.get(i)
                            if f and _kind(f) == 4001 and _fits_plane(f, g[8:10]):
                                self.planes[i] = _dot(_unit(f["props"]), g[8])
                    if g[1] != "c" or not any(i in self.fs for i in nearby):
                        continue
                    for i in nearby:
                        if i not in self.fs or _kind(self.fs[i]) != 4001:
                            continue
                        self.circles[round(g[4], 2)].append((g[9], i))
                        if g[5] > 359.99:
                            self.bounds[i].append((g[9], g[4]*.5))
        self.folds = {k: _folds(v, self.prior["C_candidates"]) for k, v in self.views.items()}

    def valid_plane(self, i, ps):
        f = self.fs[i]
        if not _fits_plane(f, ps):
            return False
        if i in self.planes and abs(_dot(ps[0], _unit(f["props"]))-self.planes[i]) > .005:
            return False
        # 同一端面可能被槽隔成数个环带，仅用包围盒会误挂到另一环。
        for center, radius in self.bounds[i]:
            others = [r for c, r in self.bounds[i] if dist(c, center) <= .005]
            if len(set(others)) != 2:
                continue
            lo, hi = min(others), max(others)
            if any(not lo-.01 <= dist(center, p) <= hi+.01 for p in ps):
                return False
        return True

    def trace(self, k, g):
        """剖切虚边优先和其它视图的实际圆口相交验证，再核对模型截线。"""
        v = self.views[k]
        z = _unit(v["mat"][2:9:3])
        for idx, fn in enumerate([lambda p: p]+self.folds[k]):
            mode = "rotated_section" if idx else "section"
            if g[1] == "c":
                c = fn(g[9])
                found = {j for center, j in self.circles.get(round(g[4], 2), ())
                         if dist(c, center) < .01 and
                         abs(_dot(_unit(self.fs[j]["props"]), z)) < .001}
                if len(found) == 1:
                    return next(iter(found)), mode
                continue
            points = [fn(p) for p in g[8:10]]
            t = _unit(_sub(*points))
            found = []
            for j, f in self.fs.items():
                props = f.get("props") or []
                if _kind(f) == 4001:
                    normal = _unit(props)
                    if abs(_dot(t, normal)) > .00005 or not self.valid_plane(j, points):
                        continue
                    if not idx and abs(_dot(normal, z)) > .0001:
                        continue
                elif _kind(f) == 4002 and len(props) >= 7:
                    u = _unit(props[3:6])
                    if (abs(_dot(t, u)) < .99999 or
                            any(not _in_box(f, p) or abs(_axis_gap(p, props[:3], u)-props[6]) > .003
                                for p in points)):
                        continue
                else:
                    continue
                found.append(j)
            if len(found) == 1:
                return found[0], mode
        return None, "unresolved_trace"

    def resolve(self, k, i):
        if (k, i) in self.cache:
            return self.cache[k, i]
        g = self.geo.get(k, {}).get(i)
        if not g or i != g[0]:
            return None, "absent_edge"
        m = self.views[k]["mat"]
        z = _unit(m[2:9:3])
        adj = [j for j in self.adj[k].get(i, ()) if j in self.fs]
        points = (g[8:10] if g[1] == "l" else [g[9]])
        projected = ([(g[2], g[3], g[6]), (g[4], g[5], g[7])] if g[1] == "l" else
                     [(g[2], g[3], g[6])])
        if any(dist(_project(m, p), q) > .015 for p, q in zip(points, projected)):
            return None, "stale_projection"
        if not adj:
            result = self.trace(k, g)
        else:
            found = []
            for j in adj:
                f = self.fs[j]
                props = f.get("props") or ()
                if _kind(f) == 4001 and abs(_dot(_unit(props), z)) < .0001:
                    if g[1] == "l" and not _fits_plane(f, g[8:10]):
                        continue
                    found.append(j)
                elif g[1] == "c" and _kind(f) == 4002 and len(props) >= 7:
                    axis = _unit(props[3:6])
                    if (abs(_dot(axis, z)) > .99999 and abs(g[4]-2*props[6]) < .01 and
                            _axis_gap(g[9], props[:3], axis) < .01):
                        found.append(j)
            result = (found[0], "adjacent") if len(found) == 1 else (None, "ambiguous_edge")
        self.cache[k, i] = result
        return result

    def raw_line(self, k, target):
        if (not isinstance(target, list) or len(target) < 2 or target[0] != "edge"
                or not target[1] or target[1][0] != "line"):
            return
        a, b = target[1][1:]
        m = self.views[k]["mat"]
        p, q = _project(m, a), _project(m, b)
        return [None, "l", *p[:2], *q[:2], p[2], q[2], a, b]

    def owner(self, k, obj):
        if type(obj) == int:
            face, basis = self.resolve(k, obj)
            return dict(edge=obj, face=face, basis=basis)
        g = self.raw_line(k, obj)
        if g:
            face, _ = self.trace(k, g)
            return dict(face=face, edge=None, basis="model_line" if face is not None else "unresolved_line")
        return dict(face=None, edge=None, basis=obj[0] if obj else "null_target")

    def matches_record(self, k, j, row):
        """对象号在重建后可以变化。核对实体签名，不能只认序号。"""
        edge = self.geo[k].get(j)
        if not edge:
            return False
        for target in row.get("targets", ()):
            if not target or target[0] != "edge":
                continue
            shape = target[1]
            # 相同线段可能位于另一配置或折转剖面。实边须核对两侧面，合成剖面边另溯源。
            nearby = [i for i in self.adj[k].get(j, ()) if type(i) == int and i >= 0]
            if nearby:
                if len(target) < 3 or len(target[2]) != len(nearby):
                    continue
                if any(i not in self.fs or not any(
                        t[0] == "face" and t[1] == _kind(self.fs[i]) and
                        abs(t[2]-self.fs[i]["code"][1]) < .002 and
                        dist(t[3], self.fs[i]["code"][2]) < .005
                        for t in target[2]) for i in nearby):
                    continue
            if edge[1] == "l" and shape[0] == "line":
                a, b = edge[8:10]
                if any(dist(a, p) < .005 and dist(b, q) < .005 for p, q in
                       ((shape[1], shape[2]), (shape[2], shape[1]))):
                    return True
            if edge[1] == "c" and shape[0] == "circle":
                if len(shape) >= 7:
                    a, b = (_project(self.views[k]["mat"], p) for p in shape[5:7])
                    if not any(dist(a, edge[q]) < .01 and dist(b, edge[r]) < .01
                               for q, r in ((7, 8), (8, 7))):
                        continue
                if (dist(edge[9], shape[1]) < .005 and abs(edge[4]-2*shape[3]) < .005
                        and abs(edge[5]-shape[4]*180/3.141592653589793) < .01):
                    return True
        return False

    def witness_candidates(self, k, mark, dimension):
        """实体读回为空时，只列出经过实际尺寸界线起点的投影，不把投影当成绑定。"""
        for line in dimension.get("line", ()):
            if not _on_line(line, mark["position"], True):
                continue
            point = max((line[:2], line[2:]), key=lambda t: dist(t, mark["position"]))
            for j, g in self.geo[k].items():
                projected = _projection(g)
                if _same_line(line, projected) and _on_line(projected, point, True):
                    face, _ = self.resolve(k, j)
                    if face is not None:
                        yield dict(face=face, edge=j, basis="witness_root")

    def sketch_candidates(self, k, mark, native):
        """草图辅助线允许存在偏置。只列出靠近引出处的真实剖切边，供另行判定。"""
        p = mark["position"]
        for line in native.get("line", ()):
            if not _on_line(line, p, True) or min(dist(p, line[:2]), dist(p, line[2:])) < .01:
                continue
            source = max((line[:2], line[2:]), key=lambda t: dist(t, p))
            axis = _unit(_sub(line[:2], line[2:]))
            for j, g in self.geo[k].items():
                if g[1] != "l":
                    continue
                edge = _projection(g)
                normal = (-axis[1], axis[0])
                gap = _dot(normal, _sub(edge[:2], source))
                if abs(gap) > .2:
                    continue
                if abs(_dot(normal, _sub(edge[:2], edge[2:]))) > .01:
                    continue
                if not _on_line(edge, [x+gap*a for x, a in zip(source, normal)], True):
                    continue
                face, _ = self.resolve(k, j)
                if face is not None:
                    yield dict(face=face, edge=j, basis="sketch_extension", paper_offset=round(abs(gap), 4))

    def resolve_item(self, k, mark, native, rows, native_rows):
        objects = mark.get("objects", ())
        dim = None
        data = mark
        if len(objects) == 1 and isinstance(objects[0], list) and objects[0][0] == "dimension":
            dim = objects[0][1]
            data = rows.get(dim, {})
            objects = data.get("objects", ())
        item = dict(view=k, name=mark["name"], text=_text(mark), dimension=dim,
                    faces=[], edges=[], evidence=[])
        if mark["kind"] == 5:
            item["controls"], item["datums"] = _gdt_rows(mark)
        if mark["kind"] == 7:
            item["symbol"] = mark.get("symbol")
        if dim:
            if ["dimension", dim] not in mark.get("targets", ()):
                item["issue"] = "stale_dimension_link"
                return item
            item["measurement"] = _text(data) or _text(native_rows.get(dim, {}))
            if dim not in native_rows or (not data.get("error") and _text(data) != _text(native_rows[dim])):
                item["issue"] = "dimension_mismatch"
                return item
        if not objects or data.get("error") or any(x is None for x in objects):
            item["issue"] = "missing_native_target"
            if dim and mark["kind"] == 7:
                item["other_surfaces"] = list(self.witness_candidates(k, mark, native_rows.get(dim, {})))
            return item
        if any(type(i) == int and not self.matches_record(k, i, data) for i in objects):
            item["issue"] = "stale_entity_signature"
            return item
        candidates = []
        for i in objects:
            owner = self.owner(k, i)
            edge = self.geo[k].get(i) if type(i) == int else self.raw_line(k, i)
            line = _projection(edge) if edge else None
            candidates.append((owner, line, edge))

        def matches(p):
            return [r for r in candidates if _on_line(r[1], p)]

        points = mark.get("tips", ())
        if mark["kind"] == 2 and native.get("line"):
            points = [native["line"][0][:2]]
        elif mark["kind"] == 7:
            points = [mark["position"]]
        diameter = "<MOD-DIAM>" in _text(data) and dim is not None
        if len(candidates) == 1 or diameter:
            selection = candidates
        elif points:
            selection = []
            for p in points:
                result = matches(p)
                if not result:
                    item["issue"] = "no_witness_at_tip"
                for entry in result:
                    if entry not in selection:
                        selection.append(entry)
        else:
            selection = candidates
            if len({r[0]["face"] for r in selection}) > 1:
                item["issue"] = "ambiguous_dimension_end"
        item["faces"] = sorted({owner["face"] for owner, _, _ in selection if owner["face"] is not None})
        item["edges"] = sorted({owner["edge"] for owner, _, _ in selection if owner["edge"] is not None})
        item["evidence"] = sorted({owner["basis"] for owner, _, _ in selection})
        if mark["kind"] == 5 and mark.get("tips"):
            item["arrows"] = list(_arrows(mark, selection))
        if not item["faces"] or any(owner["face"] is None for owner, _, _ in selection):
            item.setdefault("issue", "unresolved_support")
            if mark["kind"] == 7 and "sketch" in item["evidence"]:
                item["other_surfaces"] = list(self.sketch_candidates(k, mark, native))
        if mark["kind"] != 7 or len(selection) != 1:
            return item
        owner, line, g = selection[0]
        if line is None:
            return item
        p = points[0]
        if not _on_line(line, p):
            item.setdefault("issue", "symbol_off_projection")
            return item
        item["extension"] = not _on_line(line, p, True)
        if item["extension"] or owner["face"] is None:
            near = []
            for j, geom in self.geo[k].items():
                visible = _projection(geom)
                if j == owner["edge"] or not _same_line(line, visible):
                    continue
                face, _ = self.resolve(k, j)
                if face is None or face == owner["face"]:
                    continue
                if _on_line(visible, p, True):
                    near.append(dict(face=face, edge=j, basis="under_symbol"))
                elif owner["face"] is None:
                    if (dist(line[:2], visible[:2])+dist(line[2:], visible[2:]) < .02 or
                            dist(line[:2], visible[2:])+dist(line[2:], visible[:2]) < .02):
                        near.append(dict(face=face, edge=j, basis="coincident_projection",
                                         model_depth_delta=round(abs(geom[6]-g[6])/abs(self.views[k]["mat"][12]), 5)))
                else:
                    start = min((line[:2], line[2:]), key=lambda q: dist(p, q))
                    if any(_on_line([*start, *p], t, True) for t in (visible[:2], visible[2:])):
                        near.append(dict(face=face, edge=j, basis="on_extension"))
            if near:
                item["other_surfaces"] = near
        return item


def _link_dimensions(model, native, records, marks):
    """同一视图的几何尺寸索引。尺寸和符号可挂同一面不同的边。"""
    dims = defaultdict(set)
    for k in native:
        if k not in model.geo:
            continue
        for name, row in records.get(k, {}).get("ann", {}).items():
            if (row.get("kind") != 4 or row.get("visible") != 1 or row.get("error")
                    or name not in native[k] or _text(row) != _text(native[k][name])):
                continue
            for i in row.get("objects", ()):
                if type(i) != int or not model.matches_record(k, i, row):
                    continue
                face, _ = model.resolve(k, i)
                if face is not None:
                    dims[k, face].add(name)
    for row in marks:
        linked = {d for face in row["faces"] for d in dims[row["view"], face]}
        if linked:
            row["same_view_dimensions"] = sorted(linked)


def _groups(marks):
    """同一面、同值才是去重候选；两端及不同轴向区段各自保留。"""
    by_face = defaultdict(list)
    conflicts, duplicates = [], []
    for item in marks:
        if len(item["faces"]) == 1 and not item.get("issue"):
            by_face[item["faces"][0]].append(item)
    for face, rows in sorted(by_face.items()):
        if len(rows) < 2:
            continue
        grades = {(row["text"], row.get("symbol")) for row in rows}
        if len(grades) > 1:
            under = [r["name"] for r in rows if any(a["basis"] == "under_symbol"
                     for a in r.get("other_surfaces", ()))]
            conflicts.append(dict(face=face, symbols=[[r["view"], r["name"], r["text"]] for r in rows],
                                  check_attachment=under,
                                  action="resolve_attachment" if under else "verify_surface_zones"))
            continue
        # 优先保留同视图直接取尺寸并置于轮廓外侧者；只给出建议，需检查合标范围。
        best = max(rows, key=lambda r: (bool(r["dimension"]), bool(r.get("same_view_dimensions")),
                                        r.get("extension", False)))
        duplicates.append(dict(face=face, ra=best["text"], retain=[best["view"], best["name"]],
                               redundant=[[r["view"], r["name"]] for r in rows if r is not best],
                               check_series=any(r.get("other_surfaces") for r in rows)))
    return conflicts, duplicates


def _mounting(prior, datums, frames):
    """几何角色和原图的字母分开记录。仅凭相似性不能继承另一零件的基准代号。"""
    def labels(faces):
        return sorted({d["text"] for d in datums if not d.get("issue") and set(faces) & set(d["faces"])})
    roles = {}
    for role, key in (("shouldered_row", "A1"), ("opposite_row", "A2"),
                      ("inner_stop", "B"), ("outer_stop", "B_opposite")):
        roles[role] = dict(faces=prior[key], datums=labels(prior[key]))
    axes = []
    for group in prior["C_candidates"]:
        linked = labels(group["faces"])
        if linked:
            axes.append(dict(axis=group["axis"], line_point=group["line_point"],
                             faces=group["faces"], datums=linked))
    # 位置度框若未明确关联孔系，只承认实际挂接的孔，不按同径自动扩展控制范围。
    position = [r for r in frames if any(t.startswith("<IGTOL-POS")
                for row in r["controls"] for t in row)]
    holes = []
    for pad in prior["pads"]:
        for hole in pad["holes"]:
            members = {hole["face"], *hole.get("larger_steps", ())}
            attached = [r["name"] for r in position if not r.get("issue") and members.intersection(r["faces"])]
            holes.append(dict(pad=pad["face"], face=hole["face"], kind=hole["kind"],
                              diameter=hole["diameter"], position_controls=attached))
    return dict(roles=roles, coaxial_groups=axes, holes=holes,
                position_frames=[r["name"] for r in position],
                unverified_holes=[h["face"] for h in holes if not h["position_controls"]])


def _hints(finishes):
    """记录可复核的挂接替代对象，避免把草图、共线延长或遮挡直接当成实际绑定。"""
    for mark in finishes:
        for candidate in mark.get("other_surfaces", ()):
            same = [r["name"] for r in finishes if r["text"] == mark["text"] and
                    r.get("symbol") == mark.get("symbol") and
                    r["faces"] == [candidate["face"]] and not r.get("issue")]
            reason = candidate["basis"]
            action = {"witness_root": "restore_dimension_first",
                      "coincident_projection": "check_depth_rebind",
                      "sketch_extension": "use_model_edge",
                      "under_symbol": "separate_leaders",
                      "on_extension": "keep_series"}.get(reason)
            yield dict(view=mark["view"], name=mark["name"], dimension=mark["dimension"],
                       candidate=candidate, same_grade=same, action=action)


def audit(part, reference, policy, geometry):
    """输入原始三维记录、原生图读回、附着对象及一批或多批视图几何，返回 JSON 摘要。"""
    model = _Faces(part, [geometry] if isinstance(geometry, dict) else geometry)
    native, sheets = {}, {}
    by_kind = {2: [], 5: [], 7: []}
    for sheet, data in reference.items():
        for k, rows in data["ann"].items():
            if k == sheet:
                continue  # 图纸层含标题栏、图例以及隐藏的符号库，不能计为零件标注。
            if k in native:
                raise ValueError("不同图纸中有重名视图，需先按图纸分开处理")
            native[k] = {item["n"]: item for item in rows}
            sheets[k] = sheet
    issues = []
    for k in native:
        records = policy["items"].get(k, {}).get("ann", {})
        for name, obj in native[k].items():
            if obj["t"] not in by_kind:
                continue
            z = records.get(name)
            if (not z or z.get("kind") != obj["t"] or k not in model.geo
                    or z.get("view") != k or z.get("name") != name):
                issues.append(dict(view=k, name=name, reason="absent_policy_record"))
                continue
            if z.get("visible") != 1:
                continue
            if _text(z) != _text(obj):
                issues.append(dict(view=k, name=name, reason="text_mismatch"))
                continue
            row = model.resolve_item(k, z, obj, records, native[k])
            row["sheet"] = sheets[k]
            by_kind[obj["t"]].append(row)
            if row.get("issue"):
                issues.append(dict(view=k, name=name, reason=row["issue"]))
    finishes, frames, datums = by_kind[7], by_kind[5], by_kind[2]
    _link_dimensions(model, native, policy["items"], finishes+frames+datums)
    for row in frames:
        for label in row["datums"]:
            datums.append(dict(view=row["view"], name=row["name"], sheet=row["sheet"],
                               text=label, dimension=row["dimension"], faces=row["faces"],
                               edges=row["edges"], evidence=row["evidence"], embedded=True,
                               **({"issue": row["issue"]} if row.get("issue") else {})))
    datums.sort(key=lambda row: row["text"])
    conflicts, duplicates = _groups(finishes)
    references, labels = set(), Counter(row["text"] for row in datums)
    for frame in frames:
        for control in frame["controls"]:
            for token in control:
                if re.fullmatch(r"[A-Z][0-9]*(?:-[A-Z][0-9]*)*", token):
                    references.update(token.split("-"))
    sites = {i for row in finishes if not row.get("issue") for i in row["faces"]}
    controls = {i for row in frames+datums for i in row["faces"]}
    mounting = _mounting(model.prior, datums, frames)
    arrows = [dict(view=r["view"], name=r["name"], **a) for r in frames for a in r.get("arrows", ())]
    check = dict(undefined_datums=sorted(references-labels.keys()),
                 duplicate_datums=sorted(c for c, count in labels.items() if count > 1),
                 controlled_without_direct_symbol=sorted(controls-sites),
                 arrow_review=[a for a in arrows if a["status"] != "normal"],
                 position_frames=mounting["position_frames"],
                 mounting_holes_need_position_review=bool(mounting["unverified_holes"]))
    return dict(summary=dict(views=len(native), symbols=len(finishes), datums=len(datums),
                             frames=len(frames), controls=sum(len(r["controls"]) for r in frames),
                             grade_conflicts=len(conflicts), duplicate_sets=len(duplicates),
                             arrows=len(arrows), arrow_review=len(check["arrow_review"]),
                             unresolved=len(issues), policy_read_errors=len(policy.get("errors", ()))),
                mounting=mounting, attachment_review=list(_hints(finishes)),
                datums=datums, frames=frames, conflicts=conflicts, duplicates=duplicates,
                checks=check, issues=issues, finishes=finishes)
