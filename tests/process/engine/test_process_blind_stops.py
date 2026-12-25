"""Signed axis coordinates for stepped blind holes, without machine commands."""
from copy import deepcopy
from itertools import product
from math import radians, tan
from unittest import TestCase

from process_access import access


def sample():
    return dict(method='blind_stops', units='mm', datum='top', entry='ledge',
                entry_at=[-3.04, -2.96], feed='-Z', wall=[20, 20.2],
                pilot=dict(diameter=[6.4, 6.5], point_angle=[90, 90], depth=[13.8, 14.2],
                           min_web=2.5),
                chamfer=dict(radial=[.4, .7], included_angle=[90, 90], flat_diameter=[.6, .7],
                             cutting_diameter=[9, 9.2]),
                tap=dict(size='M8×1.25', depth=[8.9, 9.3],
                         travel=dict(tool='t', basis='synthetic', thread_size='M8×1.25',
                                     application='partial_only', lead_in=[2.4, 2.5],
                                     projection=[.2, .3], min_gap=1)),
                observed=dict(pilot=[-20.3, -20.2], chamfer=[-6.5, -6.4], tap=[-14.83, -14.77]))


class BlindStops(TestCase):
    def test_depth_from_ledge_is_not_the_tip_coordinate(self):
        p = sample()
        original = deepcopy(p)
        g = access(p)
        self.assertEqual(p, original)
        self.assertEqual(g['status'], 'review_only')
        self.assertFalse(g['approved'] or g['released'] or g['unobserved'])
        stop = g['stops']
        a, b, c = (stop[k] for k in ('pilot', 'chamfer', 'tap'))
        self.assertEqual(a['full_depth'], ['13.8', '14.2'])
        self.assertEqual(a['tip_depth_envelope'], ['17', '17.45'])
        self.assertEqual(a['web_lower'], '2.55')
        self.assertEqual(a['tip_coordinate_envelope'], ['-20.49', '-19.96'])
        self.assertEqual(a['common_coordinate_window'], ['-20.36', '-20.09'])
        self.assertEqual(a['observed_from_entry'], ['17.16', '17.34'])
        self.assertEqual(b['mouth_diameter'], ['7.2', '7.9'])
        self.assertEqual(b['axial_on_wall'], ['0.4', '0.7'])
        self.assertEqual(b['tip_depth_envelope'], ['3.25', '3.65'])
        self.assertEqual(b['common_coordinate_window'], ['-6.51', '-6.39'])
        self.assertEqual(c['full_thread_end'], ['8.9', '9.3'])
        self.assertEqual(c['travel']['tip_to_full'], ['2.6', '2.8'])
        self.assertEqual(c['common_coordinate_window'], ['-14.86', '-14.74'])
        self.assertTrue(all(row['within'] for row in stop.values()))

    def test_each_feed_axis_uses_datum_sign_not_absolute_depth(self):
        for axis, direction in product('XYZ', '+-'):
            p = sample()
            p['feed'] = direction+axis
            if direction == '+':
                # A positive feed can start on the negative side of zero.
                p['observed'] = {k: [-x-6 for x in reversed(v)] for k, v in p['observed'].items()}
            g = access(p)
            self.assertEqual(g['status'], 'review_only')
            self.assertEqual(g['stops']['pilot']['observed_from_entry'], ['17.16', '17.34'])
            p['feed'] = ('-' if direction == '+' else '+')+axis
            self.assertEqual(access(p)['status'], 'hold')

    def test_in_envelope_but_not_in_the_common_window(self):
        for key, at in (('pilot', -20.47), ('chamfer', -6.6), ('tap', -14.9)):
            p = sample()
            p['observed'][key] = [at, at]
            g = access(p)
            lo, hi = map(float, g['stops'][key]['tip_coordinate_envelope'])
            self.assertLess(lo, at)
            self.assertGreater(hi, at)
            self.assertFalse(g['stops'][key]['within'])
            self.assertIn(key, g['reason'])
            self.assertEqual(g['status'], 'hold')

    def test_no_fixed_position_works_for_all_parts(self):
        p = sample()
        del p['observed']
        p['entry_at'] = [-3.2, -2.8]
        g = access(p)
        self.assertEqual(g['status'], 'hold')
        self.assertEqual(g['unobserved'], ['pilot', 'chamfer', 'tap'])
        self.assertTrue(all(v['common_coordinate_window'] is None for v in g['stops'].values()))
        self.assertTrue(all('within' not in v for v in g['stops'].values()))

    def test_optional_stages_and_local_wall(self):
        p = sample()
        del p['observed'], p['chamfer'], p['tap']
        p.update(datum='ledge', entry_at=[0, 0])
        p['pilot']['min_web'] = '2.55'
        g = access(p)
        self.assertEqual(g['status'], 'review_only')
        self.assertEqual(g['unobserved'], ['pilot'])
        self.assertEqual(g['stops']['pilot']['common_coordinate_window'], ['-17.4', '-17.05'])
        p['pilot']['min_web'] = '2.550000000001'
        self.assertEqual(access(p)['status'], 'hold')

    def test_tap_projection_and_nearest_pilot_limit(self):
        p = sample()
        del p['observed']['tap']
        p['tap']['travel']['min_gap'] = 1.95
        g = access(p)
        self.assertEqual(g['unobserved'], ['tap'])
        self.assertEqual(g['stops']['tap']['common_coordinate_window'], ['-14.81', '-14.74'])
        p['tap']['travel']['min_gap'] = 2.11
        with self.assertRaisesRegex(ValueError, '牙深'):
            access(p)

    def test_angle_and_diameter_endpoints_checked_by_independent_geometry(self):
        p = sample()
        del p['observed'], p['tap']
        p['pilot'].update(point_angle=[117, 119], depth=[13.55, 14.34])
        p['chamfer'].update(included_angle=[81, 83], radial=[.32, .99])
        g = access(p)
        self.assertEqual(g['status'], 'review_only')
        for k in ('pilot', 'chamfer'):
            low, high = map(float, g['stops'][k]['common_coordinate_window'])
            def inside(tip):
                if k == 'pilot':
                    depths = [x-tip-d/2/tan(radians(a/2))
                              for x, d, a in product(p['entry_at'], p['pilot']['diameter'],
                                                     p['pilot']['point_angle'])]
                    return min(depths) >= 13.55 and max(depths) <= 14.34
                widths = [(x-tip)*tan(radians(a/2))+(f-d)/2
                          for x, d, a, f in product(p['entry_at'], p['pilot']['diameter'],
                                                     p['chamfer']['included_angle'],
                                                     p['chamfer']['flat_diameter'])]
                return min(widths) >= .32 and max(widths) <= .99
            self.assertTrue(inside(low+1e-9) and inside(high-1e-9))
            self.assertFalse(inside(low-1e-7) or inside(high+1e-7))

    def test_rejects_missing_layers_and_wrong_conventions(self):
        for obj, key, value in [
                ('', 'feed', 'Z'), ('', 'entry', 'top'), ('', 'units', 'inch'),
                ('', 'observed', {}), ('observed', 'tool', [12, 13]),
                ('pilot', 'point_angle', [180, 180]), ('pilot', 'min_web', 0),
                ('chamfer', 'radial', [0, 1]), ('chamfer', 'flat_diameter', [6, 6.4]),
                ('chamfer', 'included_angle', [18, 21]),
                ('chamfer', 'cutting_diameter', [7.89, 9]),
                ('tap', 'depth', [.6, 1.5]), ('tap', 'size', 'M6')]:
            with self.subTest(obj=obj, field=key), self.assertRaises(ValueError):
                p = sample()
                (p[obj] if obj else p)[key] = value
                access(p)
        p = sample()
        p['tap']['travel']['tip_from_entry'] = [11.8, 11.9]
        with self.assertRaises(ValueError):
            access(p)
        p = sample()
        del p['chamfer']
        with self.assertRaises(ValueError):
            access(p)


def temporary(**changes):
    plan = sample()
    plan['temporary'] = dict(route=['M', 'R', 'I', 'F', 'Z'], created='M',
                             uses=['R', 'F'], removed='Z', min_cleanup=.6,
                             cut_at=[-21.2, -21.1])
    plan['temporary'].update(changes)
    if 'depth' in changes:
        del plan['temporary']['cut_at']
    return plan


class TemporaryHoles(TestCase):
    def test_retained_for_workholding_until_last_use(self):
        p = temporary()
        original = deepcopy(p)
        r = access(p)
        self.assertEqual(p, original)
        self.assertEqual(r, access(p))
        self.assertEqual(r['status'], 'review_only')
        t = r['temporary']
        self.assertTrue(t['order_ok'])
        self.assertEqual(t['retain_after'], ['M', 'R', 'I', 'F'])
        self.assertEqual(t['depth'], ['18.06', '18.24'])
        self.assertEqual(t['required_depth_min'], '18.05')
        self.assertEqual(t['cleanup_lower'], '0.61')
        self.assertEqual(t['remaining_lower'], '1.76')
        self.assertFalse(t['coverage_verified'] or t['contact_verified'] or r['released'])
        self.assertEqual(t['observed_cleanup_lower']['pilot'], '0.8')

    def test_entry_offset_cancels_for_an_entry_referenced_cut(self):
        p = temporary(depth=[18.05, 18.15])
        r = access(p)
        self.assertEqual(r['status'], 'review_only')
        t = r['temporary']
        self.assertEqual(t['cut_at'], ['-21.19', '-21.01'])
        self.assertEqual(t['cleanup_lower'], '0.6')
        self.assertEqual(t['observed_cleanup_lower']['pilot'], '0.71')
        # The same global envelope used independently is a different requirement.
        r = access(temporary(cut_at=[-21.19, -21.01]))
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['temporary']['cleanup_lower'], '0.52')

    def test_all_signed_axes_and_exact_cleanup_boundary(self):
        for sign, axis in product('+-', 'XYZ'):
            p = temporary(cut_at=[-21.2, -21.09])
            p['feed'] = sign+axis
            if sign == '+':
                p['temporary']['cut_at'] = [15.09, 15.2]
                p['observed'] = {k: [-x-6 for x in reversed(v)] for k, v in p['observed'].items()}
            r = access(p)
            self.assertEqual(r['status'], 'review_only')
            self.assertEqual(r['temporary']['cleanup_lower'], '0.6')
            self.assertEqual(r['temporary']['observed_cleanup_lower']['pilot'], '0.79')
            p['temporary']['min_cleanup'] = '.6000000001'
            self.assertEqual(access(p)['status'], 'hold')

    def test_point_hidden_beyond_cylindrical_depth(self):
        p = temporary(depth=[15.1, 15.3])
        del p['observed']
        r = access(p)
        self.assertEqual(r['status'], 'hold')
        self.assertIn('切净量', r['reason'])
        self.assertEqual(r['temporary']['cleanup_lower'], '-2.35')
        self.assertFalse(r['temporary']['observed_cleanup_lower'])
        self.assertEqual(r['unobserved'], ['pilot', 'chamfer', 'tap'])

    def test_do_not_accept_an_observed_overrun_or_exhausted_wall(self):
        p = temporary()
        p['observed']['tap'] = [-20.6, -20.55]
        r = access(p)
        self.assertIn('记录的刀端', r['reason'])
        self.assertEqual(r['temporary']['observed_cleanup_lower']['tap'], '0.5')
        r = access(temporary(depth=[19.9, 20]))
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['temporary']['remaining_lower'], '0')

    def test_unavailable_during_declared_setup(self):
        for change in (dict(uses=['M']), dict(uses=['Z']), dict(uses=['I', 'R']),
                       dict(removed='I'), dict(created='Z'), dict(created='F', removed='F')):
            r = access(temporary(**change))
            self.assertFalse(r['temporary']['order_ok'])
            self.assertEqual(r['status'], 'hold')
            self.assertNotIn('retain_after', r['temporary'])

    def test_reject_unidentified_or_ambiguous_stages(self):
        for change in (dict(removed='D'), dict(route=['M', 'R', 'F', 'Z', 'F']),
                       dict(uses=[]), dict(uses=['R', 'R']), dict(uses=['missing']),
                       dict(uses='R'), dict(created=False), dict(min_cleanup=0),
                       dict(depth=[0, 1]), dict(depth=[2, 1]), dict(cut_at=['NaN', 3])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                access(temporary(**change))
        for both in (True, False):
            p = temporary()
            if both:
                p['temporary']['depth'] = [18, 18.2]
            else:
                del p['temporary']['cut_at']
            with self.assertRaises(ValueError):
                access(p)
