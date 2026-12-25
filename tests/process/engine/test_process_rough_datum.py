"""Stock is not necessarily rough. Verify only declared planes and contact footprints."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from .test_process_route import FACE, REAM, drill, op, route
from .test_process_fixture import contact


def rough(*operations):
    data = route(*operations)
    data['planes'] = {'base': '-Z', 'top': '+Z', 'side': '+X'}
    data['rough_datums'] = dict(features={'base': '原始毛面', 'top': '毛坯图'},
                                repeat='once_per_axis')
    return data


def fixture():
    pads = [contact('base', (*p, 0), (0, 0, 1)) for p in [(5, 5), (25, 5), (5, 20)]]
    box = dict(basis='实测图 A', plane_at=0, area=[[0, 30], [0, 25]],
               pad_radius=4, center_error='.5', avoid={'冒口': [[8, 10], [9, 13]]})
    first = op('10', FACE, restraint=dict(required=['Tz', 'Rx', 'Ry'], contacts=pads),
               rough_supports=dict(base=box))
    first['locate'] = ['base']
    return rough(first)


class RoughHistoryTests(TestCase):
    def test_stock_is_not_automatically_raw(self):
        data = route(op('A', drill()), op('B', REAM))
        rows = review(data)['operations']
        self.assertEqual(len(rows), 2)
        self.assertTrue(all('rough_datums' not in row['fixture'] for row in rows))

    def test_first_cut_and_turn_over_to_fresh_plane(self):
        flip = op('b', {'method': 'face', 'feature': 'base', 'from': 'top', 'size': [29, 29.1]})
        flip['locate'] = ['top']
        data = rough(op('a', FACE), flip, op('c', drill()))
        r = review(data)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        a, b, c = r['operations']
        self.assertFalse(a['fixture']['rough_datums']['features']['base']['footprint_checked'])
        self.assertNotIn('rough_datums', b['fixture'])
        self.assertNotIn('rough_datums', c['fixture'])
        self.assertEqual(b['changes'][0]['stock'], ['0.9', '1.05'])

    def test_referenced_stock_other_than_locate_is_not_used(self):
        first = op('1', drill())
        first.update(locate=['side'], clamp=['base'], inspect_from=['base'])
        data = rough(first, op('2', REAM))
        a, b = review(data)['operations']
        self.assertNotIn('rough_datums', a['fixture'])
        self.assertFalse(b['fixture']['rough_datums']['features']['base']['repeated'])

    def test_second_setup_counts_once_and_is_not_committed(self):
        data = rough(op('Z', FACE, drill()), op('B', REAM), op('A', drill('k')))
        r = review(data)
        self.assertEqual((r['status'], r['failed'], r['pending']), ('hold', 'B', ['A']))
        self.assertIn('Z 向重复', r['reason'])
        self.assertEqual(len(r['operations']), 1)
        data['rough_datums']['repeat'] = 'flag'
        a, b, c = [row['fixture']['rough_datums']['features']['base']
                   for row in review(data)['operations']]
        self.assertEqual(a['earlier_setups'], [])
        self.assertEqual(b['earlier_setups'], [{'operation': 'Z', 'features': ['base']}])
        self.assertEqual(len(c['earlier_setups']), 2)
        self.assertTrue(c['repeated'])

    def test_opposite_ends_share_one_axis_and_other_axis_is_separate(self):
        second = op('2', REAM)
        second['locate'] = ['top']
        data = rough(op('1', drill()), second)
        self.assertIn('重复', review(data)['reason'])
        data['rough_datums']['features']['side'] = '铸态'
        data['operations'][0]['locate'] = ['base']
        second['locate'] = ['side']
        self.assertEqual(review(data)['status'], 'review_only')

    def test_incomplete_declarations(self):
        for spec in [None, {}, dict(features={}, repeat='flag'),
                     dict(features={'tab': 'x'}, repeat='flag'),
                     dict(features={'base': 'x'}, repeat=True),
                     dict(features={'base': ''}, repeat='flag')]:
            data = rough(op('a', FACE))
            data['rough_datums'] = spec
            with self.assertRaises(ValueError):
                review(data)


class RoughFootprintTests(TestCase):
    def test_corner_clearance_uses_circle_distance_not_square(self):
        data = fixture()
        copy = deepcopy(data)
        r = review(data)
        self.assertEqual(data, copy)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        item = r['operations'][0]['fixture']['rough_datums']['features']['base']
        self.assertTrue(item['footprint_checked'])
        footprint = item['footprint']
        self.assertEqual(footprint['axes'], ['X', 'Y'])
        self.assertEqual(footprint['reach'], '4.5')
        self.assertEqual(footprint['pads'][0]['edge_margin'], '0.5')
        self.assertEqual(footprint['pads'][0]['clearance_to_exclusions']['冒口'], ['0.5', '0.5'])

    def test_tangency_to_defect_or_seam_rejected(self):
        for zone in [[[8, 10], [9, 13]], [[10, 10], [0, 25]], [[5, 5], [10, 10]]]:
            data = fixture()
            spec = data['operations'][0]['rough_supports']['base']
            spec.update(center_error=1, avoid={'分型线': zone})
            report = review(data)
            self.assertEqual(report['operations'], [])
            self.assertIn('分型线', report['reason'])

    def test_center_alone_is_not_a_footprint(self):
        data = fixture()
        spec = data['operations'][0]['rough_supports']['base']
        spec.update(center_error=1, avoid={})
        self.assertEqual(review(data)['status'], 'review_only')
        spec['center_error'] = '1.000000000000000001'
        self.assertIn('实面边界', review(data)['reason'])

    def test_contact_must_be_on_declared_plane(self):
        for field, value in [('at', [5, 5, 1]), ('normal', [1, 0, 1])]:
            data = fixture()
            contacts = data['operations'][0]['restraint']['contacts']
            contacts.append(dict(contacts[0], **{field: value}))
            self.assertIn('毛坯面不一致', review(data)['reason'])

    def test_other_coordinate_frames_and_reversed_normals(self):
        for end, order in [('-X', [2, 0, 1]), ('+Y', [0, 2, 1])]:
            data = fixture()
            data['planes'] = dict(base=end, top=('-' if end[0] == '+' else '+') + end[1])
            op1 = data['operations'][0]
            op1['restraint']['required'] = ['T'+end[1].lower()]
            for point in op1['restraint']['contacts']:
                point['at'] = [point['at'][k] for k in order]
                point['normal'] = [-point['normal'][k] for k in order]
            r = review(data)
            self.assertEqual(r['status'], 'review_only', r.get('reason'))
            check = r['operations'][0]['fixture']['rough_datums']['features']['base']
            self.assertEqual(check['footprint']['axes'], [k for k in 'XYZ' if k != end[1]])

    def test_floating_support_needs_motion_envelope(self):
        data = fixture()
        spec = data['operations'][0]['restraint']
        spec['floating'] = {'rocker': dict(pivot_mm=[10, 5, -2], axes=[[0, 1, 0]])}
        for point in spec['contacts'][:2]:
            point['support'] = 'rocker'
        spec['contacts'].append(contact('base', [25, 20, 0], [0, 0, 1]))
        self.assertIn('活动支承', review(data)['reason'])

    def test_stale_footprint_after_facing_is_rejected(self):
        data = fixture()
        second = op('b', drill(), rough_supports={'top': {}})
        second['locate'] = ['top']
        data['operations'].append(second)
        self.assertIn('未加工平面', review(data)['reason'])

    def test_missing_or_malformed_supports_cannot_silently_pass(self):
        for key, value in [('center_error', -1), ('pad_radius', 0), ('area', [[1, 1], [2, 4]]),
                           ('avoid', []), ('avoid', {'': [[0, 1], [2, 3]]}), ('basis', ' ')]:
            data = fixture()
            data['operations'][0]['rough_supports']['base'][key] = value
            self.assertEqual(review(data)['status'], 'hold')
        data = fixture()
        del data['rough_datums']
        self.assertIn('rough_datums', review(data)['reason'])
        data = fixture()
        del data['operations'][0]['restraint']
        self.assertIn('restraint', review(data)['reason'])
