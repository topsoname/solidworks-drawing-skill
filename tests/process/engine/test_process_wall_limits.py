"""Incoming centre displacement, accumulated cuts and local loss of material."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from process_sequence import sequence
from process_turning import Bar
from .test_process_end_flat import recipe
from .test_process_internal import turning
from .test_process_sleeve import hollow, perforate, profile, reports, sleeve


def blank(**axis):
    plan = profile()
    plan['operations'] = plan['operations'][:1]
    plan['stock']['s']['bore'] = dict(feature='pilot', diameter=[7.99, 8.01],
                                      min_wall=1.97, **axis)
    return plan


class WallLimits(TestCase):
    def accepted(self, plan):
        copy = deepcopy(plan)
        out = review(plan)
        self.assertEqual(plan, copy)
        self.assertEqual(out['status'], 'review_only', out.get('reason'))
        self.assertFalse(out['released'])
        return out['operations'][-1]

    def test_axis_source_and_thresholds(self):
        for spec in ({'max_offset': '.005'}, {'coaxial_diameter': .01}):
            with self.subTest(spec=spec):
                row = self.accepted(blank(**spec))
                h = row['outgoing']['pilot']
                self.assertEqual(row['incoming']['pilot']['stock_axis'], h['stock_axis'])
                self.assertEqual(h['stock_axis']['source'], next(iter(spec)))
                self.assertEqual(h['stock_axis']['max_offset'], '0.005')
                self.assertEqual(h['walls']['j2'], dict(minimum='1.97', max_offset='0.015'))
                wall = h['wall_transfer']['j2']
                self.assertEqual(wall['coaxial_wall'], ['1.985', '2.015'])
                self.assertEqual(wall['least_straight_wall'], '1.97')
                self.assertEqual(wall['min_straight_wall_to_imply_offset'], '2')
                self.assertEqual(wall['max_offset_for_min_wall'], '0.015')
                self.assertEqual(h['wall_transfer']['j1']['max_offset'], '0.005')
                self.assertEqual(row['changes'][0]['max_offset'], '0.01')

    def test_missing_and_explicit_zero_differ(self):
        for opts, mode in [({}, 'assumed_coaxial'), ({'max_offset': 0}, 'max_offset'),
                           ({'coaxial_diameter': 0}, 'coaxial_diameter')]:
            h = self.accepted(blank(**opts))['outgoing']['pilot']
            axis = dict(source=mode, max_offset='0')
            if mode == 'coaxial_diameter':
                axis['diameter'] = '0'
            self.assertEqual(h['stock_axis'], axis)
            self.assertEqual(h['walls']['j2']['minimum'], '1.975')

    def test_reject_inconsistent_or_invalid_stock(self):
        bad = [dict(max_offset=0, coaxial_diameter=0), dict(max_offset=-.001),
               dict(coaxial_diameter=-.001), dict(max_offset=None), dict(max_offset='NaN'),
               dict(coaxial_diameter=True), dict(max_offset=7), dict(coaxial_diameter='1/3')]
        for spec in bad:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                review(blank(**spec))

    def test_just_outside_prevents_first_turn(self):
        for case in (blank(max_offset=.006), blank(coaxial_diameter=.012),
                     blank(coaxial_diameter='0.010000000000000001')):
            review_result = review(case)
            self.assertEqual(review_result['status'], 'hold')
            self.assertEqual(review_result['operations'], [])
            self.assertIn('j2', review_result['reason'])
            self.assertIn('1.969', review_result['reason'])

    def test_only_full_minimum_supports_the_reverse_implication(self):
        for outer, hole, limit in [([69.4, 70], [46, 46.08], '11.5'),
                                   ([69.4, 71.6], [45.96, 46.08], '12.32')]:
            s = blank(coaxial_diameter=1)['stock']
            s['s']['diameter'] = outer
            h = s['s']['bore']
            h.update(diameter=hole, min_wall=11.16)
            w = Bar(s).describe()['pilot']['wall_transfer']['s']
            self.assertEqual(w['least_straight_wall'], '11.16')
            self.assertEqual(w['min_straight_wall_to_imply_offset'], limit)
            self.assertEqual(w['max_offset_for_min_wall'], '0.5')
            h.update(min_wall=11.58, coaxial_diameter=.16)
            w = Bar(s).describe()['pilot']['wall_transfer']['s']
            self.assertEqual(w['max_offset_for_min_wall'], '0.08')
            self.assertEqual(w['least_wall'], '11.58')
            h['coaxial_diameter'] = '.1600001'
            with self.assertRaisesRegex(ValueError, '壁厚'):
                review(dict(blank(), stock=s))

    def test_prebore_then_three_internal_cuts(self):
        plan = turning()
        op = plan['operations'][0]
        op['steps'].pop(0)
        plan['stock']['s']['bore'] = dict(feature='p', diameter=[5.9, 6.1], min_wall=4.93,
                                          coaxial_diameter=.04)
        row = self.accepted(plan)
        steps = [row['incoming'], *row['intermediate_states'], row['outgoing']]
        self.assertEqual([s['p']['walls']['s']['max_offset'] for s in steps],
                         ['0.02', '0.03', '0.04', '0.05'])
        self.assertEqual(row['outgoing']['p']['walls']['s']['minimum'], '4.93')
        self.assertEqual(row['changes'][0]['radial_stock'], ['1.915', '2.085'])
        self.assertNotIn('stock_axis', self.accepted(turning())['outgoing']['p'])
        plan['stock']['s']['bore']['coaxial_diameter'] = .042
        self.assertIn('工步 3', review(plan)['reason'])

    def test_flat_and_chamfer_compete_not_stack(self):
        for cut, least, cap in [(.5, '0.95', '0.55'), (1, '0.95', '0.55'),
                                (1.5, '0.45', '0.05')]:
            plan = recipe(cut)
            plan['stock']['j']['bore'] = dict(feature='p', diameter=[3.9, 4], min_wall=.45,
                                              max_offset=.05)
            row = self.accepted(plan)
            w = row['outgoing']['p']['wall_transfer']['j']
            self.assertEqual(w['least_wall'], least)
            self.assertEqual(w['max_offset_for_min_wall'], cap)
            self.assertEqual(w['least_straight_wall'], '1.95')
            self.assertEqual(w['min_straight_wall_to_imply_offset'], '2')
            self.assertEqual(w['least_flat_wall'], row['outgoing']['F']['bore_wall']['minimum'])
            self.assertEqual(w['least_flat_wall'], '0.95')
            self.assertNotIn('least_flat_wall', row['incoming']['p']['wall_transfer']['j'])
            plan['stock']['j']['bore']['max_offset'] = str(float(cap)+.001)
            self.assertEqual(review(plan)['failed'], 'bevel' if cut >= 1 else 'flat')

    def test_zero_wall_still_rejected_without_a_thickness_requirement(self):
        plan = blank(max_offset='1.975')
        plan['stock']['s']['bore'].pop('min_wall')
        self.assertEqual(review(plan)['status'], 'hold')
        plan['stock']['s']['bore']['max_offset'] = '1.974999999999999999'
        wall = self.accepted(plan)['outgoing']['pilot']['wall_transfer']['j2']
        self.assertEqual(wall['least_wall'], '0.000000000000000001')
        self.assertNotIn('max_offset_for_min_wall', wall)

    def test_tolerance_does_not_admit_an_off_axis_nominal_model(self):
        plan = sleeve()
        plan['stock']['j']['bore'].update(coaxial_diameter=.04, min_wall=3.97)
        aligned = sequence(plan, hollow(), same_frame=True)
        self.assertEqual(aligned['status'], 'review_only', aligned.get('reason'))
        shifted = [perforate(s, x=.01) for s in reports()]
        blocked = sequence(plan, shifted, same_frame=True)
        self.assertEqual(blocked['status'], 'hold')
