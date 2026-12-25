"""Independent native check on two temporary bodies, without saving a document."""
from math import dist, isclose, pi, sqrt
from process_chain import fields, require
from process_projection import vector
from process_edge_projection import project_point


def _frame(plan):
    x, y, view = map(vector, plan['basis'])
    side = plan['cut_side']
    cross = x if side in ('left', 'right') else y
    if side in ('left', 'bottom'):
        cross = tuple(-i for i in cross)
    return view, cross


def _box(plan):
    view, side = _frame(plan)
    origin = [float(x)/1000 for x in plan['axis_point_mm']]
    center_xy = project_point(origin, plan['basis'])
    half = .001 + max(abs(float(x)/1000-c) for row in plan['section_boundary']
                      for p in row['ends_mm'] for x, c in zip(p, center_xy))
    center = [a+(i+j)*half for a, i, j in zip(origin, view, side)]
    center[2] -= half
    return (*center, half)


def _cutter(api, box):
    """Extrude a square in a separate, unsaved blank document."""
    from turret_delivery import TEMPLATES
    x, y, z, h = box
    scratch = api.sw.NewDocument(str(TEMPLATES.part_template), 0, 0., 0.)
    require(scratch and not scratch.GetPathName, '创建临时切块的独立空白零件失败')
    try:
        plane = next(f for f in api.feat(scratch) if f.GetTypeName2 == 'RefPlane')
        require(plane.Select2(False, 0), '无法选取切块基准面')
        sk = scratch.SketchManager
        sk.InsertSketch(True)
        corners = [(x-h, y-h), (x+h, y-h), (x+h, y+h), (x-h, y+h)]
        sk.AddToDB = True
        try:
            for a, b in zip(corners, corners[1:]+corners[:1]):
                require(sk.CreateLine(*a, 0., *b, 0.), '切块轮廓失败')
        finally:
            sk.AddToDB = False
        sk.InsertSketch(True)
        offset = 3 if abs(z) > 1e-10 else 0
        feature = scratch.FeatureManager.FeatureExtrusion2(
            True, False, False, 0, 0, 2*h, .01, False, False, False, False, 0., 0.,
            False, False, False, False, True, True, True, offset, abs(z), z < 0)
        require(feature and scratch.ForceRebuild3(False), '无法生成临时切块')
        blank, = scratch.GetBodies2(0, False)
        props = blank.GetMassProperties(1.)
        require(dist(props[:3], (x, y, z+h)) < 1e-9 and isclose(props[3], (2*h)**3),
                '切块实体中心或体积有误')
        return api.call(blank.Copy)
    finally:
        api.sw.CloseDoc(scratch.GetTitle)


def _edge(edge, api):
    curve = api.call(edge.GetCurve)
    kind = api.call(curve.Identity)
    p = api.call(edge.GetCurveParams3)
    lo, hi = api.call(p.UMinValue), api.call(p.UMaxValue)
    points = [api.vector(api.call(t), 8) for t in (p.StartPoint, p.EndPoint)]
    mid = api.vector(edge.Evaluate2((lo+hi)/2, 0)[:3], 8)
    row = dict(kind=kind, ends=points, mid=mid, length=curve.GetLength3(lo, hi)*1000)
    if kind == 3002:
        params = api.call(curve.CircleParams)
        row.update(center=api.vector(params[:3], 8), radius=params[6]*1000, normal=list(params[3:6]))
    return row


def cut_copy(api, doc, box):
    """Only temporary copies can be consumed by Operations2."""
    body, = doc.GetBodies2(0, False)
    target = api.call(body.Copy)
    tool = _cutter(api, box)
    require(target and tool and api.call(target.IsTemporaryBody) and api.call(tool.IsTemporaryBody),
            '未能建立两个临时实体')
    error = api.v()
    target._FlagAsMethod('Operations2')
    pieces = target.Operations2(15902, tool, error)  # swBodyOperationType_e.SWBODYCUT
    require(not error.value and pieces and len(pieces) == 1 and api.call(pieces[0].IsTemporaryBody),
            '临时切除未得到单个实体 '+str(error.value))
    return pieces[0]


def _observe(api, doc, plan):
    cut = cut_copy(api, doc, _box(plan))
    faces = []
    for face in api.call(cut.GetFaces):
        n = api.call(face.Normal)
        if not n or abs(n['XYZ'.index(plan['model_axis'])]) > .5 or sum(x*x for x in n) < .5:
            continue
        edges = [_edge(e, api) for e in api.call(face.GetEdges)]
        faces.append(dict(normal=list(n), area=api.call(face.GetArea)*1e6, edges=edges))
    mass = cut.GetMassProperties(1.)
    return dict(faces=faces, volume=mass[3]*1e9, area=mass[4]*1e6)


def _point(plan, xy, radial):
    origin = list(map(float, plan['axis_point_mm']))
    x, y, _ = plan['basis']
    j = 0 if x[1] == plan['model_axis'] else 1
    sign = -1 if plan['cut_side'] in ('left', 'bottom') else 1
    radius = sign*(float(xy[1-j])-project_point(origin, plan['basis'])[1-j])
    axis = vector((x, y)[j])
    return [a+float(xy[j])*i+radius*k for a, i, k in zip(origin, axis, radial)]


def _match(plan, edge, radial, normal, actual):
    a, b = [_point(plan, xy, radial) for xy in edge['ends_mm']]
    p, q = actual['ends']
    tol = 1e-6
    if min(max(dist(a, p), dist(b, q)), max(dist(a, q), dist(b, p))) > tol:
        return False
    if edge['kind'] == 'quarter_arc':
        if actual['kind'] != 3002:
            return False
        center = _point(plan, edge['center_mm'], radial)
        radius = float(edge['radius_mm'])
        reverse = [-i for i in normal]
        if (dist(center, actual['center']) > tol or abs(radius-actual['radius']) > tol or
                min(dist(n, actual['normal']) for n in (normal, reverse)) > 1e-7):
            return False
        mid = [c+(x+y-2*c)/sqrt(2) for x, y, c in zip(a, b, center)]
        length = pi*radius/2
    else:
        if actual['kind'] != 3001:
            return False
        mid = [(x+y)/2 for x, y in zip(a, b)]
        length = dist(a, b)
    return dist(mid, actual['mid']) <= tol and abs(length-actual['length']) <= tol


def check(plan, observed):
    """Test both physical meridians. Neither physical cut is the drawing divider."""
    view, side = _frame(plan)
    section = plan['section_area_mm2']
    faces = observed['faces']
    require(len(faces) == 2 and isclose(observed['volume'], .75*plan['volume_mm3'],
                                       rel_tol=1e-8, abs_tol=1e-4) and
            isclose(observed['area'], .75*plan['surface_area_mm2']+2*section,
                    rel_tol=1e-8, abs_tol=1e-4), '切除后的体积、表面积或剖切面数不符')
    audit = []
    for normal, radial in ((view, side), (side, view)):
        found = [f for f in faces if dist(f['normal'], normal) < 1e-7]
        require(len(found) == 1 and isclose(found[0]['area'], section, rel_tol=1e-8, abs_tol=1e-5),
                '切面法向或实测面积与预期不符')
        face, = found
        remaining = face['edges'][:]
        for edge in plan['section_boundary']:
            matches = [e for e in remaining if _match(plan, edge, radial, normal, e)]
            require(len(matches) == 1, '切面实边与材料轮廓未能唯一对应')
            remaining.remove(matches[0])
        require(not remaining, '切面存在未解释的实边')
        audit.append(dict(normal=list(normal), area_mm2=round(face['area'], 8),
                          matched_edges=len(face['edges'])))
    return dict(status='geometry_checked', released=False, cut_faces=audit,
                cut_volume_mm3=round(observed['volume'], 8), cut_area_mm2=round(observed['area'], 8))


def prove(api, doc, scan, request):
    from process_half_section import project
    fields(request, ('setup', 'cut_side', 'expected'))
    plan = project(dict(scan, action='inspect'), request['setup'], request['cut_side'])
    require(plan == request['expected'], '重读模型与指定的半剖、配置或零件不一致')
    result = check(plan, _observe(api, doc, plan))
    return dict(result, source=plan['source'], basis=plan['basis'], cut_side=plan['cut_side'])
