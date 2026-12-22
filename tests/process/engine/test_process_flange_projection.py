"""Independent annular stock, aligned holes, cylindrical scallops and interrupted cuts."""
from copy import deepcopy
from math import asin, cos, degrees, pi, sin, tau
from unittest import TestCase

from process_compare import geometry_signature
from process_flange_projection import project
from process_flange_scan import candidate

from .test_process_half_section import turned


FRONT = dict(front='-Z', up='+Y')


def models(kind='open'):
    # The cut axis is exactly on the far rim in the open case.
    far = dict(air=15, full=26, uncut=20, open=20)[kind]
    profile = [(0, 27), (6, 27), (6, 11), (20, 11), (20, far),
               (30, far), (30, 4), (0, 4)]
    stock = pi*(6*27**2 + 14*11**2 + 10*far**2 - 30*4**2)
    first = turned(profile, stock, 2, -1)
    last = deepcopy(first)
    last.pop('section_rings')
    last['model_digest'] = 'f'*64
    faces = last['faces']
    edges = []

    def arc(z, radius, x, plane, side, half=pi):
        def at(t):
            return [x+radius*cos(t), -1+radius*sin(t), z]
        edges.append(dict(center=[x, -1, z], normal=[0, 0, 1], diameter=2*radius,
                          mid=at(pi), ends=[at(pi-half), at(pi+half)], sweep=degrees(2*half),
                          length=2*half*radius, supports=[plane, side]))

    def cut(j, a, b, planes, half, area):
        faces.append(dict(j=j, code=[4002, 6*half*(b-a), [19, -4, a, 25, 2, b]],
                          props=[22, -1, a, 0, 0, 1000, 3], rev=True))
        for z, plane in zip((a, b), planes):
            arc(z, 3, 22, plane, j, half)
            faces[plane]['code'][1] -= area
        return area*(b-a)

    removed = cut(8, 0, 6, [7, 1], pi, 9*pi)
    alpha = 0
    if kind == 'full':
        removed += cut(9, 20, 30, [3, 5], pi, 9*pi)
    if kind == 'open':
        alpha = 2*asin(3/40)
        beta = (pi-alpha)/2
        lens = 400*(alpha-sin(alpha)) + 9*beta
        removed += cut(9, 20, 30, [3, 5], beta, lens)
        faces[4]['code'][1] -= 400*alpha
        for sign in (-1, 1):
            ends = [[2+20*cos(alpha), -1+sign*20*sin(alpha), z] for z in (20, 30)]
            edges.append(dict(ends=ends, length=10, supports=[4, 9]))

    for i, (z, r) in enumerate(profile):
        arc(z, r, 2, (i-1) % 8, i, pi-alpha if i in (4, 5) else pi)
    for j, face in enumerate(faces):
        face['j'] = j
    for row in edges:
        supports = [faces[j] for j in row['supports']]
        row['supports'] = sorted(geometry_signature([f]) for f in supports)
        if 'mid' in row:
            row['faces'] = geometry_signature(supports)
    last['flange_edges'] = dict(edges=edges, volume_mm3=stock-removed,
                                area_mm2=sum(f['code'][1] for f in faces))
    return first, last


class FlangeProjection(TestCase):
    def test_same_apparent_circle_can_cover_four_different_layers(self):
        for kind in ('full', 'uncut', 'air', 'open'):
            with self.subTest(kind=kind):
                old, new = models(kind)
                self.assertTrue(candidate(new['faces']))
                self.assertFalse(candidate(old['faces']))
                out = project(old, FRONT, new, same_frame=True)
                row, = out['stations']
                self.assertEqual(out['status'], 'review_only')
                self.assertFalse(out['released'] or out['process_confirmed'])
                self.assertEqual(out['axis_uv_mm'], [-2, -1])
                self.assertEqual(row['center_uv_mm'], [-22, -1])
                self.assertEqual([x['state'] for x in row['layers']], ['full', 'air', kind])
                self.assertEqual(row['full_walls'], 2 if kind == 'full' else 1)
                self.assertEqual(row['has_open_edge'], kind == 'open')
                self.assertEqual(row['has_uncut_stock'], kind == 'uncut')
                self.assertEqual(row['cut_length_mm'], 16 if kind in ('full', 'open') else 6)
                self.assertEqual(row['full_length_mm'], 16 if kind == 'full' else 6)
                self.assertEqual(row['full_spans_mm'], [[0, 6], [20, 30]] if kind == 'full' else [[0, 6]])
                self.assertEqual(row['layers'][1]['depth_mm'], [6, 20])
                self.assertIsNone(row['layers'][1]['wall'])
                if kind == 'open':
                    self.assertAlmostEqual(row['layers'][2]['sweep_deg'], degrees(pi-2*asin(3/40)))
                if kind == 'full':
                    self.assertAlmostEqual(out['removed_mm3'], 144*pi)

    def test_turning_around_reverses_depth_but_preserves_cut(self):
        old, new = models()
        data = deepcopy(new)
        b = project(old, dict(front='+Z', up='-X'), new, same_frame=True)
        self.assertEqual(new, data)
        row, = b['stations']
        self.assertEqual(row['center_uv_mm'], [-1, -22])
        self.assertEqual([x['state'] for x in row['layers']], ['open', 'air', 'full'])
        self.assertEqual(row['layers'][1]['depth_mm'], [10, 24])
        self.assertEqual(row['full_spans_mm'], [[24, 30]])
        self.assertEqual(row['first_cut_depth_mm'], 0)
        self.assertEqual(row['last_cut_depth_mm'], 30)
        self.assertEqual(row['cut_length_mm'], 16)
        self.assertEqual(b['removed_mm3'], project(old, FRONT, new, same_frame=True)['removed_mm3'])
        old, new = models('uncut')
        c = project(old, dict(front='+Z', up='+Y'), new, same_frame=True)['stations'][0]
        self.assertEqual(c['first_cut_depth_mm'], 24)
        self.assertTrue(c['has_uncut_stock'])

    def test_full_circle_seam_and_scan_enumeration_do_not_change_material(self):
        old, new = models()
        result = project(old, FRONT, new, same_frame=True)
        new['faces'].reverse()
        new['flange_edges']['edges'].reverse()
        for edge in new['flange_edges']['edges']:
            edge['supports'].reverse()
            edge['ends'].reverse()
            if edge.get('sweep') == 360:
                # Put the arbitrary CAD seam right at the sampling direction.
                edge['mid'], p = edge['ends'][0], edge['mid']
                edge['ends'] = [p, p]
        self.assertEqual(project(old, FRONT, new, same_frame=True), result)

    def test_reject_wrong_reference_or_incomplete_model_evidence(self):
        old, new = models()
        with self.assertRaises(ValueError):
            project(old, FRONT, new)
        with self.assertRaises(ValueError):
            project(old, dict(front='-Y', up='+Z'), new, same_frame=True)
        with self.assertRaises(ValueError):
            project(models('air')[0], FRONT, new, same_frame=True)
        for patch in (dict(issues=['unknown']), dict(solid_count=2), dict(holes=[{}]),
                      dict(flange_edges=None), dict(flange_edges={}), dict(model_digest='broken')):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                project(old, FRONT, dict(new, **patch), same_frame=True)

    def test_detect_missing_or_extra_edge_wrong_plane_and_altered_intersection(self):
        old, new = models()
        for mutation in ('missing', 'extra', 'end', 'support', 'swap', 'mid', 'long',
                         'radius', 'height', 'length', 'volume_mm3', 'area_mm2'):
            sample = deepcopy(new)
            data = sample['flange_edges']
            edges = data['edges']
            side = next(e for e in edges if 'mid' not in e)
            arc = next(e for e in edges if e.get('sweep', 0) > 180 and e['sweep'] < 360)
            if mutation == 'missing':
                edges.remove(side)
            elif mutation == 'extra':
                edges.append(side)
            elif mutation == 'end':
                side['ends'][1][1] += .001
            elif mutation == 'support':
                side['supports'][1] = side['supports'][0]
            elif mutation == 'swap':
                arc['supports'] = edges[0]['supports']
            elif mutation == 'mid':
                arc['mid'][0] += .01
            elif mutation == 'long':
                arc['sweep'] = 360-arc['sweep']
            elif mutation == 'radius':
                arc['diameter'] += .01
            elif mutation == 'height':
                arc['center'][2] += .5
            elif mutation == 'length':
                side['length'] += 1
            else:
                data[mutation] += .1
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                project(old, FRONT, sample, same_frame=True)
