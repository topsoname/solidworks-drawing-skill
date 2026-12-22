"""Exercise directed station displacements without starting CAD or changing a card."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from random import Random
from unittest import TestCase

from process_allowance import allowance
from process_chain import fmt


def item(setup, face, low=-.3, high=.3, **extra):
    return dict(setup=setup, face=face, range_mm=[low, high], **extra)


def plan():
    return dict(kind='axial', units='mm', origin='L', faces=[['L', '-'], ['R', '+']],
                incoming={'R': [14.1, 14.2]}, setups=[
                    dict(id='T', datum='L', cuts=[
                        dict(face='R', size_mm=[13, 13.05], minimum_removal_mm=.9)]),
                    dict(id='F', datum='R', cuts=[
                        dict(face='L', size_mm=[12.5, 12.55], allowance_mm=[.45, .55])]),
                    dict(id='G', datum='L', cuts=[
                        dict(face='R', size_mm=[12, 12.05], minimum_removal_mm=.35)])],
                checks=[{'from': 'L', 'to': 'R', 'limits_mm': [12, 12.05]}],
                joint_adjustment=dict(basis='test', increment_mm=.05,
                                      items=[item('T', 'R'), item('F', 'L', -.15, .2)]))


def joint(p):
    return allowance(p)['joint_adjustment']


class JointStationTests(TestCase):
    def test_marginal_extremes_are_not_independent_choices(self):
        p = plan()
        saved = deepcopy(p)
        out = allowance(p)
        self.assertEqual(saved, p)
        self.assertEqual(out['status'], 'review_only')
        fix = out['joint_adjustment']
        a, b = fix['choices']
        self.assertEqual(a['marginal_change_mm'], ['-0.1', '0.15'])
        self.assertEqual(b['marginal_change_mm'], a['marginal_change_mm'])
        self.assertEqual(b['conditional_change_mm'], ['0', '0'])
        self.assertEqual([a['change_mm'], b['change_mm']], ['0', '0'])
        self.assertFalse(fix['applied'] or out['approved'] or out['released'])

    def test_report_and_hold_survive_a_successful_joint_trial(self):
        p = plan()
        p['joint_adjustment']['increment_mm'] = .01
        p['setups'][1]['cuts'][0]['allowance_mm'] = [.47, .57]
        p['setups'][2]['cuts'][0]['minimum_removal_mm'] = .48
        out = allowance(p)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(len(out['issues']), 2)
        fix = out['joint_adjustment']
        self.assertEqual([r['change_mm'] for r in fix['choices']], ['0.05', '0.03'])
        self.assertEqual([x['limits_mm'] for x in fix['rechecked']],
                         [['1', '1.15'], ['0.47', '0.57'], ['0.48', '0.58'], ['12', '12.05']])
        for row, candidate in zip(p['setups'], fix['choices']):
            row['cuts'][0]['size_mm'] = candidate['proposed_limits_mm']
        del p['joint_adjustment']
        self.assertEqual(allowance(p)['status'], 'review_only')

    def test_user_priority_changes_the_trial_but_not_marginal_ranges(self):
        p = plan()
        p['setups'][1]['cuts'][0]['allowance_mm'] = [.5, .6]
        a = joint(p)['choices']
        p['joint_adjustment']['items'].reverse()
        b = joint(p)['choices']
        self.assertEqual([v['change_mm'] for v in a], ['0', '-0.05'])
        self.assertEqual([v['change_mm'] for v in b], ['0', '0.05'])
        self.assertEqual(a[1]['marginal_change_mm'], b[0]['marginal_change_mm'])

    def test_grid_miss_does_not_offer_a_rounded_solution(self):
        p = plan()
        p['setups'][1]['cuts'][0]['allowance_mm'] = [.47, .57]
        fix = joint(p)
        self.assertEqual(fix['reason'], 'no_common_change')
        self.assertEqual(fix['conflict']['label'], 'F L')
        self.assertNotIn('choices', fix)
        p['joint_adjustment']['items'][0]['range_mm'] = [.01, .04]
        self.assertEqual(joint(p)['reason'], 'empty_grid')

    def test_block_unrelated_failure_and_missing_required_stock(self):
        p = plan()
        p['checks'][0]['limits_mm'] = [12, 12.0499]
        out = joint(p)
        self.assertEqual(out['reason'], 'fixed_violation')
        self.assertEqual(out['conflict']['kind'], 'final')
        del p['incoming']
        self.assertEqual(joint(p)['reason'], 'unknown_stock')

    def test_no_zero_stock_even_with_a_zero_required_limit(self):
        p = plan()
        a = p['setups'][0]['cuts'][0]
        del a['minimum_removal_mm']
        a['allowance_mm'] = [0, 4]
        p['incoming']['R'] = [13.05, 13.15]
        self.assertEqual(joint(p)['choices'][0]['change_mm'], '-0.05')

    def test_local_start_and_multiple_pass_names_preserve_previous_version(self):
        p = plan()
        p['faces'].insert(1, ['S', '+'])
        p['setups'][0]['shift_mm'] = [-.01, .01]
        p['setups'][0]['cuts'].extend([
            dict(face='S', pass_id='1', stock_face='R', size_mm=[8.9, 9]),
            dict(face='S', pass_id='2', size_mm=[8.4, 8.5], minimum_removal_mm=.4)])
        p['joint_adjustment']['items'] = [item('T', 'S', pass_id='1'), item('T', 'S', pass_id='2')]
        p['setups'][1]['cuts'][0]['allowance_mm'] = [.4, .6]
        a, b = joint(p)['choices']
        self.assertEqual([a['pass_id'], b['pass_id']], ['1', '2'])
        self.assertEqual(b['conditional_change_mm'], ['-0.3', '0'])
        p['joint_adjustment']['items'][1].pop('pass_id')
        with self.assertRaises(ValueError):
            allowance(p)

    def test_shared_shift_and_nested_cut_use_the_current_reference(self):
        p = plan()
        p['faces'].insert(1, ['S', '-'])
        p['incoming']['S'] = [6, 6.1]
        p['setups'][1]['shift_mm'] = [-.02, .02]
        p['setups'][1]['cuts'][0]['allowance_mm'] = [.43, .57]
        p['setups'][1]['cuts'].append({'face': 'S', 'from': 'L', 'size_mm': [6.5, 6.6]})
        p['checks'].append({'from': 'L', 'to': 'S', 'limits_mm': [6.54, 6.64]})
        p['joint_adjustment']['items'].insert(1, item('F', 'S'))
        self.assertFalse(joint(p)['feasible_on_known_links'])
        p['joint_adjustment']['increment_mm'] = .01
        fix = joint(p)
        self.assertEqual(fix['choices'][1]['change_mm'], '0.04')
        self.assertEqual(fix['rechecked'][-1]['limits_mm'], ['6.54', '6.64'])

    def test_ambiguous_or_unconfirmed_inputs_are_rejected(self):
        for mode in ('single', 'empty', 'duplicate', 'alien', 'negative', 'mix', 'range', 'basis'):
            p = plan()
            spec = p['joint_adjustment']
            rows = spec['items']
            if mode == 'single':
                rows.pop()
            elif mode == 'empty':
                rows.clear()
            elif mode == 'duplicate':
                rows.append(rows[0])
            elif mode == 'alien':
                rows[1]['face'] = 'R'
            elif mode == 'negative':
                spec['increment_mm'] = -.01
            elif mode == 'mix':
                p['setups'][0]['cuts'][0]['adjust'] = dict(increment_mm=.05, range_mm=[-.1, .1])
            elif mode == 'range':
                rows[1]['range_mm'] = [.1, -.1]
            else:
                del spec['basis']
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                joint(p)

    def test_three_shifted_links_against_full_integer_enumeration(self):
        rng = Random(472)
        for _ in range(16):
            a, b, c = [rng.randrange(-3, 4) for _ in range(3)]
            p = plan()
            p['joint_adjustment']['items'] = [item(s, f, -.1, .1) for s, f in zip('TFG', 'RLR')]
            rng.shuffle(p['joint_adjustment']['items'])
            for row, diff in zip(p['setups'], [a, b, c]):
                cut = row['cuts'][0]
                cut['size_mm'] = [fmt(Fraction(str(x))+Fraction(diff, 20)) for x in cut['size_mm']]
            fix = joint(p)
            names = [i['setup'] for i in p['joint_adjustment']['items']]
            ok = []
            for x, y, z in product(range(-2, 3), repeat=3):
                if a+x <= 3 and a+x == b+y and b+y >= -2 and c+z == 0:
                    shifts = dict(T=x, F=y, G=z)
                    ok.append(tuple(shifts[k] for k in names))
            self.assertEqual(fix['feasible_on_known_links'], bool(ok))
            if ok:
                for j, row in enumerate(fix['choices']):
                    possible = [v[j] for v in ok]
                    self.assertEqual([Fraction(x)*20 for x in row['conditional_change_mm']],
                                     [min(possible), max(possible)])
                    chosen = Fraction(row['change_mm'])*20
                    self.assertEqual(abs(chosen), min(map(abs, possible)))
                    ok = [v for v in ok if v[j] == chosen]
                self.assertEqual(len(ok), 1)
