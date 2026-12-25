"""Opposing loop evidence, signed pilot placement and nominal rough volume."""
from copy import deepcopy
from math import dist, pi
from types import SimpleNamespace as NS
from unittest import TestCase

from process_allowance import allowance
from process_blank_profile import profiles
from process_blank_scan import contours
from process_compare import AXES
from process_plate_stock import signature
from process_source import geometry, summarize

WINDOWS = ((5, 6, 4, 6), (19, 6, 8, 4))
BORES = ((11, 5, 2),)


def plate(axis='Z', size=(25, 12, 2), boxes=WINDOWS, holes=BORES):
    """Expose fake native edges in metres, with opposite winding and traversal."""
    along = AXES.index(axis)
    x, y, t = size

    def xyz(p, z):
        values = list(p)
        values.insert(along, z)
        return values

    faces, loops, native = [], [], []
    net = x*y

    def face(kind, area, lo, hi, normal, rev=False):
        j = len(faces)
        faces.append(dict(j=j, code=[kind, area, lo+hi], props=normal, rev=rev))
        native.append(NS(j=j))
        return j

    def rectangle(x0, y0, w, h, sign):
        pts = [(x0, y0), (x0+w, y0), (x0+w, y0+h), (x0, y0+h)]
        rows = []
        for a, b in zip(pts, pts[1:]+pts[:1]):
            length = dist(a, b)
            n = [round(sign*(b[1]-a[1])/length), round(sign*(a[0]-b[0])/length)]
            key = face(4001, length*t, xyz(map(min, zip(a, b)), 0),
                       xyz(map(max, zip(a, b)), t), xyz(n, 0))
            rows.append((key, a, b, length, None))
        loops.append(rows)

    rectangle(0, 0, x, y, 1)
    for a, b, w, h in boxes:
        rectangle(a-w/2, b-h/2, w, h, -1)
        net -= w*h
    for a, b, diameter in holes:
        r = diameter/2
        net -= pi*r*r
        circle = xyz((a, b), 0)+xyz((0, 0), 1)+[r]
        key = face(4002, 2*pi*r*t, xyz((a-r, b-r), 0), xyz((a+r, b+r), t), circle, True)
        loops.append([(key, (a+r, b), (a+r, b), 2*pi*r, circle)])

    def meters(pt):
        return [v/1000 for v in pt]

    for z, sense in ((0, -1), (t, 1)):
        cap = face(4001, net, xyz((0, 0), z), xyz((x, y), z), xyz((0, 0), sense))
        rings = []
        for n, group in enumerate(loops):
            edges = []
            for side, p, q, length, circle in group[::sense]:
                a, b = [meters(xyz(v, z)) for v in (p, q)][::sense]
                cv = NS(Identity=3002 if circle else 3001,
                        GetLength3=lambda lo, hi, d=length: d/1000)
                if circle:
                    origin = circle[:3]
                    origin[along] = z
                    cv.CircleParams = meters(origin)+circle[3:6]+[circle[6]/1000]
                params = NS(UMinValue=0, UMaxValue=2*pi if circle else 1, StartPoint=a, EndPoint=b)
                edges.append(NS(GetCurve=cv, GetCurveParams3=params, sides=(cap, side),
                                GetClosestPointOn=lambda *pt: pt))
            rings.append(NS(IsOuter=n == 0, GetEdges=edges))
        native[cap].GetLoops = rings[::sense]
    scan = NS(config='mock', faces=faces, adj=lambda e: e.sides, matchf=lambda f: f.j)
    doc = NS(GetBodies2=lambda *args: [NS(GetFaces=native[::-1])])
    api = NS(call=lambda value: value, vector=lambda p, digits: [round(v*1000, digits) for v in p])
    return doc, scan, api, net*t


def inputs(axis='Z', **kwargs):
    doc, scan, api, volume = plate(axis=axis, **kwargs)
    loops = contours(doc, scan, api, windows=True)['strip_contours']
    model = geometry(scan, loops, volume)
    model.update(model_digest='f'*64)
    ref = dict(summarize(model, None), purpose='rough')
    section, = model['prismatic_sections']
    opening = dict.fromkeys([r['key'] for r in section['round_openings']], 'keep')
    for item in section['rectangular_openings']:
        opening[item['key']] = dict(rough_diameter_mm=2, max_offset_mm=.1)
    casing = {w['key']: .25 for w in section['straight_outline']['walls']}
    plan = dict(kind='plate', units='mm', source={k: model[k] for k in
                ('config', 'model_digest', 'geometry_signature')}, axis=axis, openings=opening,
                rough_thickness_mm=3, outline=dict(normal_stock_mm=casing))
    return ref, plan, section


def by_width(items, width, key):
    return next(h for h in items if key in h and next(iter(h[key].values())) == str(width))


class RectangularOpenings(TestCase):
    def test_mixed_loops_across_all_axes_include_round_pilots_in_volume(self):
        for axis in AXES:
            ref, plan, section = inputs(axis)
            old = deepcopy((ref, plan))
            self.assertEqual(len(section['rectangular_openings']), 2)
            self.assertEqual(len(section['round_openings']), 1)
            self.assertAlmostEqual(section['net_area_mm2'], 25*12-56-pi, places=5)
            output = allowance(plan, ref)
            self.assertEqual((ref, plan), old)
            self.assertEqual(output['status'], 'review_only')
            self.assertFalse(output['released'] or output['approved'])
            self.assertAlmostEqual(output['volume_mm3'], 3*(25.5*12.5-3*pi), places=5)
            item = by_width(output['openings'], 4, 'finished_size_mm')
            a, b = [k for k in AXES if k != axis]
            self.assertEqual(item['pilot_center_mm'], {a: '5', b: '6'})
            self.assertEqual(item['stock_to_sides_mm']['-'+a], ['0.9', '1.1'])
            self.assertEqual(item['stock_to_sides_mm']['+'+b], ['1.9', '2.1'])

    def test_each_action_has_the_right_effect_on_area(self):
        ref, plan, s = inputs()
        plan['outline'] = 'keep'
        win = by_width(s['rectangular_openings'], 4, 'size_mm')
        other = by_width(s['rectangular_openings'], 8, 'size_mm')
        plan['openings'][s['round_openings'][0]['key']] = 'defer'
        plan['openings'][win['key']] = 'defer'
        plan['openings'][other['key']] = 'keep'
        out = allowance(plan, ref)
        self.assertAlmostEqual(out['net_area_mm2'], 25*12-32, places=5)
        self.assertEqual(len(out['openings']), 3)
        plan['openings'][other['key']] = 'defer'
        self.assertAlmostEqual(allowance(plan, ref)['net_area_mm2'], 25*12, places=5)

    def test_offset_start_hole_needs_positive_clearance_at_all_four_walls(self):
        ref, plan, s = inputs()
        key = by_width(s['rectangular_openings'], 4, 'size_mm')['key']
        entry = plan['openings'][key]
        entry['shift_mm'] = dict(X=-.8, Y=1.5)
        row = by_width(allowance(plan, ref)['openings'], 4, 'finished_size_mm')
        self.assertEqual(row['pilot_center_mm'], dict(X='4.2', Y='7.5'))
        self.assertEqual(row['stock_to_sides_mm'], {'-X': ['0.1', '0.3'], '+X': ['1.7', '1.9'],
                                                  '-Y': ['3.4', '3.6'], '+Y': ['0.4', '0.6']})
        for a, v in (('X', .9), ('X', -.9), ('Y', 1.9), ('Y', -1.9)):
            entry['shift_mm'] = dict(X=0, Y=0)
            entry['shift_mm'][a] = v
            with self.assertRaisesRegex(ValueError, '穿丝孔'):
                allowance(plan, ref)
        entry['shift_mm'] = dict(X='.899999999999999999', Y=0)
        allowance(plan, ref)

    def test_closed_windows_need_explicit_decisions(self):
        ref, plan, section = inputs()
        key = section['rectangular_openings'][0]['key']
        for choice in ('keep_all', 'defer_all', {}, dict(plan['openings'], invented='defer')):
            with self.assertRaises(ValueError):
                allowance(dict(plan, openings=choice), ref)
        for change in (dict(shift_mm={'X': 0}), dict(shift_mm=dict(X=0, Y=0, Z=0)),
                       dict(max_offset_mm=-1), dict(rough_diameter_mm=0), dict(shift_mm=None)):
            bad = deepcopy(plan)
            bad['openings'][key].update(change)
            with self.assertRaises(ValueError):
                allowance(bad, ref)
        del plan['openings'][key]
        with self.assertRaises(ValueError):
            allowance(plan, ref)

    def test_sheet_piercing_path_still_only_accepts_round_holes(self):
        doc, scan, api, _ = plate()
        self.assertEqual(contours(doc, scan, api), {})
        report = contours(doc, scan, api, windows=True)
        report['faces'] = scan.faces
        with self.assertRaisesRegex(ValueError, '内环'):
            profiles(report, '+Z', dict(Z=[0, 2]), {})

    def test_stale_volume_or_wrong_inner_wall_group(self):
        doc, scan, api, volume = plate()
        loops = contours(doc, scan, api, windows=True)['strip_contours']
        with self.assertRaisesRegex(ValueError, '体积'):
            geometry(scan, loops, volume+1)
        rows = [e for e in loops['+Z'] if 'inner_walls' in e]
        rows[0]['inner_walls'] = next(e['inner_walls'] for e in rows
                                      if e['inner_walls'] != rows[0]['inner_walls'])
        with self.assertRaisesRegex(ValueError, '内环'):
            geometry(scan, loops, volume)
        bad = contours(doc, scan, api, windows=True)['strip_contours']
        e = next(e for e in bad['+Z'] if 'inner_walls' in e)
        e['ends'][0][0] += .00001
        with self.assertRaises(ValueError):
            geometry(scan, bad, volume)

    def test_invalid_inside_faces_and_touching_or_external_openings(self):
        doc, scan, api, volume = plate()
        scan.faces[4]['props'][1] *= -1
        loops = contours(doc, scan, api, windows=True)['strip_contours']
        with self.assertRaisesRegex(ValueError, '法向'):
            geometry(scan, loops, volume)
        for boxes in [((2, 6, 4, 6),), ((9, 5, 2, 2),),
                      ((3, 6, 2, 2), (5, 6, 2, 4)), ((3, 6, 2, 2), (4, 7, 2, 3))]:
            with self.assertRaises(ValueError):
                inputs(boxes=boxes)
        # A circle near the corner of a window may share a bounding box
        # without intersecting it.
        inputs(boxes=((5, 6, 4, 6),), holes=((7.8, 9.8, 2),))
        with self.assertRaisesRegex(ValueError, '圆孔与矩形孔'):
            inputs(boxes=((5, 6, 4, 6),), holes=((7.6, 9.8, 2),))

    def test_reordering_does_not_change_the_map_but_edits_do(self):
        ref, plan, s = inputs()
        plan['outline'] = 'keep'
        s['rectangular_openings'].reverse()
        s['straight_outline']['walls'].reverse()
        self.assertEqual(allowance(plan, ref)['status'], 'review_only')
        for field in ('center', 'size_mm', 'walls'):
            copy = deepcopy(ref)
            box = copy['model']['prismatic_sections'][0]['rectangular_openings'][0]
            box[field]['+X' if field == 'walls' else 'X'] = '2'
            with self.assertRaises(ValueError):
                allowance(plan, copy)
        # A changed position must still fit the finished outline, even with
        # a matching outline signature and all openings held for later.
        s['rectangular_openings'][0]['center']['X'] = '0'
        s['outline_signature'] = signature(ref['model'], s)
        plan['openings'] = dict.fromkeys(plan['openings'], 'defer')
        with self.assertRaisesRegex(ValueError, '外环'):
            allowance(plan, ref)

    def test_only_one_intact_four_sided_loop_on_each_cap(self):
        doc, scan, api, _ = plate()
        top = doc.GetBodies2()[0].GetFaces[0]
        rect = next(loop for loop in top.GetLoops if not loop.IsOuter and len(loop.GetEdges) == 4)
        rect.GetEdges.pop()
        self.assertEqual(contours(doc, scan, api, windows=True), {})

    def test_rectangular_openings_without_circular_holes(self):
        ref, plan, s = inputs(holes=())
        self.assertFalse(s['round_openings'])
        plan['outline'] = 'keep'
        out = allowance(plan, ref)
        self.assertAlmostEqual(out['net_area_mm2'], 25*12-2*pi, places=6)
