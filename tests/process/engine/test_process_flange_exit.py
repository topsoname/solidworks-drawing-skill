"""A hole circle on the entry face does not establish an unbroken exit."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from process_access import access


def flange(**values):
    spec = dict(method='flange_exit', flange_diameter=[84, 84], hub_diameter=[52, 52],
                hole_diameter=[8, 8], pitch_diameter=[64, 64],
                pattern_shift=0, hole_shift=0)
    spec.update(values)
    return spec


class FlangeExit(TestCase):
    def test_input_scope_and_clearance(self):
        plan = flange(bore_diameter=[36, 38], min_gap=2)
        old = deepcopy(plan)
        out = access(plan)
        self.assertEqual(plan, old)
        self.assertEqual(out['status'], 'review_only')
        self.assertEqual(out['checks']['hub']['gap'], ['2', '2'])
        self.assertEqual(out['checks']['rim']['gap'], ['6', '6'])
        self.assertEqual(out['checks']['bore']['gap'], ['9', '10'])
        self.assertTrue(out['bore_checked'])
        for name in ('spacing_checked', 'travel_checked', 'released'):
            self.assertFalse(out[name])
        out = access(flange(min_gap='2.000000000000000001'))
        self.assertEqual(out['issues'], ['hub'])
        self.assertEqual(out['checks']['hub']['relation'], 'clear')
        self.assertFalse(out['bore_checked'])

    def test_clear_straddling_and_tangent_are_distinct(self):
        for pitch, gap, kind, feasible in [
            ('60.002', '0.001', 'clear', True),
            ('60', '0', 'tangent', False),
            ('59.998', '-0.001', 'straddles', False),
            ('52', '-4', 'straddles', False),
            ('44', '-8', 'outside_land', False),
            ('42', '-9', 'outside_land', False),
        ]:
            with self.subTest(pitch=pitch):
                out = access(flange(pitch_diameter=[pitch]*2))
                self.assertEqual(out['feasible'], feasible)
                self.assertEqual(out['checks']['hub']['gap'], [gap]*2)
                self.assertEqual(out['checks']['hub']['relation'], kind)
        out = access(flange(pitch_diameter=[77, 78]))
        self.assertEqual(out['checks']['rim']['gap'], ['-1', '-0.5'])
        self.assertEqual(out['checks']['rim']['relation'], 'straddles')
        self.assertEqual(out['issues'], ['rim'])

    def test_independent_diameter_extremes_inward_and_outward(self):
        out = access(flange(pitch_diameter=[60, 62], hole_diameter=[7.9, 8.2],
                            hub_diameter=[52, 52.2], flange_diameter=[70, 70.2],
                            pattern_shift=.12, hole_shift=.03))
        self.assertEqual(out['center_radius'], ['29.85', '31.15'])
        self.assertEqual(out['checks']['hub']['gap'], ['-0.35', '1.2'])
        self.assertEqual(out['checks']['rim']['gap'], ['-0.25', '1.3'])
        self.assertEqual(out['issues'], ['hub', 'rim'])
        for item in out['checks'].values():
            self.assertEqual(item['relation'], 'possible_contact')

    def test_exit_cannot_substitute_for_entry(self):
        out = access(flange(pitch_diameter=[49, 49], bore_diameter=[42, 42]))
        self.assertEqual(out['checks']['bore']['gap'], ['-0.5', '-0.5'])
        self.assertEqual(out['issues'], ['hub', 'bore'])
        self.assertFalse(out['released'])
        self.assertEqual(out['status'], 'hold')

    def test_common_shift_preserves_chord_but_not_shoulder(self):
        a = access(flange(equal_count=6))
        b = access(flange(equal_count=6, pattern_shift=2.01))
        c = access(flange(equal_count=6, hole_shift=2.01))
        self.assertTrue(b['spacing_checked'])
        self.assertEqual(a['checks']['adjacent'], b['checks']['adjacent'])
        self.assertEqual(b['checks']['hub'], c['checks']['hub'])
        self.assertEqual(b['checks']['hub']['gap'], ['-0.01', '4.01'])
        self.assertEqual(b['checks']['adjacent']['gap_lower'], '24')
        self.assertEqual(c['checks']['adjacent']['gap_lower'], '19.98')
        self.assertEqual(access(flange(equal_count=2))['checks']['adjacent']['gap_lower'], '56')

    def test_adjacent_holes_have_independent_position_errors(self):
        a = access(flange(equal_count=24))
        b = access(flange(equal_count=24, hole_shift=.18))
        c = access(flange(equal_count=25, hole_shift=.2))
        self.assertTrue(a['feasible'])
        self.assertEqual(b['issues'], ['adjacent'])
        self.assertEqual(c['issues'], ['adjacent'])
        edges = access(flange(equal_count=4))['checks']['adjacent']
        low, high = map(Fraction, edges['unshifted_chord'])
        self.assertTrue(low**2 < 2048 < high**2)
        self.assertLessEqual(high-low, Fraction(1, 10**14))
        self.assertEqual(Fraction(edges['gap_lower']), low-8)

    def test_reject_invalid_or_ambiguous_inputs(self):
        for key in flange():
            plan = flange()
            del plan[key]
            with self.subTest(missing=key), self.assertRaises(ValueError):
                access(plan)
        for patch in (dict(equal_count=True), dict(equal_count=1), dict(equal_count=6.0),
                      dict(equal_count=None), dict(hole_shift=-1), dict(pattern_shift=-.01),
                      dict(flange_diameter=[52, 84]), dict(min_gap=-1),
                      dict(hole_diameter=[0, 3]), dict(pitch_diameter=[8, 20]),
                      dict(bore_diameter=[20, 52]), dict(drill_depth=12), dict(hole_shift=True)):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                access(flange(**patch))
