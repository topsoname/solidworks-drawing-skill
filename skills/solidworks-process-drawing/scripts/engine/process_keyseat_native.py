"""Verify a through keyseat section on copies of the current SOLIDWORKS body."""
from math import dist, isclose

from process_chain import fields, require
from process_keyseat_section import project
from process_projection import vector
from process_section_edges import check_rear, on_cut, original_edges, straight_loop
from process_section_native import _edge, cut_copy


def _box(plan):
    a, b = plan['axial_span_mm']
    h = 1+max(b-a, plan['outside_diameter_mm'])/2
    eye = vector(plan['basis'][2])
    pos = [o+h*d for o, d in zip(plan['center_mm'], eye)]
    pos[2] -= h
    return tuple(v/1000 for v in [*pos, h])


def _measures(plan):
    return [(row, row['model_mid_mm'], row['length_mm']) for row in plan['rear_visible']]


def check(plan, faces, edges, volume):
    basis = plan['basis']
    eye = vector(basis[2])
    cuts = [f for f in faces if f['n'] and dist(f['n'], eye) < 1e-7
            and on_cut(f['edges'], basis, plan['cut_plane_depth_mm'])]
    require(len(cuts) == len(plan['material']) and
            isclose(volume, plan['retained_volume_mm3'], abs_tol=.0001, rel_tol=1e-6),
            '临时键槽纵剖的切面数或剩余体积不符')
    verified = []
    for region in plan['material']:
        segments = [r['model_ends_mm'] for r in region['boundary']]
        matches = [f for f in cuts if isclose(f['area'], region['area_mm2'], abs_tol=.0001, rel_tol=1e-6)
                   and straight_loop(f['edges'], segments)]
        require(len(matches) == 1, '键槽纵剖的材料边界或面积不符')
        face, = matches
        verified.append(round(face['area'], 8))
        cuts.remove(face)
    observed, projected = check_rear(basis, _measures(plan), edges)
    return dict(status='geometry_checked', released=False, section='keyseat',
                source=plan['source'], basis=basis, cut_face_areas_mm2=verified,
                retained_volume_mm3=round(volume, 8),
                rear_edge_lengths_mm=observed, rear_projected_lengths_mm=projected)


def prove(api, doc, scan, report, request):
    fields(request, ('setup', 'section', 'expected'))
    plan = project(dict(report, action='inspect'), request['setup'])
    require(request['section'] == 'keyseat' and request['expected'] == plan,
            '键槽纵剖所用模型、装夹或配置不符')
    body, = doc.GetBodies2(0, False)
    require(isclose(body.GetMassProperties(1.)[3]*1e9, 2*plan['retained_volume_mm3'],
                    abs_tol=.0001, rel_tol=1e-6), '键槽件实测体积与两侧材料不符')
    original_edges(api, doc, scan, _measures(plan))
    cut = cut_copy(api, doc, _box(plan))
    eye = vector(plan['basis'][2])
    faces = []
    for face in api.call(cut.GetFaces):
        normal = api.call(face.Normal)
        if normal and dist(normal, eye) < 1e-7:
            faces.append(dict(n=list(normal), area=api.call(face.GetArea)*1e6,
                              edges=[_edge(e, api) for e in api.call(face.GetEdges)]))
    edges = [_edge(e, api) for e in api.call(cut.GetEdges)]
    return check(plan, faces, edges, cut.GetMassProperties(1.)[3]*1e9)
