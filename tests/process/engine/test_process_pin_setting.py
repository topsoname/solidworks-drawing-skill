"""Signed round-pin to drill coordinates. Dimensions here are synthetic."""
from copy import deepcopy
from math import cos, radians
from unittest import TestCase

from process_route import review
from .test_process_location import pin, result, setup, vee
from .test_process_route import REAM


def seated(**changes):
    spec = dict(direction='+X', nominal=32, deviations=[-.04, .04], error=[-.01, .01])
    return pin(locator='seated_pin', direction_deg=0, pin_setting={**spec, **changes})


def plan(check, **extra):
    data = setup(pitch=check, **extra)
    data['stock']['b']['xy'] = [2, 4]
    step = data['operations'][0]['steps'][0]
    step['xy'] = [34, 4]
    return data


def pitch(data):
    return result(data)['pitch']['pin_setting']


class PinSettingTests(TestCase):
    def test_fixed_setting_compensates_for_offset_without_changing_the_hole_drawing(self):
        p = plan(dict(seated(value=32.03), max_variation=.04))
        original = deepcopy(p)
        r = pitch(p)
        self.assertEqual(p, original)
        self.assertEqual(r['target'], ['31.96', '32.04'])
        self.assertEqual(r['net'], ['-0.06', '0'])
        self.assertEqual(r['setting_window'], ['32.02', '32.04'])
        self.assertEqual(r['hole_spacing'], ['31.97', '32.03'])
        self.assertEqual([r['lower_margin'], r['upper_margin']], ['0.01', '0.01'])
        self.assertFalse(r['released'])
        self.assertEqual(review(p)['operations'][0]['outgoing']['h']['xy'], ['34', '4'])
        self.assertNotIn('value', pitch(plan(seated())))

    def test_variation_alone_cannot_verify_a_setting(self):
        p = plan(dict(seated(value=32), max_variation=.04))
        r = review(p)
        self.assertEqual(r['status'], 'hold')
        self.assertIn('31.94', r['reason'])
        self.assertIn('32.02', r['reason'])
        for value in (32.02, 32.04):
            self.assertEqual(pitch(plan(seated(value=value)))['value'], str(value))
        for value in ('32.019999999999999999', '32.040000000000000001'):
            self.assertEqual(review(plan(seated(value=value)))['status'], 'hold')
        r = review(plan(dict(seated(value=32.03), max_variation=.039)))
        self.assertIn('定位误差', r['reason'])

    def test_one_sided_tolerance_need_not_include_basic_dimension(self):
        p = plan(seated(deviations=[.01, .08], error=[-.003, .007], value=32.07))
        r = pitch(p)
        self.assertEqual(r['setting_window'], ['32.063', '32.083'])
        self.assertEqual(r['hole_spacing'], ['32.017', '32.067'])
        back = dict(seated(direction='-X', nominal=-32, deviations=[-.08, -.01],
                           error=[-.007, .003], value=-32.07), direction_deg=180)
        b = pitch(plan(back))
        self.assertEqual(b['setting_window'], ['-32.083', '-32.063'])
        self.assertEqual(b['hole_spacing'], ['-32.067', '-32.017'])
        self.assertEqual(b['upper_margin'], r['lower_margin'])

    def test_unknown_contact_side_can_rule_out_a_fixed_setting(self):
        k = pin(pin_setting=seated()['pin_setting'])
        r = review(plan(k))
        self.assertEqual(r['status'], 'hold')
        self.assertIn('超出公差宽度 0.04', r['reason'])
        k['pin_setting']['deviations'] = [-.06, .06]
        self.assertEqual(pitch(plan(k))['setting_window'], ['32', '32'])
        k['pin_setting']['value'] = 32
        self.assertEqual(pitch(plan(k))['hole_spacing'], ['31.94', '32.06'])

    def test_angular_range_crossing_transverse_and_near_tangent(self):
        k = dict(seated(value=32), direction_deg=[60, 120])
        report = result(plan(k))['pitch']
        self.assertEqual(report['direction_deg'], ['60', '120'])
        self.assertEqual(report['variation'], '0.05')
        self.assertEqual(report['pin_setting']['hole_spacing'], ['31.965', '32.035'])
        self.assertEqual(report['pin_setting']['setting_window'], ['31.995', '32.005'])
        t = pin(locator='seated_pin', direction_deg=[0, 60], point='minus', pin_diameter=[11.96]*2)
        # Same bore diameter in radius and displacement. At zero the two cancel.
        self.assertEqual(result(plan(t))['pitch']['variation'], '0.02')

    def test_oblique_contact_bounds_and_joint_limit(self):
        k = dict(seated(), direction_deg=[14, 33])
        r = result(plan(k))['pitch']
        self.assertTrue(r['estimated_trig'])
        low, high = map(float, r['pin_setting']['setting_window'])
        self.assertAlmostEqual(low, 31.97+.05*cos(radians(14)), places=12)
        self.assertAlmostEqual(high, 32.03+.01*cos(radians(33)), places=12)
        for angle in ([30, 20], [-.001, 50], [0, 181], [0, 180, 180], [0], True, None):
            with self.subTest(angle=angle):
                self.assertEqual(review(plan(dict(k, direction_deg=angle)))['status'], 'hold')

    def test_projection_uses_named_axis_even_from_the_other_end(self):
        for entry, direction in [('+X', '+Z'), ('-X', '+Z'), ('+Y', '+Z'),
                                 ('-Y', '+Z'), ('+Z', '+Y'), ('-Z', '+Y')]:
            with self.subTest(entry=entry):
                p = plan(seated(direction=direction))
                p['planes'] = {'top': entry, 'base': ('-' if entry[0] == '+' else '+') + entry[1]}
                p['stock']['b']['entry'] = 'base'
                p['operations'][0]['steps'][0]['xy'] = [-8, 36]
                self.assertEqual(pitch(p)['nominal'], '32')

    def test_scope_and_conflicts(self):
        bad = [seated(direction='-X'), seated(nominal=31.9999), seated(direction='+Z'),
               seated(error=[.1, -.1]), seated(value=None), seated(deviations=[0, -1]),
               seated(target=[31, 33]), seated(direction='right'), dict(seated(), pin_setting=None),
               dict(seated(), datum='large', axis_span=.03), dict(seated(), point='minus'),
               vee(pin_setting=seated()['pin_setting'])]
        for key in ('nominal', 'direction', 'deviations', 'error'):
            x = seated()
            del x['pin_setting'][key]
            bad.append(x)
        for k in bad:
            with self.subTest(k=k):
                self.assertEqual(review(plan(k))['status'], 'hold')
        other = dict(seated(direction='-X', nominal=-32), direction_deg=180)
        self.assertIn('同一方向', review(plan(seated(), other=other))['reason'])
        p = plan(seated())
        p['operations'][0]['steps'].append(REAM)
        self.assertEqual(review(p)['status'], 'hold')

    def test_coordinates_geometry_and_parallelism_are_required(self):
        p = plan(seated())
        for which in ('pin', 'work', 'planes', 'nonparallel', 'overlap'):
            a = deepcopy(p)
            if which == 'pin':
                del a['stock']['b']['xy']
            elif which == 'work':
                del a['operations'][0]['steps'][0]['xy']
            elif which == 'planes':
                del a['planes']
            elif which == 'nonparallel':
                a['stock']['b']['entry'] = 'side'
                a['planes']['side'] = '+X'
            else:
                a['operations'][0]['steps'][0]['xy'] = [5, 4]
                a['operations'][0]['location_errors']['pitch']['pin_setting']['nominal'] = 3
            with self.subTest(which=which):
                self.assertEqual(review(a)['status'], 'hold')
