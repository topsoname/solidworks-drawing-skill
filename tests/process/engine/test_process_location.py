"""Local radial setup errors. All dimensions and part names here are synthetic."""
from copy import deepcopy
from math import cos, radians, sin
from unittest import TestCase

from process_route import review
from .test_process_route import FACE, drill, op, route


def shaft(lo, hi):
    return dict(kind='shaft', diameter=[lo, hi], axis='Z', xy=[0, 0])


def pin(**kw):
    spec = dict(on='b', work='h', locator='free_pin', datum='b', point='axis',
                pin_diameter=[11.94, 11.98])
    return {**spec, **kw}


def vee(angle=0, point='axis', **kw):
    spec = dict(on='od', work='h', locator='vee', datum='od', point=point,
                included_deg=90, direction_deg=angle)
    return {**spec, **kw}


def setup(**checks):
    item = op('cross', drill(), location_errors=checks)
    item['locate'] = ['base'] + sorted({spec['on'] for spec in checks.values()})
    data = route(item, op('next', FACE))
    data['planes'] = {'top': '+Z', 'base': '-Z'}
    data['stock'].update(od=shaft(31.92, 32), large=shaft(50, 50.1),
                         b=dict(kind='hole', entry='top', diameter=[12, 12.04],
                                xy=[0, 0], end='through'))
    return data


def result(data):
    doc = review(data)
    if doc['status'] == 'hold':
        raise AssertionError(doc['reason'])
    return doc['operations'][0]['fixture']['location_errors']


class LocationTests(TestCase):
    def test_free_both_extremes_and_seated_contact(self):
        seated = pin(locator='seated_pin', direction_deg=0)
        data = setup(any_side=pin(max_variation=.1), fixed=seated, transverse=dict(seated, direction_deg=90),
                     oblique=dict(seated, direction_deg=30), reversed=dict(seated, direction_deg=180))
        before = deepcopy(data)
        r = result(data)
        self.assertEqual(before, data)
        self.assertEqual(r['any_side']['diametral_gap'], ['0.02', '0.1'])
        self.assertEqual(r['any_side']['variation'], '0.1')
        self.assertEqual(r['fixed']['variation'], '0.04')
        self.assertEqual(r['transverse']['variation'], '0')
        self.assertEqual(r['reversed']['variation'], '0.04')
        self.assertAlmostEqual(float(r['oblique']['variation']), .04*cos(radians(30)), places=12)

    def test_fixed_pin_and_contact_tangent_are_correlated(self):
        fixed = pin(locator='seated_pin', direction_deg=0, pin_diameter=[11.96]*2)
        r = result(setup(wall=dict(fixed, point='minus', max_variation=0),
                         opposite=dict(fixed, point='plus'), center=fixed,
                         moving=pin(point='minus'), remote=pin(datum='large', axis_span=0, point='plus')))
        self.assertEqual([q['variation'] for q in r.values()], ['0', '0.04', '0.02', '0.1', '0.15'])

    def test_vee_tangent_uses_the_same_diameter(self):
        r = result(setup(bottom=vee(0, 'minus'), top=vee(0, 'plus'), center=vee(),
                         side=vee(90, 'minus'), horizontal=vee(90),
                         near=vee(45, 'minus', max_variation=0), far=vee(135, 'plus', max_variation=0)))
        for key, sign in [('bottom', -1), ('top', 1), ('center', 0)]:
            self.assertAlmostEqual(float(r[key]['variation']), .04*(2**.5+sign), places=12)
            self.assertTrue(r[key]['estimated_trig'])
        self.assertEqual([r[k]['variation'] for k in ('side', 'horizontal', 'near', 'far')],
                         ['0.04', '0', '0', '0'])

    def test_vee_projected_against_other_journal(self):
        r = result(setup(step=vee(150, 'minus', included_deg=110, datum='large', axis_span=.013)))
        self.assertFalse(r['step']['shared_diameter'])
        self.assertAlmostEqual(float(r['step']['variation']),
                               .04*abs(cos(radians(150)))/sin(radians(55)) + .05 + .013, places=12)

    def test_worst_case_over_both_extremes_for_various_senses(self):
        for included in (35, 60, 100, 120):
            for a in (0, 20, 60, 90, 105, 120, 170, 180):
                for point, k in [('plus', 1), ('minus', -1), ('axis', 0)]:
                    spec = vee(a, point, included_deg=included)
                    variation = result(setup(dim=spec))['dim']['variation']
                    def coordinate(rad):
                        height = rad/sin(radians(included/2))
                        return height*cos(radians(a)) + k*rad
                    self.assertAlmostEqual(float(variation), abs(coordinate(16)-coordinate(15.96)), places=12)

    def test_exact_limit_approximate_boundary_and_excess(self):
        self.assertEqual(result(setup(k=vee(included_deg=60, max_variation=.08)))['k']['variation'], '0.08')
        for spec in (vee(max_variation=.056568542494924), vee(max_variation=.056),
                     pin(max_variation='0.099999999999999999'), pin(max_variation=-.1)):
            r = review(setup(test=spec))
            self.assertEqual((r['failed'], r['pending'], r['operations']), ('cross', ['next'], []))
            self.assertIn('test', r['reason'])

    def test_unsupported_geometry_inconsistent_contacts_or_directions(self):
        for spec in (pin(pin_diameter=[11.9, 12.001]), pin(direction_deg=0), pin(locator='seated_pin'),
                     vee(point='left'), vee(included_deg=0), vee(181), vee(-1), vee(included_deg=180),
                     vee(pin_diameter=[1, 2]), pin(axis_span=0), vee(datum='large'),
                     vee(datum='large', axis_span=-1), vee(datum='h', axis_span=0),
                     vee(work='top'), pin(datum='side', axis_span=0), pin(point='axis', locator='vee')):
            with self.subTest(spec=spec):
                self.assertEqual(review(setup(k=spec))['status'], 'hold')
        data = setup(k=pin(datum='od', axis_span=.015))
        data['stock']['od']['axis'] = 'X'
        self.assertEqual(review(data)['status'], 'hold')
        data = setup(k=pin())
        data['stock']['b'].update(end='blind', depth=[5, 6])
        self.assertEqual(review(data)['status'], 'hold')

    def test_uses_only_verified_incoming_contact(self):
        data = setup(k=vee())
        data['operations'][0]['locate'] = ['base']
        self.assertEqual(review(data)['status'], 'hold')
        data = setup(k=pin())
        data['operations'][0]['location_errors'] = {}
        self.assertEqual(review(data)['status'], 'hold')

    def test_paired_pin_check_cannot_change_round_fit_or_select_diamond(self):
        data = setup(k=pin())
        step = data['operations'][0]
        data['stock']['s'] = dict(data['stock']['b'], xy=[36, 0])
        step['locate'].append('s')
        step['pins'] = dict(round='b', diamond='s', relief=[1, 0],
                            fit=dict(round_diameter=[11.94, 11.98], diamond_diameter=[11.88, 11.91],
                                     hole_pitch=[36, 36], pin_pitch=[36, 36], land_width=4))
        self.assertEqual(result(data)['k']['variation'], '0.1')
        for spec in (pin(pin_diameter=[11.95, 11.98]), pin(on='s', datum='s'),
                     pin(locator='seated_pin', direction_deg=45)):
            step['location_errors']['k'] = spec
            self.assertEqual(review(data)['status'], 'hold')

    def test_axis_extrema_distinguish_single_offset_from_batch_spread(self):
        seat = pin(locator='seated_pin', direction_deg=0, pin_diameter=[29.98, 29.993])
        d = setup(stable=seat, same=dict(seat, pin_diameter=[29.98]*2),
                  free=pin(pin_diameter=seat['pin_diameter']), reverse=dict(seat, direction_deg=180),
                  step=dict(seat, datum='large', point='minus', axis_span=.015))
        d['stock']['b']['diameter'] = [30, 30.021]
        d['stock']['large'] = shaft(49.984, 50)
        rows = result(d)
        self.assertEqual(rows['stable']['axis_projection'],
                         dict(minimum='0.0035', maximum='0.0205', peak_abs='0.0205', span='0.017'))
        self.assertEqual(rows['same']['axis_projection'],
                         dict(minimum='0.01', maximum='0.0205', peak_abs='0.0205', span='0.0105'))
        self.assertEqual(rows['free']['axis_projection']['span'], '0.041')
        self.assertEqual(rows['reverse']['axis_projection'],
                         dict(minimum='-0.0205', maximum='-0.0035', peak_abs='0.0205', span='0.017'))
        self.assertEqual(rows['step']['axis_projection'], rows['stable']['axis_projection'])
        self.assertEqual(rows['step']['variation'], '0.04')

    def test_axis_offset_and_dimension_variation_can_be_checked_independently(self):
        k = pin(locator='seated_pin', direction_deg=0, max_axis_offset=.05, max_variation=.04)
        self.assertEqual(result(setup(k=k))['k']['max_axis_offset'], '0.05')
        self.assertIn('最大绝对偏移', review(setup(k=dict(k, max_axis_offset=.045)))['reason'])
        self.assertIn('定位误差', review(setup(k=dict(k, max_variation=.0399)))['reason'])
        self.assertEqual(review(setup(k=vee(max_axis_offset=.1)))['status'], 'hold')

    def test_varying_vee_included_angle_with_fixed_bisector(self):
        for direction in (0, 30, 45, 85, 90, 120, 180):
            for sign, point in ((-1, 'minus'), (0, 'axis'), (1, 'plus')):
                k = vee(direction, point, included_deg=[89.5, 90.5])
                row = result(setup(k=k))['k']
                self.assertEqual(row['included_deg'], ['89.5', '90.5'])
                ordinates = [d/2*(cos(radians(direction))/sin(radians(a/2))+sign)
                             for d in (31.92, 31.95, 32) for a in (89.5, 89.9, 90., 90.3, 90.5)]
                self.assertAlmostEqual(float(row['variation']), max(ordinates)-min(ordinates), places=11)
        for angles in ([90, 89], [0, 80], [45, 180], [30], []):
            self.assertEqual(review(setup(k=vee(included_deg=angles)))['status'], 'hold')

    def test_axis_and_upper_generatrix_are_distinct_even_with_one_nominal_cut(self):
        d = setup(center=vee(point='axis'), upper=vee(point='plus'), lower=vee(point='minus'))
        d['stock']['od'] = shaft(79.88, 80)
        values = result(d)
        for key, expected in [('center', .084852813742), ('upper', .144852813742),
                              ('lower', .024852813742)]:
            self.assertAlmostEqual(float(values[key]['variation']), expected, places=11)

    def test_tangent_normal_cancels_contact_generatrix(self):
        face = dict(on='od', work='h', locator='tangent_plane', datum='od', direction_deg=0)
        for direction, sign in ((0, 1), (180, -1), (60, .5), (90, 0), (120, -.5)):
            points = dict(minus=-1, axis=0, plus=1)
            data = setup(**{p: dict(face, point=p, direction_deg=direction) for p in points})
            before = deepcopy(data)
            results = result(data)
            self.assertEqual(before, data)
            for p, pos in points.items():
                row = results[p]
                self.assertAlmostEqual(float(row['variation']), abs(sign+pos)*.04)
                self.assertFalse(row['estimated_trig'])
                self.assertNotIn('axis_projection', row)
                self.assertNotIn('relative_axis_projection', row)

    def test_step_support_distinguishes_zone_and_one_sided_range(self):
        face = dict(on='large', work='h', locator='tangent_plane', datum='od',
                    direction_deg=0, point='minus')
        data = setup(zone=dict(face, coaxial_zone_diameter=.024, max_variation=.114),
                     signed=dict(face, axis_limits=[.004, .012]),
                     measured=dict(face, axis_limits=[-.012, -.012]),
                     total=dict(face, axis_span=.024))
        checks = result(data)
        self.assertEqual(checks['zone']['relative_axis_projection'], dict(
            source='coaxial_zone_diameter', minimum='-0.012', maximum='0.012', peak_abs='0.012', span='0.024'))
        self.assertEqual(checks['signed']['relative_axis_projection'], dict(
            source='axis_limits', minimum='0.004', maximum='0.012', peak_abs='0.012', span='0.008'))
        self.assertEqual(checks['zone']['variation'], '0.114')
        self.assertEqual(checks['signed']['variation'], '0.098')
        self.assertEqual(checks['measured']['variation'], '0.09')
        self.assertEqual(checks['measured']['relative_axis_projection']['peak_abs'], '0.012')
        self.assertEqual(checks['total']['variation'], '0.114')
        self.assertNotIn('relative_axis_projection', checks['total'])
        data['operations'][0]['location_errors']['zone']['max_variation'] = .1139
        self.assertEqual(review(data)['status'], 'hold')

    def test_seated_pin_and_other_axis_movement_are_distinct(self):
        p = pin(locator='seated_pin', point='minus', direction_deg=180, datum='od',
                coaxial_zone_diameter=.02)
        r = result(setup(d=p))['d']
        self.assertEqual(r['axis_projection']['span'], '0.04')
        self.assertEqual(r['axis_projection']['peak_abs'], '0.05')
        self.assertEqual(r['relative_axis_projection']['span'], '0.02')
        self.assertEqual(r['relative_axis_projection']['peak_abs'], '0.01')
        self.assertEqual(r['variation'], '0.1')

    def test_vee_projection_on_distinct_radius(self):
        r = result(setup(f=vee(30, 'minus', datum='large', axis_limits=[-.003, .005])))['f']
        self.assertAlmostEqual(float(r['variation']), .04*cos(radians(30))/sin(radians(45))+.05+.008)
        self.assertTrue(r['estimated_trig'])

    def test_tangent_and_axis_require_unique_compatible_input(self):
        face = dict(on='large', work='h', locator='tangent_plane', datum='od',
                    direction_deg=90, point='axis', coaxial_zone_diameter=.012)
        for bad in [dict(included_deg=60), dict(pin_diameter=[12, 12]), dict(max_axis_offset=0),
                    dict(on='b'), dict(axis_span=.006), dict(axis_limits=[0, .012]),
                    dict(coaxial_zone_diameter=0), dict(coaxial_zone_diameter=-1),
                    dict(direction_deg=185), dict(datum='large')]:
            with self.subTest(bad=bad):
                self.assertEqual(review(setup(t={**face, **bad}))['status'], 'hold')
        moved = setup(d=face)
        moved['stock']['large']['xy'] = [3, 0]
        self.assertEqual(review(moved)['status'], 'hold')
        unknown = setup(d=pin(datum='od', coaxial_zone_diameter=.04))
        del unknown['stock']['b']['xy']
        self.assertEqual(review(unknown)['status'], 'hold')
        for bad in (pin(axis_limits=[0, 1]), vee(datum='large', axis_limits=[.06, .03])):
            self.assertEqual(review(setup(d=bad))['status'], 'hold')
