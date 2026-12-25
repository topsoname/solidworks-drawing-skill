"""采集已打开装配体的配合和接触几何，核对刀塔箱定位关系。

capture_assembly 只访问调用者传入的文档，不切换配置、不解除压缩。
analyze_assembly 接受同一份内存结果或其本地 JSON 副本，不需要启动 CAD。
输出包含实体、实例和工艺信息，应始终留在获准的本地工作区。
"""
from itertools import product
from math import isfinite
from ntpath import basename, isabs, normcase, normpath, splitext

import turret_datums
import turret_functional_faces
import turret_interfaces as contacts
import turret_scan


_IDENTITY = (1., 0., 0., 0., 1., 0., 0., 0., 1., 0., 0., 0., 1., 0., 0., 0.)


def _call(x):
    # pywin32 动态代理有时将无参数的方法暴露为属性。不能调用任意可调用的 COM 对象。
    return x() if type(x).__name__ in ("method", "function", "builtin_function_or_method") else x


def _vector(values, d=4):
    return [round(float(v) * 1000, d) for v in values]


def _snapshot(scan):
    return {key: getattr(scan, key) for key in ("faces", "wizards", "features", "bores", "config", "span")}


def _path(name):
    if not name or not isabs(str(name)):
        raise ValueError("请提供完整的零件路径")
    return normcase(normpath(str(name)))


def _configuration(doc):
    return turret_scan._configuration(doc, _call)


def _matrix(component):
    a = list(_call(_call(component.Transform2).ArrayData))
    if len(a) < 13 or not all(isfinite(x) for x in a[:13]) or abs(a[12]-1.) > 1e-7:
        raise ValueError("不能将非单位比例的装配变换用于实物匹配")
    basis = [a[j:j+3] for j in (0, 3, 6)]
    if any(abs(contacts.dot(x, y) - (i == j)) > 1e-6
           for i, x in enumerate(basis) for j, y in enumerate(basis)):
        raise ValueError("装配变换的方向轴不正交")
    return a


def _box(box, transform):
    if len(box) != 6 or not all(isfinite(x) for x in box) or any(
            a > b for a, b in zip(box[:3], box[3:])):
        raise ValueError("组件的空间范围无效")
    corners = [transform(c) for c in product(*zip(box[:3], box[3:]))]
    return [pick(p[j] for p in corners) for pick in (min, max) for j in range(3)]


def _local_frame(matrix, target):
    """将装配中的组件坐标系换算到目标零件，避免误用装配原点和轴向。"""
    point, direction = contacts._move(matrix, target)
    basis = [t for i in (0, 3, 6) for t in direction(_IDENTITY[i:i+3])]
    return basis + [x/1000 for x in point((0., 0., 0.))] + [1., 0., 0., 0.]


def _label(doc, config, key):
    if not key:
        return {}
    for scope in (config, ""):
        try:
            value = doc.GetCustomInfoValue(scope, key)
        except Exception:
            continue
        if isinstance(value, str) and value.strip():
            return {"名称": value.strip()}
    return {}


def _surfaces(doc):
    for body in doc.GetBodies2(0, False) or ():
        for face in _call(body.GetFaces) or ():
            surface = _call(face.GetSurface)
            kind = int(_call(surface.Identity))
            if kind not in (4001, 4002):
                continue
            params = list(_call(face.Normal)) if kind == 4001 else _vector(_call(surface.CylinderParams))
            if len(params) != (3 if kind == 4001 else 7) or not all(map(isfinite, params)):
                raise ValueError("组件配合面的参数不完整")
            box = _box(_vector(turret_scan.face_bounds(face)), lambda p: p)
            item=dict(typ=kind, box=box, p=params, inside=bool(_call(face.FaceInSurfaceSense)))
            if kind==4002:
                item["area"]=round(_call(face.GetArea)*1.e6,5)
            yield item


def _mate_entity(entity):
    component = _call(entity.ReferenceComponent)
    face = _call(entity.Reference)
    surface = _call(face.GetSurface)
    kind = int(_call(surface.Identity))
    if kind not in (4001, 4002):
        raise ValueError("非平面或圆柱配合")
    result = dict(file=basename(_call(component.GetPathName)), name=_call(component.Name2),
                  ref=_box(_vector(turret_scan.face_bounds(face)), lambda p: p), kind=kind,
                  area=float(_call(face.GetArea))*1e6)
    if kind == 4002:
        result["cyl"] = _vector(_call(surface.CylinderParams))
    return result


def _mates(target, file, accepted, issues):
    name = _call(target.Name2)
    result = []
    for mate in _call(target.GetMates) or ():
        try:
            kind = int(_call(mate.Type))
            if kind not in (0, 1, 5):
                continue
            count = int(_call(mate.GetMateEntityCount))
            if count != 2:
                raise ValueError("多实体配合需要独立复核")
            entities = [_mate_entity(mate.MateEntity(i)) for i in range(count)]
            own = [e for e in entities if normcase(e["file"]) == normcase(file) and e["name"] == name]
            if len(own) != 1:
                raise ValueError("配合不唯一属于所选实例")
            other = next(e for e in entities if e is not own[0])
            if normcase(other["file"]) == normcase(file) or (
                    other["name"], normcase(other["file"])) not in accepted:
                raise ValueError("配对件未解析或配合两端的零件重名")
            own[0]["file"] = file
            result.append(dict(kind=kind, entities=entities))
        except Exception as exc:
            issues.append(dict(reason="配合实体需要人工复核", cause=type(exc).__name__))
    return dict(where=name, mates=result)


class _Occurrence:
    """Read a component once. The object lives only inside one read-only assembly call."""
    def __init__(self,c):
        self.proxy=c
        self.file=_call(c.GetPathName)
        self.path=_path(self.file) if self.file else None
        self.error=None
        if not self.path or not self.path.endswith('.sldprt'):
            return
        try:
            self.name=_call(c.Name2)
            self.config=_call(c.ReferencedConfiguration)
            self.key=self.path,self.config
            if not self.name or not self.config:
                raise ValueError("组件实例或配置不唯一")
            self.model=_call(c.GetModelDoc2)
            if (self.model is None or _path(_call(self.model.GetPathName))!=self.path
                    or _configuration(self.model)!=self.config):
                raise ValueError("组件未解析、引用或活动配置不符")
            self.bounds=_box(_vector(c.GetBox(False, False)),lambda p:p)
            self.transform=_matrix(c)
        except Exception as exc:
            self.error=exc

    def verify(self):
        if (_configuration(self.model)!=self.config or _call(self.proxy.Name2)!=self.name
                or _call(self.proxy.ReferencedConfiguration)!=self.config
                or self.path!=_path(_call(self.proxy.GetPathName))
                or _matrix(self.proxy)!=self.transform):
            raise ValueError('采集期间实例、配置或变换已改变')


def _surface_subset(scan):
    """Reuse a full inspection if this counterpart is itself a requested target."""
    for r in scan['faces']:
        kind,area,box=r['code']
        if kind not in (4001,4002):
            continue
        params=r['props']
        if len(params)!=(3 if kind==4001 else 7) or not all(map(isfinite,params)):
            raise ValueError("组件配合面的参数不完整")
        item=dict(typ=kind,box=_box(box,lambda p:p),p=params,inside=r["rev"])
        if kind==4002:
            item["area"]=area
        yield item


def capture_assemblies(assembly_doc, targets, *, name_property='名称', source_paths=None):
    """Scan each requested file/configuration once, preserving instance-local contacts."""
    assembly_config=_configuration(assembly_doc)
    paths=[_Occurrence(c) for c in assembly_doc.GetComponents(False) or ()]
    if source_paths is not None:source_paths.extend(c.file for c in paths)
    leaves=[c for c in paths if c.path and c.path.endswith('.sldprt')]
    wanted=[]
    used=set()
    for spec in targets:
        path=_path(spec['part'])
        if not path.endswith('.sldprt'):raise ValueError("目标应为独立零件文件")
        candidates=[c for c in leaves if c.path==path and
                    (not spec.get('instance') or getattr(c,'name',None)==spec['instance']) and
                    (not spec.get('config') or getattr(c,'config',None)==spec['config'])]
        if len(candidates)!=1:
            raise ValueError("目标不存在或有多个实例，请指定唯一的 instance、config")
        target=candidates[0]
        if target.error:raise ValueError("目标未解析或装配引用和目标活动配置不一致") from target.error
        if target.name in used:
            raise ValueError("请求中同一装配实例重复")
        used.add(target.name)
        wanted.append((target,basename(str(spec['part']))))
    if not wanted:raise ValueError("未选择零件")
    props,scans,surfaces={},{},{}
    for target,file in wanted:
        if target.key not in scans:
            scan=_snapshot(turret_scan.scan_model(target.model,_call,_vector))
            if scan['config']!=target.config:raise ValueError("扫描配置与目标不符")
            scans[target.key]=scan
    for c in leaves:
        if not c.error and c.key not in props:
            props[c.key]=_label(c.model,c.config,name_property)
    results=[]
    read=set()
    for target,file in wanted:
        name=target.name
        parts,members,labels,ids,accepted,issues={},[],{},{},set(),[]
        seen={name}
        to_target,_=contacts._move(_IDENTITY,target.transform)
        read.add(target)
        for c in leaves:
            if c is target:continue
            try:
                if c.error:raise c.error
                if c.name in seen:raise ValueError('组件实例不唯一')
                seen.add(c.name)
                key=c.key
                if key not in ids:
                    ids[key]="component"+str(len(ids))+"@"+c.config
                    labels.setdefault(normcase(basename(c.file)),set()).add(props[key].get('名称',''))
                if any(hi+1<lo or end+1<start for lo,hi,start,end in
                       zip(target.bounds[:3],target.bounds[3:],c.bounds[:3],c.bounds[3:])):
                    continue
                k=ids[key]
                if key not in surfaces:
                    faces=list(_surface_subset(scans[key]) if key in scans else _surfaces(c.model))
                    if not faces:raise ValueError("配对件缺少有效的平面或外圆")
                    surfaces[key]=dict(part=splitext(basename(c.file))[0],active=c.config,
                                       props=props[key],faces=faces)
                parts[k]=surfaces[key]
                xf=_local_frame(c.transform,target.transform)
                members.append(dict(key=k,name=c.name,box=_box(c.bounds,to_target),xf=xf))
                accepted.add((c.name,normcase(basename(c.file))))
                read.add(c)
            except Exception as exc:
                issues.append(dict(reason="组件缺少可信的配置、实体或变换",cause=type(exc).__name__))
        mates=_mates(target.proxy,file,accepted,issues)
        models={key:{"名称":next(iter(values))} for key,values in labels.items() if len(values)==1}
        for mate in mates["mates"]:
            for entity in mate["entities"]:
                if entity["file"]!=file:entity["file"]=normcase(entity["file"])
        results.append(dict(file=file,instance=name,assembly_config=assembly_config,part=scans[target.key],
                       components=dict(models=models),mates=mates,interfaces=dict(parts=parts,leaves=members),
                       issues=issues))
    for c in read:c.verify()
    if _configuration(assembly_doc)!=assembly_config:raise ValueError("采集期间装配配置已改变")
    return results


def capture_assembly(assembly_doc, part_path, *, instance=None, config=None, name_property="名称",
                     source_paths=None):
    """按完整路径、实例 Name2 和引用配置锁定目标。重复实例必须显式消歧。"""
    return capture_assemblies(assembly_doc,[dict(part=part_path,instance=instance,config=config)],
                              name_property=name_property,source_paths=source_paths)[0]


def _verified_axes(axes, mates, file, faces, interfaces):
    """同一孔壁可以配合不同实例，轴向重合不能把甲的配合转给乙。"""
    labels = {leaf["name"]: leaf["key"] for leaf in interfaces["leaves"]}
    if len(labels) != len(interfaces["leaves"]):
        raise ValueError("不能区分同名配对件实例")
    rows = {}
    for group in axes:
        for hit in group["members"]:
            hit["direct_mate"] = False
            if abs(hit["diameter"]-hit["shaft"]) <= .005:
                rows.setdefault(hit["face"], []).append(hit)
        group["mates"] = []
    direct, verified, rejected = set(), [], []
    for mate in mates["mates"]:
        if mate["kind"] != 1:
            verified.append(mate)
            continue
        link = contacts.match([mate], faces, file)
        peer = [x for x in mate["entities"] if x["file"] != file]
        candidates = []
        if len(peer) == len(link) == 1 and peer[0]["kind"] == 4002:
            other = peer[0]
            target = link[0]["face"]
            hits = rows.get(target, ())
            # A long bore can host different members at opposite ends.
            # Match the actual occurrence and its exact cylindrical entity.
            for q in hits:
                if q["name"] != other["name"]:
                    continue
                part = interfaces["parts"][labels[q["name"]]]
                face = part["faces"][q["entity"]]
                if (normcase(part["part"]) == normcase(splitext(other["file"])[0])
                        and len(other["ref"]) == 6
                        and all(abs(a-b) <= .01 for a, b in zip(other["ref"], face["box"]))):
                    candidates.append(q)
        if len(candidates) == 1:
            verified.append(mate)
            candidates[0]["direct_mate"] = True
            direct.add(candidates[0]["face"])
        else:
            rejected.append(dict(reason="同轴配合未唯一对应到实测配对实例和配合圆柱"))
    for group in axes:
        group["mates"] = sorted(direct.intersection(group.get("bores",group.get("journals",()))))
    return dict(mates, mates=verified), rejected


def _shaft_groups(axes,faces,interfaces,review):
    """Shaft intervals in the target frame, separate from bore datum candidates."""
    from math import pi
    rows=[q for axis in axes for q in axis["members"]]
    parts={v["name"]:interfaces["parts"][v["key"]] for v in interfaces["leaves"]}
    busy=turret_functional_faces._ambiguous_segments(rows,review)
    result=[]
    def full(area,d,span):
        expect=pi*d*(span[1]-span[0])
        return area is not None and abs(area-expect)<max(.02,expect*.00002)
    for q in rows:
        i=q["face"]
        peer=parts[q["name"]]["faces"][q["entity"]]
        target=faces[i]
        land=q["shaft_span"]
        hole=[q["start"],q["stop"]]
        reasons=[]
        if abs(q["diameter"]-q["shaft"])>.005:
            reasons.append("轴颈和孔径实值有差异，需核对设计配合")
        if target.get("shop_stock"):
            reasons.append("轴颈候选在确认的毛坯面上")
        if (not full(target["code"][1],q["shaft"],land)
                or not full(peer.get("area"),q["diameter"],hole)):
            reasons.append("非整周圆柱或轮廓有中断，轴向投影范围不足以证明接触")
        if q["delta"]>.005:
            reasons.append("装配轴线有偏移，需核实定心关系")
        for message in reasons:
            review.append(dict(faces=[i],instances=[q["name"]],reason=message))
        result.append(dict(face=i,role="shaft",member=q["name"],bore_entity=q["entity"],
                           diameter=q["shaft"],bore_diameter=q["diameter"],
                           center=q["center"],direction=q["axis"],shaft_span=land,
                           bore_span=hole,engagement=q["engagement"],length=q["length"],
                           direct_mate=q["direct_mate"],delta=q["delta"],
                           status="review" if i in busy or reasons else "geometry"))
    return result


def analyze_assembly(evidence, *, rules=None):
    """把配合、实体轴向交集、支承接触链、检具定位及关键孔位置度范围合并。

    仅返回选面和要求候选。未核准的配合、精度和粗糙度不据此写成生产要求。
    """
    part, interfaces = evidence["part"], evidence["interfaces"]
    faces, file = part["faces"], evidence["file"]
    if [f["j"] for f in faces] != list(range(len(faces))):
        raise ValueError("输入实体面序号和拓扑引用不一致")
    mates = evidence["mates"]
    if not evidence["instance"] or mates["where"] != evidence["instance"]:
        raise ValueError("配合清单和目标实例不一致")
    for mate in mates["mates"]:
        own = [e["name"] for e in mate["entities"] if e.get("file") == file]
        if own != [evidence["instance"]]:
            raise ValueError("配合来自不同目标实例")
    links = contacts.match(mates["mates"], faces, file)
    prior = turret_datums.infer(faces, part["bores"], part["wizards"])
    hardware = contacts.match_stack(faces, _IDENTITY, interfaces, prior["A"], links)
    axes = contacts.fit_axes(faces, _IDENTITY, interfaces, links)
    outer = contacts.fit_axes(faces, _IDENTITY, interfaces, links, exterior=True)
    verified, rejected = _verified_axes(axes+outer, mates, file, faces, interfaces)
    pads = []
    for pad in prior["pads"]:
        pads.append(dict(face=pad["face"],
                         holes=[h["face"] for h in pad["holes"] if h["kind"] in ("open", "counterbored")],
                         threads=[h["face"] for h in pad["holes"] if h["kind"] == "tapped"]))
    summary = dict(part=file, model=dict(n=len(faces), config=part["config"], extents=part["span"]),
                   axes=axes, assembly=hardware, mounts={"pads": pads})
    result = turret_functional_faces.infer(part, summary, verified, interfaces,
                                            evidence["components"], rules=rules)
    result["review"].extend(evidence.get("issues", ()))
    result["review"].extend(rejected)
    if hardware.get("uncertain") or hardware.get("candidates"):
        result["review"].append(dict(reason="支承或挡肩存在多条可能的接触链，需确认实际装夹方式"))
    if len(links) != len(mates["mates"]):
        result["review"].append(dict(reason="部分配合未能唯一还原为目标零件上的匹配面"))
    result["shaft_interfaces"] = _shaft_groups(outer,faces,interfaces,result["review"])
    result["contacts"] = hardware
    from bearing_interfaces import inspect
    inspect(result,faces,interfaces,axes,outer,links,(rules or {}).get('bearing_conditions',{}))
    return result
