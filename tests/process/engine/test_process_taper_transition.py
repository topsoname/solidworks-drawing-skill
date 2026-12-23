"""A tapered transition is not a fixed shoulder when the cylinder is re-cut."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def example(**changes):
    data = dict(method='taper_transition', basis='coaxial section', units='mm',
                surface='inner', direction='narrows',
                diameter_before=[20, 20.1], diameter_after=[22, 22.2],
                station=[12, 12.1], angle=dict(kind='half', limits_deg=[45, 45]),
                trim=[.2, .3], cone_run_min=6, retained_min=4.9, target=[10.6, 11])
    return {**data, **changes}


class TransitionTests(TestCase):
    def test_bore_and_trim_move_toward_opening(self):
        data = example()
        old = deepcopy(data)
        r = recheck(data)
        self.assertEqual(data, old)
        self.assertEqual(r, recheck(data))
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['radial_cut'], ['0.95', '1.1'])
        self.assertEqual(r['signed_shift'], ['-1.1', '-0.95'])
        self.assertEqual(r['from_original_face'], ['10.9', '11.15'])
        self.assertEqual(r['from_new_face'], ['10.6', '10.95'])
        self.assertEqual(r['retained_lower'], '4.9')
        self.assertEqual(r['trim_window'], ['0.15', '0.3'])
        self.assertFalse(r['applied'] or r['approved'] or r['released'])

    def test_four_signs_relative_to_same_datum(self):
        for side, growing, forward in [('inner', True, True), ('outer', True, False),
                                       ('inner', False, False), ('outer', False, True)]:
            d = 22 if side == 'inner' else 18
            r = recheck(example(surface=side, direction='widens' if growing else 'narrows',
                                diameter_before=[20, 20], diameter_after=[d, d], target=[10, 14]))
            with self.subTest(side=side, growing=growing):
                self.assertEqual(r['status'], 'review_only')
                self.assertEqual(r['signed_shift'], ['1', '1'] if forward else ['-1', '-1'])
                self.assertEqual(r['from_new_face'], ['12.7', '12.9'] if forward else ['10.7', '10.9'])

    def test_angle_range_must_be_monotone_and_conventions_agree(self):
        r = recheck(example(angle={'kind': 'half', 'limits_deg': [30, 45]}, retained_min=1,
                            diameter_before=[20, 20], diameter_after=[22, 22]))
        s = recheck(example(angle={'kind': 'included', 'limits_deg': [60, 90]}, retained_min=1,
                            diameter_before=[20, 20], diameter_after=[22, 22]))
        self.assertEqual(r, s)
        self.assertEqual(r['axial_travel'], ['1', '1.732050808'])
        self.assertEqual(r['issues'], ['station_limit'])
        self.assertIsNone(r['trim_window'])

    def test_long_enough_for_travel_but_not_for_residual(self):
        r = recheck(example(cone_run_min=5.99))
        self.assertEqual(r['issues'], ['cone_exhausted'])
        self.assertIsNone(r['trim_window'])
        self.assertEqual(recheck(example(cone_run_min=1.1, retained_min=0))['status'], 'hold')

    def test_face_trims_opposite_end_of_cone(self):
        r = recheck(example(station=[6, 6], target=[3, 6], retained_min=4.7))
        self.assertEqual(r['issues'], ['trim_shortens_cone'])
        self.assertEqual(r['trim_window'], ['0', '0.2'])
        self.assertEqual(r['retained_lower'], '4.6')
        self.assertEqual(recheck(example(station=[6, 6], target=[3, 6], retained_min=4.7,
                                         trim=[.2, .2]))['status'], 'review_only')

    def test_cone_away_from_face_has_no_opposite_end_cut(self):
        r = recheck(example(direction='widens', station=[1, 1], trim=[.2, .2],
                            target=[1.7, 2]))
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['retained_lower'], '4.9')
        self.assertEqual(r['from_new_face'], ['1.75', '1.9'])

    def test_trimming_to_or_beyond_intersection(self):
        r = recheck(example(trim=[10.9, 11]))
        self.assertIn('edge_lost', r['issues'])
        self.assertEqual(r['status'], 'hold')
        self.assertNotIn('retained_lower', r)
        self.assertEqual(r['trim_window'], ['0.15', '0.3'])

    def test_unknown_extent_can_show_only_theoretical_distance(self):
        data = example()
        del data['cone_run_min']
        r = recheck(data)
        self.assertEqual(r['from_new_face'], ['10.6', '10.95'])
        self.assertEqual(r['issues'], ['cone_unverified'])
        self.assertIsNone(r['trim_window'])

    def test_impossible_end_of_available_cone(self):
        r = recheck(example(cone_run_min=12.01))
        self.assertIn('run_past_face', r['issues'])
        r = recheck(example(surface='outer', direction='narrows', diameter_after=[18, 18],
                            cone_run_min=10))
        self.assertIn('run_to_apex', r['issues'])
        self.assertIsNone(r['trim_window'])

    def test_cut_direction_depends_on_side_and_extremes(self):
        for q in [example(surface='outer'), example(diameter_after=[20.09, 20.2])]:
            r = recheck(q)
            self.assertEqual(r['issues'], ['cut_direction'])
            self.assertNotIn('signed_shift', r)

    def test_stationary_cylinder_and_exact_subnanometre_limit(self):
        r = recheck(example(diameter_before=[20, 20], diameter_after=[20, 20],
                            target=[11.7, 11.9]))
        self.assertEqual(r['signed_shift'], ['0', '0'])
        self.assertEqual(r['status'], 'review_only')
        r = recheck(example(diameter_before=[20, 20], diameter_after=['20.0000000002']*2,
                            target=[11.7, 11.9]))
        self.assertEqual(r['signed_shift'], ['-0.0000000001']*2)
        self.assertEqual(r['status'], 'hold')

    def test_invalid_inputs(self):
        for q in (dict(units='in'), dict(basis=' '), dict(surface='bore'), dict(direction='right'),
                  dict(diameter_before=[1, 0]), dict(trim=[-.1, 0]), dict(station=[0, 4]),
                  dict(angle={'kind': 'half', 'limits_deg': [30, 90]}),
                  dict(angle={'kind': 'full', 'limits_deg': [30, 60]}),
                  dict(angle={'kind': 'included', 'limits_deg': [0, 60]}),
                  dict(cone_run_min=0), dict(retained_min=-1), dict(fillet_radius=.1)):
            with self.subTest(q=q), self.assertRaises(ValueError):
                recheck(example(**q))
