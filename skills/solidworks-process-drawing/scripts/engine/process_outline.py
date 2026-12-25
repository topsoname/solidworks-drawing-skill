"""Associate a turned journal's two native silhouettes with its measured cylinder."""
from math import dist

from process_chain import require
from process_compare import AXES, EPS, _cylinder, geometry_signature


def expected(target, matrix, side):
    """Endpoints on the two generators orthogonal to the actual viewing direction."""
    axis = AXES.index(target['axis'])
    normal = [i for i in range(3) if abs(abs(matrix[3*i+2])-1) < 1e-7]
    require(len(normal) == 1 and axis != normal[0] and side in (-1, 1),
            '外圆轮廓需从垂直于轴线的方向观察')
    across = 3-axis-normal[0]
    result = []
    for station in target['span']:
        point = list(target['center'])
        point.insert(axis, station)
        point[across] += side*target['diameter']/2
        result.append(point)
    return result


def match(plan, matrix, surface, points, material='outer'):
    kind, area, box = surface['code']
    if kind != 4002:
        return []
    wall = _cylinder(surface, box, area)
    if not wall or wall['side'] != material or not wall['complete']:
        return []
    hits = []
    for t in plan:
        if (wall['axis'] != t['axis'] or dist(wall['span'], t['span']) > EPS
                or abs(wall['diameter']-t['diameter']) > EPS
                or dist(wall['center'], t['center']) > EPS):
            continue
        for side in (-1, 1):
            a, b = expected(t, matrix, side)
            if any(dist(p, a) <= EPS and dist(q, b) <= EPS for p, q in (points, points[::-1])):
                hits.append((t['feature'], side))
    return hits


def silhouette(api, edge, view, scan):
    owner = api.call(edge.GetView)
    require(owner is not None and owner.GetName2 == view.GetName2, '原生轮廓属于其他投影视图')
    face = scan.matchf(api.call(edge.GetFace))
    require(0 <= face < len(scan.faces), '轮廓缺失三维面')
    points = [[x*1000 for x in api.call(get).ArrayData[:3]]
              for get in (edge.GetStartPoint, edge.GetEndPoint)]
    return face, points


def _identify(api, edge, view, scan, plan):
    face, points = silhouette(api, edge, view, scan)
    matrix = view.ModelToViewTransform.ArrayData
    hits = match(plan, matrix, scan.faces[face], points)
    require(len(hits) <= 1, '轴段轮廓对应多个加工面')
    return (hits[0] if hits else None), face, points


def keys(plan):
    return {(t['feature'], side) for t in plan for side in (-1, 1)}


def resolve(api, view, scan, plan, displayed=None):
    if displayed is None:
        components = api.call(view.GetVisibleComponents)
        require(components and len(components) == 1, '阶梯轴纵向视图的模型来源不唯一')
        displayed = view.GetVisibleEntities2(components[0], 4) or ()
    found = {}
    for edge in displayed:
        if edge is None or not hasattr(edge, 'GetFace'):
            continue
        token, face, _ = _identify(api, edge, view, scan, plan)
        if token is None:
            continue
        require(token not in found, '同一轴段轮廓重复')
        found[token] = edge, face
    require(set(found) == keys(plan), '未找到本序外圆两侧完整轮廓')
    return found


def apply(api, doc, view, scan, plan, found):
    manager = doc.SelectionManager
    try:
        for token, (edge, face) in found.items():
            for change, value in ((doc.SetLineColor, 255), (doc.SetLineWidth, 3)):
                doc.ClearSelection2(True)
                data = manager.CreateSelectData
                data.View = view
                require(edge.Select2(False, data) and manager.GetSelectedObjectCount2(-1) == 1
                        and manager.GetSelectedObjectType3(1, -1) == 46, '未唯一选中原生轮廓')
                owner = manager.GetSelectedObjectsDrawingView2(1, -1)
                require(owner is not None and owner.GetName2 == view.GetName2, '轮廓选择落在其他视图')
                selected = manager.GetSelectedObject6(1, -1)
                # ISilhouetteEdge is re-wrapped by the selection manager.
                # Require the actual view, the same face and both model endpoints.
                actual, index, _ = _identify(api, selected, view, scan, plan)
                require(actual == token and index == face, '所选轮廓偏离原轴段或端点')
                change(value)
    finally:
        doc.ClearSelection2(True)


def record(api, edge, role, view, scan, plan, project, seen, color, weight):
    token, face, points = _identify(api, edge, view, scan, plan)
    require(token is not None and token not in seen, '非本序或重复的红色外圆轮廓')
    name, side = token
    target = next(t for t in plan if t['feature'] == name)
    axis = AXES.index(target['axis'])
    xy = [project([x/1000 for x in p])[:2] for p in sorted(points, key=lambda p: p[axis])]
    scale = view.ModelToViewTransform.ArrayData[12]
    span = target['span']
    require(abs(dist(*xy)-(span[1]-span[0])*scale) <= 2*EPS*scale+4e-6,
            f'{name} 外圆显示轮廓长度不一致')
    seen[token] = dict(feature=name, side=side, view=role, xy_mm=xy,
                       face=geometry_signature([scan.faces[face]]),
                       color=int(color), line_weight=int(weight))


def verify(plan, seen, lengths, scale):
    """Check diameter, axis and axial length against the visible profile at both ends."""
    require(set(seen) == keys(plan), '本序外圆轮廓未全部保存')
    pairs = {row['journal']: row for row in lengths}
    for target in plan:
        name = target['feature']
        require(name in pairs, f'{name} 缺少轴向投影')
        a, b = (seen[name, sign] for sign in (-1, 1))
        require(a['face'] == b['face'] and a['view'] == b['view'] == pairs[name]['view'],
                f'{name} 两侧轮廓来自不同圆柱面或视图')
        for i, label in enumerate(('start', 'stop')):
            left, right = a['xy_mm'][i], b['xy_mm'][i]
            center = [(p+q)/2 for p, q in zip(left, right)]
            require(dist(center, pairs[name][label]['xy_mm']) <= EPS*scale+4e-6,
                    f'{name} 轮廓中点偏离投影轴线')
            require(abs(dist(left, right)-target['diameter']*scale) <= 2*EPS*scale+4e-6,
                    f'{name} 轮廓间距与外径不符')
    return [seen[k] for k in sorted(seen)]
