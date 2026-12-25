"""Relieved pin limits use signed spans, actual sizes and a single reserve."""
from fractions import Fraction as F
from itertools import product
from unittest import TestCase

from process_fixture import round_diamond
from process_recheck import recheck


def sample(**updates):
    # Pin endpoint at (.25, .60) touches a hole of radius .75 at offset .20.
    data = dict(method='pin_land', units='mm', basis='test section', reference='round',
                round_hole=[4, 4.025], round_diameter=[3.96, 3.98],
                diamond_hole=[1.5, 1.53], diamond_diameter=[1.28, 1.3], land_width=.5,
                hole_pitch=[39.89, 40.1], pin_pitch=[39.94, 40.06], pitch_reserve=.04)
    data.update(updates)
    return data


def plane(**updates):
    data = sample(**updates)
    data['reference'] = 'plane'
    for key in ('round_hole', 'round_diameter'):
        del data[key]
    return data


class TestPinLand(TestCase):
    def test_round_gives_only_the_minimum_radius_gap_once(self):
        result = recheck(sample())
        self.assertEqual(result['status'], 'review_only')
        self.assertFalse(result['released'])
        self.assertEqual(result['signed_mismatch'], ['-0.17', '0.16'])
        self.assertEqual(result['round_allowance'], '0.01')
        self.assertEqual(result['capacity'], ['0.21', '0.21'])
        self.assertEqual(result['full_round_capacity'], '0.11')
        self.assertEqual(result['required_at_land'], '0.2')
        self.assertEqual(result['limit_width_by_pitch'], '0.5')
        self.assertEqual(result['tangency_diameter'], ['1.3', '1.3'])
        self.assertEqual(result['pitch_margin'], ['0', '0'])
        self.assertEqual(result['guaranteed_pin_pitch_shift'], ['-0.01', '0'])

    def test_plane_gives_no_fictitious_gap(self):
        result = recheck(plane())
        self.assertEqual(result['finding'], 'reserve_shortfall')
        self.assertEqual(result['round_allowance'], '0')
        self.assertEqual(result['pitch_margin'], ['-0.01', '-0.01'])
        self.assertTrue(result['fits_without_reserve'])
        self.assertIsNone(result['guaranteed_pin_pitch_shift'])
        self.assertFalse(result['shift_alone_sufficient'])

    def test_shift_can_remove_bias_but_cannot_shrink_spread(self):
        result = recheck(sample(pitch_reserve=.041))
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['center_shift'], '-0.005')
        self.assertEqual(result['guaranteed_pin_pitch_shift'], ['-0.009', '-0.001'])
        for delta, expected in [(-.01, 'hold'), (-.009, 'review_only'), (-.001, 'review_only'), (0, 'hold')]:
            shifted = [str(round(x+delta, 4)) for x in [39.94, 40.06]]
            self.assertEqual(recheck(sample(pitch_reserve=.041, pin_pitch=shifted))['status'], expected)
        point = recheck(sample(pitch_reserve=.045))
        self.assertEqual(point['guaranteed_pin_pitch_shift'], ['-0.005', '-0.005'])
        self.assertIsNone(recheck(sample(pitch_reserve='0.045000000000000001'))['guaranteed_pin_pitch_shift'])

    def test_pitch_error_in_both_directions(self):
        for p, shift in [(39, '1'), (41, '-1')]:
            r = recheck(plane(pin_pitch=[p, p], hole_pitch=[40, 40], pitch_reserve=0))
            self.assertEqual(r['finding'], 'land_interference_possible')
            self.assertEqual(r['center_shift'], shift)
            self.assertLess(F(r['limit_width_by_pitch']), 0)
            self.assertIsNone(r['tangency_diameter'])
            self.assertTrue(r['shift_alone_sufficient'])

    def test_no_room_for_a_positive_width(self):
        x = recheck(plane(pin_pitch=[40, 40], hole_pitch=[40.01, 40.01],
                          diamond_diameter=[1.45, 1.5]))
        self.assertEqual(x['finding'], 'land_interference_possible')
        self.assertEqual(x['capacity'], ['0', '0'])
        self.assertEqual(x['limit_width_by_pitch'], '-0.05')

    def test_zero_residual(self):
        r = recheck(sample(hole_pitch=[40, 40], pin_pitch=[39.99, 40.01], pitch_reserve=0))
        self.assertIsNone(r['limit_width_by_pitch'])
        self.assertEqual(r['required_at_land'], '0')
        self.assertEqual(r['tangency_diameter'], ['1.5', '1.5'])

    def test_diametral_interference_does_not_turn_into_clearance(self):
        for change in (dict(round_hole=[3.97, 4]), dict(diamond_diameter=[1.3, 1.501])):
            r = recheck(sample(**change))
            self.assertEqual(r['status'], 'hold')
            self.assertEqual(r['finding'], 'diametral_interference_possible')
            self.assertNotIn('capacity', r)

    def test_unrounded_squared_boundary(self):
        for end, ok in [('1.299999999999999999', True), ('1.3', True), ('1.300000000000000001', False)]:
            r = recheck(plane(hole_pitch=[50.2, 50.2], pin_pitch=[50, 50],
                              diamond_diameter=[1.25, end], pitch_reserve=0))
            self.assertEqual(r['fits_without_reserve'], ok)
            self.assertEqual(r['status'], 'review_only' if ok else 'hold')

    def test_capacity_encloses_contact_and_shifts_are_safe(self):
        for w, d in product(['0.1', '0.35', '1.1'], ['1.22', '1.35', '1.499999999999999999']):
            r = recheck(plane(land_width=w, diamond_diameter=['1.2', d], pitch_reserve=0,
                              hole_pitch=[40.2, 40.2], pin_pitch=[40, 40]))
            lo, hi = map(F, r['capacity'])
            def distance2(x):
                return (x+F(w)/2)**2+(F(d)**2-F(w)**2)/4
            self.assertGreater(lo, 0)
            self.assertLessEqual(distance2(lo), F(9, 16))
            self.assertGreaterEqual(distance2(hi), F(9, 16))
            for shift in map(F, r['guaranteed_pin_pitch_shift']):
                self.assertLessEqual(distance2(abs(F(1, 5)-shift)), F(9, 16))

    def test_fixture_and_standalone_check_use_the_same_contact(self):
        for w, high in product([.42, .5, .51], ['40.209', '40.210', '40.211']):
            case = sample(land_width=w, pitch_reserve=0, pin_pitch=[40, 40],
                          hole_pitch=[40, high])
            fit = {k: case[k] for k in ('round_diameter', 'diamond_diameter',
                                        'land_width', 'hole_pitch', 'pin_pitch')}
            setup = dict(round='r', diamond='s', relief=[1, 0], fit=fit)
            positions = dict(r=dict(kind='hole', entry='f', end='through', xy=[0, 0],
                                    diameter=case['round_hole']),
                             s=dict(kind='hole', entry='f', end='through', xy=[40, 0],
                                    diameter=case['diamond_hole']))
            if recheck(case)['fits_without_reserve']:
                result = round_diamond(setup, list(positions), positions)
                self.assertEqual(result['fit']['residual_at_diamond'], recheck(case)['required_at_land'])
            else:
                with self.assertRaisesRegex(ValueError, '干涉'):
                    round_diamond(setup, list(positions), positions)

    def test_inputs_cannot_mix_contact_models_or_units(self):
        for change in [dict(units='in'), dict(reference='free'), dict(reference='plane'),
                       dict(basis=''), dict(round_hole=None), dict(hole_pitch=[0, 0]),
                       dict(land_width=True), dict(land_width=1.28), dict(land_width=0),
                       dict(diamond_diameter=[1.2, 1.1]), dict(pitch_reserve=-1),
                       dict(assumed_center=True)]:
            with self.assertRaises(ValueError):
                recheck(sample(**change))
        for key in ('round_hole', 'round_diameter'):
            data = sample()
            del data[key]
            with self.assertRaises(ValueError):
                recheck(data)
