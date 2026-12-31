"""从已打开的单零件工程图采集核对所需的多页几何、原生标注和实体挂接。

仅适用于当前明确获准复核的图纸。采集期间会激活图纸页并恢复原页，
不选择要素、不保存文档。调用者在进入前负责完成重建和刷新显示。
快照含加工数据及本机引用，不能用作公开测试数据。
"""
from types import SimpleNamespace

from assembly_review import _call, _configuration, _path, _snapshot, _vector
import turret_bore_policy
import turret_face_policy
import turret_proof
import turret_scan


def _sheet_views(drawing, sheet):
    # 首项为图纸格式，图签、图例与隐藏符号库都不能充当工件上的实际标注。
    view = _call(_call(drawing.GetFirstView).GetNextView)
    result = {}
    while view is not None:
        name = _call(view.GetName2)
        if not name or name in result:
            raise ValueError(f"图纸 {sheet} 存在未命名或重名视图")
        result[name] = view
        view = _call(view.GetNextView)
    return result


def _active(drawing):
    return _call(_call(drawing.GetCurrentSheet).GetName)


def _activate(drawing, sheet):
    if _active(drawing) == sheet:
        return
    if not drawing.ActivateSheet(sheet) or _active(drawing) != sheet:
        raise ValueError(f"未能激活目标页 {sheet}")


def _native(ann, key, drawing_doc):
    # 与新件写入器的读回格式一致，保留孔向导字段和实际显示结果。
    from turret_native import display
    row = display(SimpleNamespace(vector=_vector, call=_call, m=drawing_doc), key, ann)
    if ann.GetType == 4:
        dim = ann.GetSpecificAnnotation
        row["fields"] = [dim.GetText(j) or "" for j in range(1, 9 if row.get("hole") else 5)]
    return row


def _read_marks(key, view, edges, drawing_doc):
    geometry = turret_proof._Geometry(_call(view.GetName2), _call)
    geometry.owner = view
    geometry.scale = float(_call(view.ScaleDecimal))
    native, policy, seen = [], {}, set()
    by_id = turret_scan._Objects()
    for i, edge in edges.items():
        previous = by_id.find(edge)
        by_id.put(edge, i if previous is None else -1)

    def entity(obj):
        if obj is None:
            return None
        index = by_id.find(obj)
        if index == -1:
            raise ValueError("同一代理在本视图内存在多个投影边候选")
        return index if index is not None else geometry.target(obj)

    local = list(_call(view.GetAnnotations) or ())
    errors = []
    for ann in local:
        if ann.GetType not in (2, 4, 5, 7):
            continue
        name = ann.GetName
        if not name or name in seen:
            raise ValueError(f"视图 {key} 存在重名或无名标注")
        seen.add(name)
        try:
            raw = _native(ann, key, drawing_doc)
            row = turret_proof._annotation(ann, name, geometry)
            if "visible" not in row:
                raise ValueError("无法确认标注是否可见")
            row["view"] = key
            row["objects"] = [entity(o) for o in ann.GetAttachedEntities3 or ()]
            native.append(raw)
            policy[name] = row
        except Exception as exc:
            errors.append(f"{key}/{name}，{exc}")
    for reference in geometry.links:
        same = [a for a in local if a.GetName == reference.GetName and a.GetType == reference.GetType]
        if len(same) != 1 or same[0] != reference:
            errors.append(f"{key}/{reference.GetName} 关联跨视图或不唯一")
    if errors:
        raise turret_proof.ProofError(errors)
    return native, dict(ann=policy)


def _fresh(drawing):
    if _call(_call(drawing.Extension).NeedsRebuild2):
        raise ValueError("文档仍待重建，不能复用过期投影")


def capture_drawing(drawing_doc, part_path):
    """核对完整零件路径、引用配置和视图名，生成两个审查器共用的输入。

    返回 part、reference、policy、geometry。跨页视图以页序号和原生名称联合区分。
    同页重名、异件引用、异配置或未解析的挂接中止采集，不能当成零缺陷。
    """
    target = _path(part_path)
    if not target.endswith(".sldprt"):
        raise ValueError("必须指定本件原生零件的完整路径")
    current = _active(drawing_doc)
    sheets = list(_call(drawing_doc.GetSheetNames) or ())
    if current not in sheets or len(set(sheets)) != len(sheets):
        raise ValueError("活动图纸页或页名称无效")
    _fresh(drawing_doc)
    scan = None
    reference, policy, geometry = {}, dict(items={}, errors=[]), []
    try:
        for ordinal, sheet in enumerate(sheets, 1):
            _activate(drawing_doc, sheet)
            _fresh(drawing_doc)
            views = _sheet_views(drawing_doc, sheet)
            if not views:
                raise ValueError(f"图纸 {sheet} 没有模型视图")
            mapped = {}
            for name, view in views.items():
                doc = _call(view.ReferencedDocument)
                if doc is None or _path(_call(doc.GetPathName)) != target:
                    raise ValueError(f"{sheet}/{name} 未解析或指向其它文件")
                if scan is None:
                    scan = turret_scan.scan_model(doc, _call, _vector)
                if (_call(view.ReferencedConfiguration) != scan.config
                        or _configuration(doc) != scan.config):
                    raise ValueError(f"{sheet}/{name} 引用的配置不一致")
                key = f"{ordinal}/{name}" if len(sheets) > 1 or name == sheet else name
                if key == sheet or key in mapped or key in policy["items"]:
                    raise ValueError("无法唯一确定视图所在图纸")
                mapped[key] = view
            data = turret_scan.scan_views(mapped, scan, _call, _vector)
            geometry.append(dict(geo=data.G, adj=data.A, views=data.views))
            page = reference[sheet] = dict(views={}, ann={})
            for key, view in mapped.items():
                page["views"][key] = dict(data.views[key], pos=_vector(_call(view.Position)),
                                          cfg=_call(view.ReferencedConfiguration))
                native, records = _read_marks(key, view, data.E[key], drawing_doc)
                page["ann"][key] = native
                policy["items"][key] = records
                matrix = list(_call(_call(view.ModelToViewTransform).ArrayData))
                if (_active(drawing_doc) != sheet or matrix != data.views[key]["mat"]
                        or _call(view.ReferencedConfiguration) != scan.config):
                    raise ValueError("读取标注期间视图或配置发生改变")
            _fresh(drawing_doc)
        if list(_call(drawing_doc.GetSheetNames)) != sheets:
            raise ValueError("读取期间图纸页顺序发生改变")
    finally:
        _activate(drawing_doc, current)
    return dict(part=_snapshot(scan), reference=reference, policy=policy, geometry=geometry)


def audit_drawing(evidence):
    """离线核对一份采集结果。返回各自的详细发现，不以通过读取代替工艺验收。"""
    part = evidence["part"]
    native, policy, geometry = (evidence[k] for k in ("reference", "policy", "geometry"))
    if not native or not geometry or policy.get("errors"):
        raise ValueError("无法核对空白或不完整的读回结果")
    keys = [k for page in geometry for k in page["views"]]
    if not keys or len(set(keys)) != len(keys) or set(keys) != set(policy["items"]):
        raise ValueError("视图几何与标注清单的范围不一致")
    remaining = set(keys)
    for page in native.values():
        if not set(page["views"]) <= remaining or set(page["views"]) != set(page["ann"]):
            raise ValueError("图纸页的原生视图清单不完整或重复")
        remaining.difference_update(page["views"])
        for key, items in page["ann"].items():
            index = policy["items"][key]["ann"]
            if len(items) != len(index) or {a["n"] for a in items} != set(index):
                raise ValueError("原生标注和几何挂接不匹配")
            for item in items:
                row = index[item["n"]]
                if (row.get("error") or row.get("view") != key or row["kind"] != item["t"]
                        or row["name"] != item["n"]):
                    raise ValueError("原生挂接的视图、名称或类型不符")
    if remaining:
        raise ValueError("有投影视图缺少对应的原生图纸页")
    bores = turret_bore_policy.compare(part, native, policy, *geometry)
    faces = turret_face_policy.audit(part, native, policy, geometry)
    issues = []
    for category in ("missing", "duplicates", "merges"):
        issues.extend(dict(group="bores", kind=category, detail=d) for d in bores[category])
    # 缺失的分布圆已计入 missing。其余异常按实测分布圆报告，每圈一项。
    pitch_reasons = {
        "duplicate": "同一视图的同一分布圆重复标注，请核对关联尺寸",
        "radius_to_diameter": "分布圆标成了半径，请改用直径尺寸",
    }
    for row in bores["pitch_circles"]:
        reason = pitch_reasons.get(row["status"])
        if reason:
            issues.append(dict(group="bores", kind="pitch", view=row["view"], name=row["name"],
                               detail=dict(row, role="pitch", reason=reason)))
    for row in bores["callouts"]:
        for item in row["issues"]:
            issues.append(dict(group="bores", kind="callout", view=row["view"], name=row["name"], detail=item))
    for category in ("conflicts", "duplicates", "issues"):
        issues.extend(dict(group="faces", kind=category, detail=d) for d in faces[category])
    for key in ("undefined_datums", "duplicate_datums", "arrow_review", "mounting_holes_need_position_review"):
        if faces["checks"].get(key):
            issues.append(dict(group="faces", kind=key, detail=faces["checks"][key]))
    from annular_plate import audit_sizes
    sizes = audit_sizes(part, policy, geometry)
    checked = ['孔注与分布圆', '面标注和基准引用']
    if sizes:
        checked.append('平法兰外径、中心孔直径和厚度')
        for size in sizes:
            if not size['matches']:
                issues.append(dict(group='sizes',kind='unverified',detail=dict(
                    size,reason='未找到关联到对应实体边的可见实测尺寸，请核实')))
    scope = dict(checked=checked, whole_drawing=False,
                 limit='仅报告上述专项检查。未验收整图尺寸完整性、公差、工艺和可制造性。')
    return dict(bores=bores, faces=faces, sizes=sizes, scope=scope, issues=issues)


def review_drawing(drawing_doc, part_path):
    """直接核对用户指定的活动工程图。不会启动、关闭或写回 SOLIDWORKS。"""
    return audit_drawing(capture_drawing(drawing_doc, part_path))
