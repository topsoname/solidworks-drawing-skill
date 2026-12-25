"""直接从零件面、孔邻接和装配配合生成标注选面清单。单位 mm，Ra 单位 μm。

infer(part, assembly, mates, interfaces, components, rules=...) 只消费物理模型记录。
加工等级建议与真实测量分栏。rules 可按 role 指定经项目确认的 ra_um、fit、
controls。缺少设计依据时不把公称重合换算成极限尺寸、形位数值或配合等级。
"""
from collections import Counter, defaultdict
from math import dist, hypot, sqrt


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _unit(a):
    h = hypot(*a)
    return [x/h for x in a] if h else [0., 0., 0.]


def _delta(a, b):
    return [x-y for x, y in zip(a, b)]


def _axis_gap(a, b, u):
    v = _delta(a, b)
    return sqrt(max(0., _dot(v, v)-_dot(v, u)**2))


def _center(box):
    return [(x+y)/2 for x, y in zip(box[:3], box[3:])]


def _station(f):
    return round(_dot(_center(f["code"][2]), _unit(f["props"][:3])), 5)


def _interval(f, axis):
    b = f["code"][2]
    c = _dot(axis, _center(b))
    r = sum(abs(u)*(t-s) for u, s, t in zip(axis, b[:3], b[3:]))/2
    return (round(c-r, 4), round(c+r, 4))


def _turn(m, a):
    return [_dot(m[i:9:3], a) for i in range(3)]


def _move(m, a):
    return [m[i+9]*1000+m[12]*x for i, x in enumerate(_turn(m, a))]


def _mate_index(fs, filename, mates, models):
    by_face = defaultdict(list)
    names = {path.replace("\\", "/").split("/")[-1]: value.get("名称")
             for path, value in models.get("models", {}).items()}
    shape = defaultdict(list)
    for i, f in fs.items():
        shape[f["code"][0]].append(i)
    for mate in mates.get("mates", ()):
        for ref in mate.get("entities", ()):
            if ref.get("file") != filename or not ref.get("ref") or "area" not in ref:
                continue
            ids = [i for i in shape[ref.get("kind")] if
                   abs(fs[i]["code"][1]-ref["area"]) < .01 and
                   dist(fs[i]["code"][2], ref["ref"]) < .01]
            if len(ids) != 1:
                continue
            for other in mate["entities"]:
                if other.get("file") != filename:
                    by_face[ids[0]].append((mate["kind"], names.get(other.get("file")) or other.get("file")))
    return by_face


def _flanges(fs, interfaces):
    """只列出实物平面法向相反、平面重合且中心投影落入目标面范围的候选。"""
    planes = [(i, _unit(f["props"]), f["code"][2]) for i, f in fs.items() if f["code"][0] == 4001]
    for leaf in interfaces.get("leaves", ()):
        member = interfaces["parts"].get(leaf["key"], {})
        m = leaf["xf"]
        for idx, surface in enumerate(member.get("faces", ())):
            if surface["typ"] != 4001:
                continue
            p = _move(m, _center(surface["box"]))
            n = _unit(_turn(m, surface["p"]))
            hits = []
            for i, v, box in planes:
                if _dot(n, v) > -.99999 or abs(_dot(v, _delta(p, _center(box)))) > .005:
                    continue
                if all(box[a]-.01 <= p[a] <= box[a+3]+.01 for a in range(3)):
                    hits.append(i)
            if hits:
                yield dict(faces=sorted(hits), member=leaf["name"], entity=idx,
                           label=member.get("props", {}).get("名称", ""), normal=n, point=p)


def _role(label):
    if any(k in label for k in ("轴承座","轴承套","轴承挡圈","轴承隔圈","轴承衬套")):
        return "cylinder_contact"
    for token, role in (("压盖", "cover_register"), ("端盖", "cover_register"),
                        ("轴承", "bearing"), ("电机", "motor_register"), ("防水", "seal_register"),
                        ("密封", "seal_register"), ("轴", "shaft_register")):
        if token in label:
            return role
    return "cylinder_contact"


# 仅作设计选项，不能在缺少项目依据时自动写成检验要求。
_PROCESS = {"guide_seat": (1.6, "多支点共用定位平面"),
            "guide_stop": (1.6, "配合垫片侧向定位"),
            "bearing": (None, "按实际套圈配合、加工方式和轴承工况核实"),
            "motor_register": (1.6, "电机法兰定心"),
            "shaft_register": (1.6, "配合轴止口定心"),
            "seal_register": (3.2, "防护件静止配合，接触性质需核实"),
            "cover_register": (3.2, "端盖止口装拆定位"),
            "index_seat": (1.6, "分度盘轴向支承"),
            "plate_seat": (6.3, "非定位附件连接"),
            "plug_seat": (3.2, "堵头局部贴合，未确认密封方式")}


def _position(fs, part, mounts, sites, direct):
    neighbours = {int(i): {j for pair in rows for j in pair if j != int(i)}
                  for i, rows in part.get("bores", {}).items()}
    wizard = {i: w for w in part.get("wizards", ()) for i in w.get("codes", ())}
    patterns = defaultdict(list)
    for pad in mounts.get("pads", ()):
        p = pad["face"]
        if p not in sites:
            continue
        for typ in ("holes", "threads"):
            for i in pad.get(typ, ()):
                f = fs[i]
                if p not in neighbours.get(i, ()) or f["code"][0] != 4002:
                    continue
                a = _unit(f["props"][3:6])
                if abs(_dot(a, _unit(fs[p]["props"]))) < .99999:
                    continue
                d = round(f["props"][6]*2, 5)
                w = wizard.get(i, {})
                step = None
                if typ == "holes":
                    ring = neighbours[i]-{p}
                    for j, adj in neighbours.items():
                        if not adj.intersection(ring) or j == i or fs[j]["code"][0] != 4002:
                            continue
                        other = fs[j]["props"]
                        if (other[6] <= d/2 or abs(_dot(a, _unit(other[3:6]))) < .99999
                                or _axis_gap(f["props"][:3], other[:3], a) > .005):
                            continue
                        s, t = _interval(fs[j], a)
                        step = (round(2*other[6], 4), round(t-s, 4))
                thread = w.get("ThreadDiameter") or None
                key = (typ, d, step, w.get("FastenerSize"), thread, w.get("ThreadDepth") if thread else None,
                       w.get("TapDrillDepth") if thread else None)
                patterns[key].append((i, p))
    out = []
    for (typ, d, step, size, thread, depth, tap), pairs in patterns.items():
        faces = sorted(i for i, p in pairs)
        mates = sorted(i for i in faces if any(t == 1 for t, _ in direct[i]))
        out.append(dict(role="mount_thread" if typ == "threads" else "mount_clearance",
                        faces=faces, count=len(faces), pads=sorted({p for _, p in pairs}),
                        wizard_size=size, drill_diameter=d, thread_diameter=thread, thread_depth=depth,
                        tap_drill_depth=tap, counterbore=dict(diameter=step[0], depth=step[1]) if step else None,
                        diameter_tolerance=False, actual_concentric_mates=mates,
                        evidence=sorted({label for i in mates for t, label in direct[i] if t == 1 and label}),
                        control="position", value=None,
                        scope="仅实际垫片/滑块界面，理论正确尺寸按对应面与孔轴线确定"))
    return out


def _contact_segments(rows, intervals, candidates):
    """Keep each instance's actual engagement separate from the full machining span."""
    segments=[]
    for row in rows:
        i=row["face"]
        span=row.get("engagement")
        if not span:
            # Older extracts recorded only the overall length. It has no
            # position, so neither endpoint can be inferred from that length.
            continue
        lo,hi=intervals[i]
        a,b=span
        if a<lo-.01 or b>hi+.01 or b<=a or abs(b-a-row["length"])>.001:
            raise ValueError("圆柱搭接区间与本体孔段或实测长度不一致")
        segments.append(dict(face=i, instance=row["name"], entity=row["entity"],
                             span=[a,b], direct_mate=row.get("direct_mate",i in candidates)))
    return sorted(segments,key=lambda q:(q["face"],q["span"],q["instance"],q["entity"]))


def _ambiguous_segments(rows, review):
    """A shared axial interval can be a split bush. Do not assume full contact."""
    uncertain=set()
    by_face=defaultdict(list)
    for row in rows:
        if "engagement" in row:
            by_face[row["face"]].append(row)
    for i,members in by_face.items():
        names=set()
        active=[]
        for row in sorted(members,key=lambda r:r["engagement"]):
            a,b=row["engagement"]
            active=[p for p in active if p["engagement"][1]>a+.01]
            for prev in active:
                if row["name"]!=prev["name"]:
                    names.update([prev["name"],row["name"]])
            active.append(row)
        if names:
            uncertain.add(i)
            review.append(dict(faces=[i],instances=sorted(names),
                               reason="多个实例占用同一孔段，需辨认分瓣接触、替代配置或干涉"))
    return uncertain


def infer(part, assembly, mates=None, interfaces=None, components=None, *, rules=None):
    """返回模型几何、面组、证据、孔位置度范围和不确定事项。无文件写入、无 CAD 调用。"""
    fs = {f["j"]: f for f in part["faces"]}
    model = assembly["model"]
    if (model["n"] != len(fs) or model["config"] != part["config"]
            or dist(model["extents"], part["span"]) > .01):
        raise ValueError("装配引用和目标零件配置、几何范围或面数不一致")
    rules = rules or {}
    direct = _mate_index(fs, assembly["part"], mates or {}, components or {})
    interfaces = interfaces or {}
    flange = list(_flanges(fs, interfaces))
    hardware, mounts = assembly["assembly"], assembly["mounts"]
    groups, axes, review = [], [], []

    def group(role, ids, basis, controls, confidence="high", **extra):
        ids = sorted(set(ids))
        if not ids:
            return
        rule = rules.get(role, {})
        process = _PROCESS.get(role.removesuffix("_end"))
        ra = dict(ra_um=rule.get("ra_um"), option_um=process[0] if process else None,
                  rationale=process[1] if process else None)
        if role.endswith("_end") and process:
            ra["rationale"] = "配合轴向端面，按贴合刚度及压紧方式复核"
        g = dict(role=role, faces=ids, confidence=confidence, basis=basis,
                 face_color=[fs[i].get("fc") or fs[i].get("ftc") for i in ids],
                 roughness=ra, fit=rule.get("fit"), controls=controls,
                 values=rule.get("controls", {}), **extra)
        groups.append(g)

    known = {q["name"]: q for q in interfaces.get("leaves", ())}
    verified = {}
    for key, role, constraints in (("supports", "guide_seat", ["common_zone_flatness"]),
                                   ("contacts", "guide_stop", ["perpendicular_to_guide_seat"])):
        rows = hardware.get(key, ())
        ids = sorted({i for r in rows for i in r["faces"]})
        if not ids:
            continue
        normal = _unit(fs[ids[0]]["props"])
        if any(fs[i]["code"][0] != 4001 or _dot(_unit(fs[i]["props"]), normal) < .99999
               or abs(_station(fs[i])-_station(fs[ids[0]])) > .01 for i in ids):
            review.append(dict(faces=ids, reason="支承面不共面，需分组"))
            continue
        verified[role] = ids
        group(role, ids, "实体垫片厚度及滑块接触链与本体共面性", constraints,
              normal=normal, plane_offset=_station(fs[ids[0]]),
              contacts=[dict(faces=r["faces"], thickness=r["thickness"], via=r["intermediate"],
                             carrier=r["carrier"]) for r in rows])
    sites = verified.get("guide_seat", [])
    positions = _position(fs, part, mounts, sites, direct)
    for row in positions:
        row["value"] = rules.get(row["role"], {}).get("position")
        row["datum_faces"] = verified
    for block in assembly["axes"]:
        direction = _unit(block["direction"])
        center = block["center"]
        members = defaultdict(list)
        for x in block["members"]:
            i = x["face"]
            f = fs[i]
            u = f["props"]
            if (f["code"][0] != 4002 or abs(_dot(_unit(u[3:6]), direction)) < .99999
                    or _axis_gap(u[:3], center, direction) > .01 or abs(2*u[6]-x["diameter"]) > .005
                    or abs(x["shaft"]-2*u[6]) > .005):
                review.append(dict(faces=[i], reason="名义轴孔几何不一致，禁止自动套配合"))
                continue
            s, t = _interval(f, direction)
            if x["name"] in known:
                c, d = _interval({"code": [None, None, known[x["name"]]["box"]]}, direction)
                if min(t, d) <= max(s, c)+.001:
                    continue
            label = x.get("part_name") or ""
            members[(_role(label), x["diameter"], label)].append(x)
        ordered = sorted({x["face"] for rows in members.values() for x in rows})
        if not ordered:
            continue
        uncertain = _ambiguous_segments([x for rows in members.values() for x in rows],review)
        bearing = sorted({x["face"] for (role, _, _), rows in members.items() if role == "bearing"
                          for x in rows if x["face"] not in uncertain})
        axis = dict(direction=direction, center=center, bores=ordered, bearing_seats=bearing,
                    control="coaxiality_to_bearing_axis" if bearing else "check_rotation_reference")
        axes.append(axis)
        for (role, diameter, label), rows in members.items():
            ids = sorted({x["face"] for x in rows})
            names = sorted({x["name"] for x in rows})
            spans = [_interval(fs[i], direction) for i in ids]
            fit_basis = ("外圈与座孔的实际过盈取决于载荷方向、材料、温升及游隙"
                         if role == "bearing" else "公称相同，极限配合取决于配对件公差与拆装要求")
            candidates = set(block.get("mates", ()))
            segments = _contact_segments(rows, dict(zip(ids,spans)), candidates)
            exact = [r for r in rows if r.get("direct_mate",r["face"] in candidates)]
            direct_ids = sorted({r["face"] for r in exact})
            partial = len(segments) != len(rows)
            if partial:
                review.append(dict(faces=ids, reason="缺少实际配对圆柱的轴向端点，需重新采集装配"))
            confirm = partial or bool(uncertain.intersection(ids))
            group(role, ids, "配对件同轴、同径，配合段按两圆柱轴向交集核对",
                  [] if confirm else ["form_reference"] if role == "bearing"
                  else ["coaxiality_to_bearing_axis"] if bearing else [],
                  confidence="review" if confirm else "high", engagements=segments,
                  axis=center, diameter=diameter, intervals=[list(a) for a in spans], member=label,
                  instances=names, direct_mates=direct_ids, fit_basis=fit_basis)
            end_faces = defaultdict(list)
            for hit in flange:
                if hit["member"] not in names or len(hit["faces"]) != 1:
                    continue
                if abs(_dot(hit["normal"], direction)) < .99999:
                    continue
                i = hit["faces"][0]
                station = _dot(hit["point"], direction)
                adjacent = [q for q in segments if q["instance"] == hit["member"] and q["face"] not in uncertain
                            and min(abs(station-end) for end in q["span"]) <= max(.01,.025*diameter)]
                if not adjacent:
                    review.append(dict(faces=[i], instances=[hit["member"]],
                                       reason="重合端面未对应本实例的配合段端部，独立核实其用途"))
                    continue
                for q in adjacent:
                    if i not in q.setdefault("end_faces", []):
                        q["end_faces"].append(i)
                end_faces[_station(fs[i])].append((i, hit, adjacent))
            for hits in end_faces.values():
                land = sorted({i for i, h, _ in hits})
                matched = sorted({q["face"] for _, _, rows_at_end in hits for q in rows_at_end})
                group(role+"_end", land, "同轴配对件平面与本体平面反向重合，中心落在候选面包围范围",
                      ["perpendicular_to_seat_axis"], "medium", axis=center, seats=matched,
                      instances=sorted({h["member"] for _, h, _ in hits}),
                      member=label, station=round(_dot(hits[0][1]["point"], direction), 4),
                      entities=sorted({h["entity"] for _, h, _ in hits}))
        for i, f in fs.items():
            if f["code"][0] != 4002 or i in ordered:
                continue
            u = f["props"]
            if (abs(_dot(_unit(u[3:6]), direction)) > .99999 and _axis_gap(u[:3], center, direction) < .01
                    and any(abs(fs[j]["props"][6]-u[6]) < .005 for j in ordered)):
                review.append(dict(faces=[i], diameter=round(u[6]*2, 4), interval=list(_interval(f, direction)),
                                   reason="同轴同径但无实体配对段，保留独立工艺"))
    occupied = {i for g in groups for i in g["faces"]}
    index = defaultdict(set)
    for hit in flange:
        if "分度盘" in hit["label"]:
            index[tuple(hit["faces"])].add(hit["label"])
    for ids, names in index.items():
        if not occupied.intersection(ids):
            group("index_seat", ids, "分度盘端面同站位且法向相反，待核实各自环带",
                  ["common_zone_flatness", "perpendicular_to_rotation_axis"], "medium", members=sorted(names))
            review.append(dict(faces=list(ids), reason="多环带同一轴向站位，确认实际接触区域"))
    auxiliary = defaultdict(set)
    plane_contact = {(i, h["label"]) for h in flange for i in h["faces"]}
    alignment = []
    for i, entries in direct.items():
        if i in occupied or fs[i]["code"][0] != 4001:
            continue
        for kind, label in entries:
            if kind != 0 or not label:
                continue
            if "挡板" in label:
                if (i, label) not in plane_contact:
                    alignment.append(i)
                    continue
                plane = tuple(round(x, 5) for x in _unit(fs[i]["props"])) + (_station(fs[i]),)
                auxiliary["plate_seat", plane].add(i)
            elif "堵头" in label:
                auxiliary["plug_seat", ()].add(i)
    if alignment:
        review.append(dict(faces=sorted(set(alignment)), reason="挡板仅具对齐配合记录，不与接触台面合标"))
    for (role, plane), ids in auxiliary.items():
        if role == "plug_seat":
            review.append(dict(faces=sorted(ids), reason="堵头重合约束未必为密封工作面，不按整个面统一标注"))
        else:
            group(role, ids, "附件与本体重合配合，实际端面反向共面", [], "medium",
                  normal=list(plane[:3]), plane_offset=plane[3])
    parallels = []
    for k, a in enumerate(axes):
        for b in axes[k+1:]:
            if abs(_dot(a["direction"], b["direction"])) > .99999:
                parallels.append(dict(seats=[a["bearing_seats"], b["bearing_seats"]],
                                      nominal_spacing=round(_axis_gap(a["center"], b["center"], a["direction"]), 3),
                                      control="axis_parallelism", value=rules.get("axis_parallelism")))
    counts = Counter(tuple(fs[i]["fc"]) for g in groups for i in g["faces"] if fs[i].get("fc"))
    review.append(dict(reason="孔位置度数值及完整基准系需核对装配间隙和第三方向定位。配合、公差及Ra候选未经设计确认。"))
    result = dict(groups=groups, axes=axes, parallel_axes=parallels, position_groups=positions, review=review,
                model=dict(config=part["config"], face_count=len(fs), extents=part["span"]),
                color_evidence=[dict(rgb=list(c), matched_faces=n) for c, n in counts.most_common()],
                source="part geometry + physical assembly interfaces + mates")
    from turret_fixture import locate, from_geometry
    fixture = locate(result, primary_face=rules.get("primary_face"))
    if not fixture.get('complete') and part.get('bores'):
        candidate = from_geometry(part,filename=assembly['part'],mates=mates,components=components,
                                  primary_face=rules.get('primary_face'))
        # 已有实物接触的结果优先。部分接触链和四座识别相互矛盾时禁止补全。
        observed = {k:set(v) for k,v in fixture['faces'].items()}
        agreed = all(set(candidate['faces'].get(k,())) == v for k,v in observed.items())
        pad_faces = set(candidate['faces'].get('A1',()) + candidate['faces'].get('A2',()))
        if verified.get('guide_seat'):
            agreed &= set(verified['guide_seat']) <= pad_faces
        if verified.get('guide_stop'):
            agreed &= set(verified['guide_stop']) <= set(candidate['faces'].get('B',()))
        if candidate.get('complete') and rules.get('primary_face') is None:
            # A fallback using only concentric constraints must not undo a
            # rejection based on the observed contact intervals.
            proposed = set(candidate['faces'].get('C', ()))
            seen = [g for g in groups if 'engagements' in g and proposed.intersection(g['faces'])]
            carriers = {q['instance'] for g in seen if g['confidence']=='high'
                        for q in g['engagements'] if q['face'] in proposed
                        and q['direct_mate'] and q.get('end_faces')}
            if seen and len(carriers)!=1:
                review.append(dict(faces=sorted(proposed), reason="拟用定心孔缺少同实例的有效配合段和相邻端面"))
                candidate = dict(complete=False, reason=review[-1]['reason'],
                                 faces={k:v for k,v in candidate['faces'].items() if k!='C'},
                                 order=[k for k in candidate['order'] if k!='C'])
        if agreed and (candidate['complete'] or not observed and not verified):
            fixture = candidate
        elif not agreed:
            review.append(dict(reason='本体支承孔阵列与装配接触记录不一致，禁止自动指定挡肩'))
    result["fixture"] = fixture
    if fixture.get("complete"):
        for row in positions:
            if (row["control"] == "position" and row.get("pads") and
                    set(row["pads"]) <= set(fixture["faces"]["A1"]+fixture["faces"]["A2"])):
                row["datums"] = list(fixture["order"])
    else:
        review.append(dict(reason=fixture["reason"]))
    return result
