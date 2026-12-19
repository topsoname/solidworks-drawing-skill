"""共起点尺寸换为相邻尺寸的离线方案与重建验收。

普通排版应优先使用 turret_continuous。只有工艺人员已逐项确认允许改换
起算关系、排除功能尺寸及一般公差累积影响，才传入 approved 名单。
输入为同件 turret_proof.take 的读回结果。这里只计算、核验，不写回 CAD。
"""
from decimal import Decimal
from math import isfinite, tau
import re

from turret_compact import interval
from turret_continuous import measured
from turret_moves import _locked
from turret_proof import _index


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _dot(a, b):
    return sum(u*v for u, v in zip(a, b))


def _station(target, arc, m, direction):
    """用零件三维端点、孔心及本视图变换核对尺寸段两端。"""
    if target[0] == "vertex":
        points = [target[1]]
    elif target[0] == "edge" and target[1][0] == "line":
        points = target[1][1:3]
    elif target[0] == "edge" and target[1][0] == "circle":
        curve = target[1]
        _require(arc == 1 and abs(curve[4]-tau) < 1e-6
                 and abs(abs(_dot(curve[2], m[2:9:3])) - 1.) < 1e-6,
                 "仅允许正视整圆的真实孔心定位")
        points = [curve[1]]
    else:
        raise ValueError("换链端点必须为可核实的顶点、投影边或孔中心")
    stations = []
    for point in points:
        _require(len(point) == 3 and all(map(isfinite, point)), "缺少三维端点")
        xy = [1000*m[i+9] + m[12]*_dot(point, m[i:9:3]) for i in (0, 1)]
        stations.append(_dot(xy, direction))
    _require(max(stations)-min(stations) < .002, "投影边的起算位置不唯一")
    return sum(stations)/len(stations)


def _span(row, transform):
    d = row.get("dimension", {})
    _require(row.get("kind") == 4 and d.get("type") in (2, 11, 12) and not d["hole"]
             and not d.get("par") and d["tolerance"]["type"] == 0 and row.get("visible", 1) == 1
             and len(row["targets"]) == len(d.get("arc", ())) == 2
             and not any(d["fields"]) and len(row.get("text", ())) == 1 and row.get("placement"),
             "只接受无特殊要求且有两个真实附着对象的普通定位尺寸")
    value = 1000*d["value"]
    text = row["text"][0][0].strip()
    _require(re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text) and abs(float(text)-value) <= .00001,
             "换链前后须能从显示数字准确反算定位尺寸")
    angle = row["placement"][0][1]
    _require(angle is not None and isfinite(angle) and value > 0 and isfinite(value), "无效尺寸或读数方向")
    item = dict(t=4, type=d["type"], value=value, p=row["position"], text=[[angle]],
                line=[[*a, *b] for a, b in row.get("lines", ())])
    seg = interval(item, transform[12])
    _require(seg is not None, "读回尺寸段缺失或跨距不唯一")
    stations = [_station(t, a, transform, seg["axis"]) for t, a in zip(row["targets"], d["arc"])]
    x, y = sorted(stations)
    _require(abs(x-seg["lo"]) < .005 and abs(y-seg["hi"]) < .005
             and abs((y-x)/transform[12]-value) < .002, "尺寸两端和真实附着几何不一致")
    return dict(seg, stations=stations, value=Decimal(text), row=row)


def _pair(left, right):
    return left == right or left[::-1] == right


def _independent(proof, view, names):
    for item in [*proof["records"], *proof["auxiliary"]]:
        if item.get("view") != view:
            continue
        for ref in item.get("targets", ()):
            if ((ref[0] == "dimension" and ref[1] in names)
                    or (ref[0] == "annotation" and ref[1] == 4 and ref[2] in names)):
                raise ValueError("所选尺寸仍被基准、形位公差或其它标注引用")


def plan_rechain(proof, view, approved):
    """只处理同一视图、同侧、相同起算实体的指定普通尺寸。最近一段保留。

    jobs 的 targets 是几何签名，不能当作实体枚举号。应在工作副本中按原生
    实体关系逐一重取，用 turret_writer.dimension 创建新尺寸，先读回再撤旧。
    """
    records = _index(proof)
    names = list(approved)
    _require(len(names) >= 2 and len(names) == len(set(names)), "至少需要两条不同的已核准尺寸")
    _require(all((view, name) in records for name in names), "视图或尺寸不属于本次凭证")
    _independent(proof, view, names)
    m = proof["views"][view]["transform"]
    _require(len(m) >= 13 and all(map(isfinite, m)) and m[12] > 0, "视图变换无效")
    group = [_span(records[view, name], m) for name in names]
    _require(len({s["angle"] for s in group}) == 1, "不同方向的尺寸不允许换链")
    shared = [t for t in group[0]["row"]["targets"] if all(t in s["row"]["targets"] for s in group)]
    _require(len(shared) == 1, "必须有且仅有一个共用的三维起点")
    origin = shared[0]
    for item in group:
        refs = item["row"]["targets"]
        i = refs.index(origin)
        item["end"] = refs[1-i]
        item["sign"] = 1 if item["stations"][1-i] > item["stations"][i] else -1
    _require(len({s["sign"] for s in group}) == 1, "起点两侧应分别处理")
    group.sort(key=lambda s: s["value"])
    jobs = []
    for prior, current in zip(group, group[1:]):
        delta = current["value"]-prior["value"]
        _require(delta > 0, "终点站位重复，无法安全换链")
        targets = [prior["end"], current["end"]]
        _require(not any(k == view and _pair(row["targets"], targets)
                         for (k, _), row in records.items()), "已有相同端点的关联尺寸，应先排除重复或封闭")
        jobs.append(dict(old=current["row"]["name"], previous=prior["row"]["name"],
                         targets=targets, span_mm=float(delta), from_origin_mm=float(current["value"])))
    return dict(view=view, anchor=group[0]["row"]["name"], origin=origin, direction=group[0]["sign"],
                angle=group[0]["angle"], jobs=jobs)


def verify_rechain(before, after, view, approved, replacements):
    """按旧名到新名的映射验收已重建的整张图，核实未主动编辑的关联对象。"""
    plan = plan_rechain(before, view, approved)
    old, new = _index(before), _index(after)
    _require(all(before[k] == after[k] for k in ("version", "sheet", "model", "views", "auxiliary")),
             "换链过程中模型、图纸、视图或辅助信息改变")
    _require(set(replacements) == {j["old"] for j in plan["jobs"]}
             and len(set(replacements.values())) == len(replacements), "需要全部替换项的一一映射")
    retired = {(view, name) for name in replacements}
    fresh = {(view, name) for name in replacements.values()}
    _require(not (fresh & set(old)) and set(new) == (set(old)-retired) | fresh,
             "新旧条目混用，或存在未登记的增删项")
    _independent(after, view, [plan["anchor"], *replacements.values()])
    for key in set(old)-retired:
        a, b = old[key], new[key]
        _require(_locked(a) == _locked(b) and a.get("font") == b.get("font") and a["text"] == b["text"],
                 f"{key} 其它标注的工艺、显示或目标发生变化")
    m = after["views"][view]["transform"]
    previous = plan["anchor"]
    running = _span(new[view, previous], m)["value"]
    joints = measured(after)
    for job in plan["jobs"]:
        name = replacements[job["old"]]
        row, source = new[view, name], old[view, job["old"]]
        current = _span(row, m)
        _require(_pair(row["targets"], job["targets"]) and current["angle"] == plan["angle"],
                 f"{name} 换链后端点或方向不符")
        _require(row["dimension"].get("precision") == source["dimension"].get("precision")
                 and row.get("font") == source.get("font") and row["text"][0][1] == source["text"][0][1],
                 f"{name} 数字精度或字高不符")
        first, last = (previous, name) if plan["direction"] > 0 else (name, previous)
        _require((view, first, last) in joints, f"{name} 尺寸段未在同一层实际接续")
        running += current["value"]
        _require(running == _span(source, m)["value"], f"{name} 换链后无法反算原始定位")
        previous = name
    return len(plan["jobs"])
