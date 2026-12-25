"""The same seat controls head recess, grip, thread overlap and insertion depth."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck
from .test_process_counterbore_height import controlled, counter_plan


def sample(plan=None):
    seat = (dict(depth=[2.96, 3.04], back_height=[6.98, 7.02]) if plan is None else
            dict(route=plan, operation='B', hole='h'))
    return dict(method='screw_seat', basis='illustration', seat=seat,
                screw=dict(under_head=[17.95, 18.05], head_height=[1.95, 2], washer=[.49, .51],
                           first_full=[6, 6.1], tip_loss=[.35, .4]),
                mate=dict(first_full=[.5, .6], last_full=[11, 11.5], max_insertion=10.6),
                required=dict(engagement=9.4, setback=1.3, recess=[.45, .6]),
                approach=dict(space=[20.4, 20.6], gap=.3))


class ScrewSeatTests(TestCase):
    def test_recess_and_engagement_use_different_surfaces(self):
        spec = sample()
        old = deepcopy(spec)
        report = recheck(spec)
        self.assertEqual(report['status'], 'review_only')
        self.assertEqual(report['grip'], ['7.47', '7.53'])
        self.assertEqual(report['head_recess'], ['0.45', '0.6'])
        self.assertEqual(report['penetration'], ['10.42', '10.58'])
        self.assertEqual(report['engagement_lower'], '9.42')
        self.assertEqual(report['setback'], ['1.37', '1.53'])
        self.assertEqual(report['length_window'], ['17.93', '18.07'])
        self.assertEqual(report['approach']['room'], ['0.35', '0.7'])
        self.assertEqual(report, recheck(spec))
        self.assertEqual(old, spec)
        self.assertFalse(any(report[k] for k in ('approved', 'released', 'applied')))

    def test_change_only_counterbore_at_same_part_thickness(self):
        spec = sample()
        spec['seat'] = dict(depth=[3.16, 3.24], back_height=[6.78, 6.82])
        report = recheck(spec)
        self.assertEqual(report['status'], 'hold')
        self.assertEqual(report['penetration'], ['10.62', '10.78'])
        self.assertEqual(report['issues'], ['runout_at_entry', 'too_deep', 'head_level'])
        self.assertIsNone(report['length_window'])

    def test_compensation_does_not_duplicate_thickness_uncertainty(self):
        report = recheck(sample(controlled(7)))
        self.assertEqual(report['control'], 'compensated')
        self.assertEqual(report['status'], 'review_only')
        self.assertEqual(report['depth'], ['2.96', '3.04'])
        self.assertEqual(report['back_height'], ['6.98', '7.02'])
        self.assertEqual(report['engagement_lower'], '9.42')
        self.assertEqual((report['entry'], report['back']), ('top', 'base'))
        for plan, mode in [(controlled(), 'fixed_depth'), (counter_plan(), 'entry_depth')]:
            other = recheck(sample(plan))
            self.assertEqual(other['control'], mode)
            self.assertEqual(other['back_height'], ['6.96', '7.04'])
            self.assertEqual(other['engagement_lower'], '9.4')
            self.assertEqual(other['penetration'], ['10.4', '10.6'])
            self.assertEqual(other['status'], 'review_only')

    def test_screw_length_window_is_inclusive(self):
        request = sample()
        for lo, hi, problems in [(17.93, 18.07, []), (17.92, 18, ['short_engagement']),
                                 (18, 18.08, ['too_deep'])]:
            request['screw']['under_head'] = [lo, hi]
            report = recheck(request)
            self.assertEqual(report['issues'], problems)
            self.assertEqual(report['length_window'], ['17.93', '18.07'])

    def test_screw_can_fit_seated_but_not_enter(self):
        spec = sample()
        spec['approach']['space'] = [20.3, 20.3]
        result = recheck(spec)
        self.assertEqual(result['issues'], ['insertion_space'])
        self.assertEqual(result['length_window'], ['17.93', '18'])
        del spec['approach']
        self.assertNotIn('approach', recheck(spec))
        self.assertEqual(recheck(spec)['length_window'], ['17.93', '18.07'])

    def test_do_not_count_partial_threads(self):
        spec = sample()
        spec['mate']['last_full'] = [9.9, 10]
        result = recheck(spec)
        self.assertEqual(result['governing'], ['internal'])
        self.assertEqual(result['engagement_lower'], '9.3')
        self.assertEqual(result['issues'], ['short_engagement'])
        self.assertIsNone(result['length_window'])

    def test_inadequate_external_length_and_shared_grip(self):
        spec = sample()
        spec['screw']['first_full'] = [8.5, 8.6]
        report = recheck(spec)
        self.assertEqual(report['governing'], ['external'])
        self.assertEqual(report['engagement_lower'], '8.95')
        self.assertEqual(report['issues'], ['runout_at_entry', 'short_engagement'])
        spec['mate']['last_full'] = [9, 10]
        report = recheck(spec)
        self.assertEqual(report['governing'], ['end_to_runout'])
        self.assertEqual(report['engagement_lower'], '7.87')

    def test_signed_protrusion_and_no_washer(self):
        spec = sample()
        spec['seat'] = dict(depth=[0, 0], back_height=[7.47, 7.53])
        spec['screw']['washer'] = [0, 0]
        spec['required']['recess'] = [-2, -1.95]
        result = recheck(spec)
        self.assertEqual(result['head_recess'], ['-2', '-1.95'])
        self.assertEqual(result['status'], 'review_only')
        spec['screw'].update(under_head=[7, 7], first_full=[0, 0])
        under = recheck(spec)
        self.assertEqual(under['engagement_lower'], '0')
        self.assertEqual(under['issues'], ['short_engagement'])

    def test_route_cannot_be_bypassed(self):
        request = sample(controlled(7.5))
        result = recheck(request)
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['failed'], 'B')
        request = sample(controlled())
        request['seat']['operation'] = request['seat']['route']['operations'][0]['id']
        with self.assertRaises(ValueError):
            recheck(request)
        request = sample(counter_plan())
        del request['seat']['route']['planes']
        with self.assertRaises(ValueError):
            recheck(request)

    def test_schema(self):
        for key, changes in [('screw', dict(under_head=[6, 7])), ('screw', dict(washer=[-1, 0])),
                             ('required', dict(engagement=0)), ('required', dict(setback=-1)),
                             ('mate', dict(first_full=[10, 11])), ('mate', dict(max_insertion=True)),
                             ('approach', dict(gap=0)), ('seat', dict(thickness=[10, 10])),
                             ('seat', dict(depth=[-.01, 0]))]:
            with self.subTest(key=key, changes=changes), self.assertRaises(ValueError):
                spec = sample()
                spec[key].update(changes)
                recheck(spec)
