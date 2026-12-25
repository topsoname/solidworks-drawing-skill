"""Complete tapered bores. Independent seats and uncompensated probe centres."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from math import atan, degrees, sqrt
from unittest import TestCase

from process_chain import bounds
from process_route import review
from process_taper import angles
from process_taper_gauge import seated, traces


def ball(d, h):
    return dict(diameter=[d, d], top_depth=[h, h])


def path(d, h):
    return dict(path_diameter=[d, d], depth=[h, h])


def route(probe=False, reverse=False):
    planes = dict(L='+Z', S='-Z', side='+X', other='-X')
    stock = {k: dict(kind='plane') for k in planes}
    stock['L'].update({'from': 'S', 'size': [24, 24]})
    stock['h'] = dict(kind='hole', xy=[3, -4], diameter=[9.8, 10], entry='S', end='through')
    step = dict(method='taper_bore', feature='h', entry='L', exit='S', max_offset=.04,
                large_diameter=[24.99, 25.01], small_diameter=[10.99, 11.01],
                angle=dict(kind='half', limits_deg=[16.2, 16.35]), allowance=[.455, 7.645])
    if probe:
        a, b = (12, 19) if reverse else (19, 12)
        record = dict(method='probe_centers', probe_diameter=[2.4, 2.4],
                      near=path(a, 6), far=path(b, 18))
    else:
        record = dict(method='successive_balls', large=ball(21.2, -5.6), small=ball(12.8, 13.6))
    origin = 'S' if reverse else 'L'
    record.update({'from': origin, 'feature': 'h'})
    op = dict(id='T', locate=['S', 'side'], clamp=['other'], inspect_from=[origin],
              steps=[step], taper_gauge=record, highlight='red_thick')
    return dict(units='mm', planes=planes, stock=stock, operations=[op])


class TaperPlan(TestCase):
    def test_two_independent_measurements_both_references(self):
        for args in [(), (True,), (True, True)]:
            record = review(route(*args))
            self.assertEqual(record['status'], 'review_only', record.get('reason'))
            row = record['operations'][0]
            self.assertEqual(row['profile'], 'taper')
            self.assertNotIn('diameter', row['outgoing']['h'])
            self.assertEqual(row['changes'][0]['radial_stock'], ['0.455', '7.645'])
            gauge = row['fixture']['taper_gauge']
            self.assertFalse(gauge['released'] or gauge['contact_verified'] or gauge['access_verified'])
            self.assertAlmostEqual(gauge['angles']['approx_half_deg'][0], degrees(atan(7/24)))
            observed = gauge['inferred']
            self.assertEqual(observed['large_diameter'], ['25']*2)
            self.assertEqual(observed['small_diameter'], ['11']*2)
            if args:
                self.assertEqual(observed['diameter_compensation'], ['2.5']*2)
                contacts = [['6.336']*2, ['18.336']*2]
                self.assertEqual(observed['contact_depths_from_large'], contacts[::-1] if len(args) == 2 else contacts)
            else:
                self.assertEqual(observed['contact_depths_from_large'], [['7.968']*2, ['21.792']*2])
                self.assertEqual(observed['center_difference'], ['15']*2)

    def test_exact_45_degree_bound_and_angle_convention(self):
        for kind, d in [('half', 45), ('included', 90)]:
            spec = dict(kind=kind, limits_deg=[d, d])
            self.assertEqual(angles(bounds([1, 1]), spec)['approx_included_deg'], [90]*2)
            with self.assertRaises(ValueError):
                angles((Fraction(1), Fraction(1)+Fraction(1, 10**18)), spec)
        data = route()
        step = data['operations'][0]['steps'][0]
        step['angle']['kind'] = 'included'
        self.assertEqual(review(data)['status'], 'hold')
        step['angle']['limits_deg'] = [32.4, 32.7]
        self.assertEqual(review(data)['status'], 'review_only')
        step['angle']['kind'] = 'taper'
        self.assertEqual(review(data)['status'], 'hold')

    def test_no_incomplete_stock_or_guessing_input_semantics(self):
        for edit in [
            lambda s, op, t: s['h'].pop('xy'),
            lambda s, op, t: s['h'].update(end='blind', depth=[6, 7]),
            lambda s, op, t: s.update(extra=dict(s['h'], xy=[0, 0])),
            lambda s, op, t: s.update(L=dict(kind='plane')),
            lambda s, op, t: t.update(exit='side'),
            lambda s, op, t: t.update(entry='S'),
            lambda s, op, t: t.update(large_diameter=[10, 11]),
            lambda s, op, t: t.update(max_offset=.5),
            lambda s, op, t: t.update(allowance=[.456, 7.645]),
            lambda s, op, t: t.update(allowance=[.455, 7.644]),
            lambda s, op, t: t.update(diameter=[11, 25]),
            lambda s, op, t: op.update(inspect_from=['S']),
            lambda s, op, t: op['steps'].append(dict(t)),
            lambda s, op, t: op['taper_gauge'].update(method='opposed_in_diameter'),
            lambda s, op, t: op['taper_gauge'].update(large=ball(21.2, 5.6)),
            lambda s, op, t: op['taper_gauge'].update(zero_correction=[-.1, .1]),
            lambda s, op, t: op['taper_gauge'].update(feature='unknown'),
            lambda s, op, t: op['taper_gauge'].update(probe_diameter=[2, 3]),
        ]:
            data = route()
            op = data['operations'][0]
            edit(data['stock'], op, op['steps'][0])
            self.assertEqual(review(data)['status'], 'hold', data)
        self.assertEqual(review(route(False, True))['status'], 'hold')
        data = route()
        data['operations'].append(dict(deepcopy(data['operations'][0]), id='later'))
        self.assertEqual(review(data)['failed'], 'later')

    def test_contact_points_not_sphere_centres_decide_whether_seated(self):
        zero = bounds([0, 0])
        with self.assertRaisesRegex(ValueError, '切点'):
            seated(ball(21.2, -5.6), ball(12.8, 13.6), bounds([21.792, 24]), zero)
        with self.assertRaisesRegex(ValueError, '切点'):
            traces([2.4]*2, path(19, 6), path(12, 18), bounds([18.3]*2), zero, True)
        with self.assertRaisesRegex(ValueError, '切点'):
            seated(ball(21.2, -13.6), ball(12.8, 5.6), bounds([24]*2), zero)
        with self.assertRaisesRegex(ValueError, '球径'):
            seated(ball(12, -1), ball(6, 5), bounds([24]*2), zero)
        for a, b in [(path(12, 6), path(19, 18)), (path(19, 18), path(12, 6)),
                     (path(19, 6), path(19, 18)), (path(19, -1), path(12, 6))]:
            with self.assertRaises(ValueError):
                traces([2.4]*2, a, b, bounds([24]*2), zero, True)

    def test_reading_intervals_enclose_extremes_and_cancel_the_one_zero(self):
        d, e, x, y = [21.19, 21.21], [12.79, 12.81], [-5.61, -5.59], [13.59, 13.61]
        zero, width = [-.04, .04], [23.99, 24.01]
        large, small, slope, _ = seated(dict(diameter=d, top_depth=x), dict(diameter=e, top_depth=y),
                                         bounds(width), bounds(zero))
        for D, E, X, Y, Z, L in product(d, e, x, y, zero, width):
            first, last = X+Z+D/2, Y+Z+E/2
            sine = (D-E)/(2*(last-first))
            t = sine/sqrt(1-sine*sine)
            diameter = D*sqrt(1+t*t)+2*t*first
            for value, target in [(diameter, large), (diameter-2*L*t, small), (t, slope)]:
                self.assertTrue(float(target[0])-1e-12 <= value <= float(target[1])+1e-12)
        for end in [True, False]:
            a, b = (19, 12) if end else (12, 19)
            observed = traces([2.4]*2, path(a, 6), path(b, 18), bounds(width), bounds(zero), end)
            self.assertEqual(observed[2], (Fraction(7, 24),)*2)
            self.assertEqual(observed[3]['diameter_compensation'], ['2.5']*2)
