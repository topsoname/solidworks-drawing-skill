"""Check opposing requirements against one setup, including shift error and grid."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def plan():
    return dict(method='setup_window', basis='样件',
                setting=dict(name='S', limits=[12, 15], error=[-.02, .03],
                             increment=.1, value=13.3),
                ranges=dict(shoulder=[11.8, 12.2], end=[50, 50.4], pitch=[29.9, 30.1],
                            bore=[8, 8.04]),
                checks=dict(cleanup=dict(terms=[['S', 1], ['shoulder', -1]], minimum=1.02),
                            wall=dict(terms=[['end', 1], ['S', -1], ['pitch', -1],
                                             ['bore', -.5]], minimum=2.4)))


def single(terms, ranges=None, **requirement):
    return dict(method='setup_window', basis='偏移量',
                setting=dict(name='x', limits=[-5, 5], error=[0, 0]), ranges=ranges or {},
                checks=dict(A=dict(terms=terms, **requirement)))


class SetupWindowTests(TestCase):
    def test_common_grid_and_round_trip(self):
        d = plan()
        before = deepcopy(d)
        out = recheck(d)
        self.assertEqual(out, recheck(d))
        self.assertEqual(d, before)
        self.assertEqual(out['status'], 'review_only')
        self.assertFalse(out['approved'] or out['applied'] or out['released'])
        self.assertEqual(out['common'], ['13.24', '13.45'])
        self.assertEqual(out['usable'], ['13.3', '13.4'])
        self.assertEqual(out['grid']['count'], 2)
        self.assertEqual(out['trial']['failed'], [])
        a, b = out['checks']['cleanup'], out['checks']['wall']
        self.assertEqual(a['window'], ['13.24', '15'])
        self.assertEqual(b['window'], ['12', '13.45'])
        self.assertEqual(a['trial']['closed'], ['1.08', '1.53'])
        self.assertEqual(a['over_usable']['lower_margin'], '0.06')
        self.assertEqual(b['trial']['lower_margin'], '0.15')
        self.assertEqual(b['over_usable']['lower_margin'], '0.05')

    def test_each_alone_has_a_solution_but_no_shared_setting(self):
        d = plan()
        d['ranges']['end'] = [49.78, 50.18]
        out = recheck(d)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(out['reason'], 'no_intersection')
        self.assertIsNone(out['common'])
        self.assertEqual(out['gap'], '0.01')
        self.assertEqual(out['at_lower'], ['cleanup'])
        self.assertEqual(out['at_upper'], ['wall'])
        self.assertEqual(out['trial']['failed'], ['wall'])
        self.assertTrue(all(c['window'] for c in out['checks'].values()))

    def test_setting_cancels_but_fixed_condition_still_blocks(self):
        d = plan()
        d['checks']['fixed'] = dict(terms=[['S', 1], ['pitch', 1], ['S', -1]],
                                    maximum=30.09)
        out = recheck(d)
        self.assertEqual(out['reason'], 'single_constraint')
        self.assertEqual(out['impossible'], ['fixed'])
        self.assertEqual(out['checks']['fixed']['trial']['upper_margin'], '-0.01')
        d['checks']['fixed']['maximum'] = 30.1
        self.assertEqual(recheck(d)['common'], ['13.24', '13.45'])

    def test_signed_error_shared_terms_and_double_sided_constraint(self):
        d = single([['x', -3], ['x', 1], ['r', -1], ['r', 1]], dict(r=[-10, 10]),
                   minimum=1, maximum=4)
        d['setting'].update(error=[-.2, .4], zero=.05, increment=.2)
        out = recheck(d)
        self.assertEqual(out['common'], ['-1.8', '-0.9'])
        self.assertEqual(out['usable'], ['-1.75', '-0.95'])
        self.assertEqual(out['grid']['count'], 5)
        r = out['checks']['A']['over_usable']
        self.assertEqual(r['closed'], ['1.1', '3.9'])
        self.assertEqual(r['lower_margin'], r['upper_margin'])

    def test_shared_error_cannot_fit_an_undersized_tolerance(self):
        d = single([['x', 1]], minimum=1, maximum=1.19)
        d['setting']['error'] = [-.1, .1]
        out = recheck(d)
        self.assertEqual(out['reason'], 'single_constraint')
        self.assertFalse(out['feasible'])

    def test_no_grid_value_and_offset_zero(self):
        d = single([['x', 3]], minimum=1, maximum=1.02)
        d['setting'].update(increment=.01, zero=.001)
        out = recheck(d)
        self.assertEqual(out['common'], ['1/3', '0.34'])
        self.assertEqual(out['reason'], 'no_grid_value')
        self.assertEqual(out['grid']['count'], 0)
        d['setting']['zero'] = 0
        self.assertEqual(recheck(d)['usable'], ['0.34', '0.34'])

    def test_continuous_exact_point_and_zero(self):
        for k, expected in ((3, '1/3'), (-3, '-1/3')):
            d = single([['x', k]], minimum=1, maximum=1)
            out = recheck(d)
            self.assertEqual(out['usable'], [expected]*2)
            self.assertEqual(out['checks']['A']['over_usable']['closed'], ['1', '1'])
        d = single([['x', 1]], maximum=0)
        d['setting']['value'] = 0
        self.assertEqual(recheck(d)['trial']['value'], '0')

    def test_feasible_setup_does_not_approve_a_bad_trial(self):
        for x, on_grid, failed in ((13.31, False, []), (13.2, True, ['cleanup']),
                                   (13.5, True, ['wall'])):
            d = plan()
            d['setting']['value'] = x
            out = recheck(d)
            self.assertTrue(out['feasible'])
            self.assertEqual(out['reason'], 'trial_outside')
            self.assertEqual(out['trial']['on_grid'], on_grid)
            self.assertEqual(out['trial']['failed'], failed)
        d = single([['x', 1]], maximum=10)
        d['setting']['value'] = 6
        out = recheck(d)
        self.assertEqual(out['trial']['failed'], [])
        self.assertFalse(out['trial']['inside_limits'])
        self.assertEqual(out['status'], 'hold')

    def test_incomplete_or_ambiguous_input(self):
        for spec in (dict(increment=0), dict(zero=1), dict(value=False), dict(error=[1, -1]),
                     dict(error=None), dict(limits=[0]), dict(unknown=1), dict(name=' ')):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                d = single([['x', 1]], maximum=1)
                d['setting'].update(spec)
                recheck(d)
        for d in (single([['x', 1]]), single([['x', 1]], minimum=1, maximum=-1),
                  single([['x', 1]], maximum=None), single([['x', 0]], maximum=1),
                  single([['x', 1]], dict(x=[1, 2]), minimum=1),
                  single([['x', 1]], dict(y=[1, 2]), minimum=1),
                  single([['x', 1], ['y', 1]], minimum=1),
                  single([['x', 1], ['x', -1]], maximum=1),
                  dict(plan(), basis=''), dict(plan(), checks={}), dict(plan(), ranges=[])):
            with self.subTest(d=d), self.assertRaises(ValueError):
                recheck(d)
