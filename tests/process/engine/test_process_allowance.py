"""Synthetic changes in end location, bore state and nominal turning stock."""
from copy import deepcopy
from math import pi, sqrt
from unittest import TestCase

from process_allowance import allowance
from process_source import geometry, summarize
from .test_process_source import specimen, VOLUME


def turning(left=(1, 1)):
    # Common 45-degree cone. Both drawings use their own left end.
    rough = dict(outer=[[6, 44, 44], [14, 54, 54], [23, 40, 40], [32, 40, 22]],
                 inner=[[18, 14, 14], [32, 8, 8]])
    finish = dict(outer=[[6, 40, 40], [12, 50, 50], [20, 36, 36], [30, 36, 16]],
                  inner=[[18, 18, 18], [30, 12, 12]])
    return dict(kind='turning', units='mm', rough=rough, finish=finish,
                left_mm=list(left), max_offset_mm=0)


def inputs():
    obj = specimen()
    m = geometry(obj, obj.strip_contours, VOLUME, .004, 'mock')
    m.update(model_digest='a'*64, mass_check='checked')
    source = dict(summarize(m, None), purpose='rough')
    plan = dict(kind='plate', units='mm', axis='Z', rough_thickness_mm=3,
                source={k: m[k] for k in ('model_digest', 'geometry_signature', 'config')},
                outline='keep', openings='keep_all')
    return plan, source


class TurningEnvelopeTests(TestCase):
    def test_same_depth_has_shoulder_stock_if_end_moves(self):
        p = turning()
        copy = deepcopy(p)
        out = allowance(p)
        self.assertEqual(copy, p)
        self.assertEqual(out['status'], 'review_only')
        self.assertFalse(out['unmatched_shoulders'])
        self.assertEqual([s['axial_mm'] for s in out['shoulders']], [['1', '1']]*3)
        inner, = [s for s in out['shoulders'] if s['rough_after'] == 'inner1']
        self.assertEqual(inner['finish_z'], inner['rough_z'])
        cone, = [s for s in out['sections'] if 'normal_lines_mm' in s]
        self.assertEqual(cone['radial_mm'], ['4', '4'])
        self.assertEqual(cone['normal_foot_finish_z_mm'], ['20', '29'])
        a, b = map(float, cone['normal_lines_mm'])
        self.assertLessEqual(a, 4/sqrt(2))
        self.assertGreaterEqual(b, 4/sqrt(2))
        self.assertLess(b-a, 1.1e-12)
        self.assertFalse(out['approved'] or out['released'])

    def test_range_is_not_the_average_end_shift(self):
        out = allowance(turning((0, 1.75)))
        self.assertEqual(out['end_stock_mm']['right'], ['0.25', '2'])
        self.assertEqual([s['axial_mm'] for s in out['shoulders']],
                         [['0', '1.75'], ['0.25', '2'], ['0', '1.75']])
        cone, = [s for s in out['sections'] if 'normal_lines_mm' in s]
        self.assertEqual(cone['radial_mm'], ['3.25', '5'])
        self.assertEqual(cone['limiting_section']['left'], '1.75')
        self.assertEqual(cone['normal_foot_finish_z_mm'], ['20.5', '28.625'])
        self.assertIn('after inner1', out['zero_minimum'])
        self.assertIn('left', out['zero_minimum'])

    def test_parallel_line_distance_may_not_be_on_the_finite_face(self):
        plan = turning((0, 0))
        plan['rough'] = dict(outer=[[2, 62, 58]])
        plan['finish'] = dict(outer=[[2, 22, 18]])
        item, = allowance(plan)['sections']
        self.assertIsNone(item['normal_foot_finish_z_mm'])
        plan['max_offset_mm'] = .05
        other, = allowance(plan)['sections']
        self.assertNotIn('normal_foot_finish_z_mm', other)

    def test_just_touching_radial_lands_do_not_make_one_shoulder(self):
        p = turning()
        p['finish']['inner'][0] = [18, 20, 20]
        p['finish']['inner'][1] = [30, 14, 14]
        r = allowance(p)
        self.assertEqual(len(r['unmatched_shoulders']), 2)
        self.assertEqual(len(r['shoulders']), 2)

    def test_only_interior_shift_fails_on_a_narrow_groove(self):
        p = turning()
        p['rough'] = dict(outer=[[4.92, 32, 32], [4.94, 24, 24], [10, 32, 32]])
        p['finish'] = dict(outer=[[3.2, 20, 20], [3.21, 28, 28], [8, 20, 20]])
        for delta in (0, 1, 2):
            p['left_mm'] = [delta, delta]
            self.assertNotEqual(allowance(p)['status'], 'hold')
        p['left_mm'] = [0, 2]
        out = allowance(p)
        self.assertEqual(out['status'], 'hold')
        fail, = [s for s in out['sections'] if s['radial_mm'][0] == '-2']
        self.assertEqual(fail['rough'], 'outer2')
        self.assertEqual(fail['finish'], 'outer2')
        self.assertTrue(1.7 < float(fail['limiting_section']['left']) < 1.75)

    def test_no_false_overlap_at_equal_station(self):
        p = turning((0, 0))
        p['rough'] = dict(outer=[[3, 40, 40], [8, 20, 20]])
        p['finish'] = dict(outer=[[3, 38, 38], [8, 18, 18]])
        row = allowance(p)
        self.assertEqual(row['status'], 'review_only')
        self.assertEqual(len(row['sections']), 2)
        self.assertEqual(row['shoulders'][0]['axial_mm'], ['0', '0'])
        self.assertAlmostEqual(row['volume_mm3']['rough'], 1700*pi)

    def test_inner_outer_offset_and_missing_axial_stock(self):
        p = turning()
        p['max_offset_mm'] = 2.01
        r = allowance(p)
        self.assertEqual(r['status'], 'hold')
        self.assertTrue(any('inner' in s for s in r['issues']))
        self.assertTrue(any('outer' in s for s in r['issues']))
        for limits in [(-.1, 1), (2, 2.2)]:
            self.assertEqual(allowance(turning(limits))['status'], 'hold')

    def test_defer_bore_and_reject_missing_material(self):
        p = turning()
        del p['rough']['inner']
        r = allowance(p)
        self.assertTrue(r['bore_deferred'])
        self.assertEqual(r['status'], 'review_only')
        self.assertTrue(r['unmatched_shoulders'])
        p = turning()
        del p['finish']['inner']
        self.assertEqual(allowance(p)['status'], 'hold')

    def test_out_of_scope_or_crossing_walls(self):
        for f in [dict(units='cm'), dict(max_offset_mm=-1), dict(left_mm=[1, 0]),
                  dict(rough=dict(outer=[[1, 2, 3], [1, 3, 4]])),
                  dict(rough=dict(outer=[[4, 3, 3]], inner=[[4, 2, 4]])),
                  dict(rough=dict(outer=[[4, 3, 3]], inner=[[5, 2, 2]])),
                  dict(rough=dict(outer=[[10, 0, 4]]))]:
            with self.subTest(f=f), self.assertRaises(ValueError):
                allowance(dict(turning(), **f))
        with self.assertRaises(ValueError):
            allowance(turning(), {})


class PlateStockTests(TestCase):
    def test_retained_outline_thickness_and_mass(self):
        plan, source = inputs()
        copy = deepcopy(source)
        r = allowance(plan, source)
        self.assertEqual(copy, source)
        self.assertEqual(r['source_flags'], [dict(reason='model_only')])
        self.assertAlmostEqual(r['estimated_mass_kg'], .006, places=8)
        self.assertFalse(r['end_stock_mm']['fixed'])
        self.assertEqual(r['end_stock_mm']['minus'], ['0', '1'])
        self.assertEqual(r['end_stock_mm']['plus'], ['0', '1'])
        self.assertFalse(r['released'] or r['approved'])
        plan['minus_mm'] = [.12, .21]
        self.assertEqual(allowance(plan, source)['end_stock_mm']['plus'], ['0.79', '0.88'])

    def test_hole_omission_pilot_and_same_section(self):
        plan, source = inputs()
        source['model'].pop('mass_check')
        plan['openings'] = 'defer_all'
        r = allowance(plan, source)
        self.assertNotIn('estimated_mass_kg', r)
        self.assertAlmostEqual(r['net_area_mm2'], VOLUME/2+4*pi, places=5)
        self.assertIsNone(r['openings'][0]['rough_diameter_mm'])
        k = r['openings'][0]['key']
        plan['openings'] = {k: dict(rough_diameter_mm=3, max_offset_mm=.15)}
        r = allowance(plan, source)
        self.assertEqual(r['openings'][0]['radial_mm'], ['0.35', '0.65'])
        self.assertAlmostEqual(r['net_area_mm2'], VOLUME/2+1.75*pi, places=5)
        plan['openings'][k]['max_offset_mm'] = .5
        with self.assertRaisesRegex(ValueError, '预孔'):
            allowance(plan, source)

    def test_unbound_or_understocked_plans_rejected(self):
        plan, source = inputs()
        for f in [dict(axis='Y'), dict(outline='omit'), dict(rough_thickness_mm=1.99),
                  dict(minus_mm=[.8, 1.1]), dict(openings={}), dict(openings={'x': 'keep'}),
                  dict(source=dict(plan['source'], config='other')),
                  dict(source=dict(plan['source'], model_digest='b'*64))]:
            with self.subTest(f=f), self.assertRaises(ValueError):
                allowance(dict(plan, **f), source)
        with self.assertRaisesRegex(ValueError, 'rough'):
            allowance(plan)
        for k in ['volume_mm3', 'model_mass_kg']:
            broken = deepcopy(source)
            broken['model'][k] *= 2
            with self.assertRaisesRegex(ValueError, '体积'):
                allowance(plan, broken)
