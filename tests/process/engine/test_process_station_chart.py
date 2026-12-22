"""Fictitious axial plans. Interval analysis is separate from production approval."""
from copy import deepcopy
from decimal import Decimal
from random import Random
from unittest import TestCase

from process_allowance import allowance
from process_chain import difference


def blank():
    return dict(kind='axial', units='mm', origin='L', faces=[['L', '-'], ['R', '+']],
                incoming={'R': [13.9, 14.1]},
                setups=[dict(id='rough', datum='L',
                             cuts=[dict(face='R', size_mm=[12.8, 13], allowance_mm=[.5, 2])]),
                        dict(id='flip', datum='R', cuts=[dict(face='L', size_mm=[12.1, 12.2])]),
                        dict(id='finish', datum='L',
                             cuts=[dict(face='R', size_mm=[11.9, 12], allowance_mm=[.1, .4])])],
                checks=[{'from': 'R', 'to': 'L', 'limits_mm': [11.9, 12]}])


def adjust(low=-1, high=1, step=.01):
    return dict(range_mm=[low, high], increment_mm=step)


class AxialChartTests(TestCase):
    def test_signed_link_difference(self):
        a = dict(bar=1, turn=-1, face=1)
        b = dict(bar=1, turn=1, other=-1)
        self.assertEqual(difference(a, b, -1), dict(turn=2, face=-1, other=-1))
        self.assertEqual(a['turn'], -1)

    def test_moving_reference_keeps_prior_stations_and_sign(self):
        p = blank()
        saved = deepcopy(p)
        r = allowance(p)
        self.assertEqual(p, saved)
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['unknown_stock'] or r['approved'] or r['released'])
        moves = [row['cuts'][0]['removal'] for row in r['setups']]
        self.assertEqual([x['limits_mm'] for x in moves],
                         [['0.9', '1.3'], ['0.6', '0.9'], ['0.1', '0.3']])
        self.assertEqual(moves[-1]['terms'], {'x3': 1, 'x4': -1})
        self.assertEqual(r['checks'][0]['terms'], {'x4': 1})
        self.assertIsNone(r['adjustment'])

    def test_shared_shift_cancels_only_inside_setup(self):
        p = blank()
        p['faces'].insert(1, ['M', '+'])
        p['incoming']['M'] = [9, 9.1]
        p['setups'] = [dict(id='plane', datum='L', shift_mm=[-.3, .2], cuts=[
            dict(face='M', size_mm=[7.9, 8.1]), dict(face='R', size_mm=[11.9, 12.1])])]
        p['checks'] = [{'from': 'M', 'to': 'R', 'limits_mm': [3.8, 4.2]},
                       {'from': 'L', 'to': 'R', 'limits_mm': [11.8, 12.2]}]
        r = allowance(p)
        a, b = r['checks']
        token = r['setups'][0]['shift']
        self.assertTrue(a['within'])
        self.assertNotIn(token, a['terms'])
        self.assertEqual(b['limits_mm'], ['11.6', '12.3'])
        self.assertFalse(b['within'])
        self.assertEqual(len(r['issues']), 1)
        self.assertEqual(r['issues'][0]['kind'], 'final')

    def test_equal_shift_bounds_in_different_setups_are_independent(self):
        p = blank()
        for row in p['setups'][:2]:
            row['shift_mm'] = [-.1, .2]
        r = allowance(p)
        removal = r['setups'][1]['cuts'][0]['removal']
        self.assertEqual(removal['limits_mm'], ['0.4', '1.3'])
        self.assertEqual(len(removal['terms']), 4)

    def test_final_fit_can_coexist_with_no_intermediate_stock(self):
        p = blank()
        p['setups'][1]['cuts'][0]['size_mm'] = [11.95, 12.05]
        r = allowance(p)
        self.assertTrue(r['checks'][0]['within'])
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['issues'][0]['limits_mm'], ['-0.05', '0.15'])

    def test_inverse_shift_meets_both_active_constraints(self):
        p = blank()
        cut = p['setups'][1]['cuts'][0]
        cut.update(size_mm=[11.95, 12.05], adjust=adjust(step=.02), allowance_mm=[.55, .95])
        got = allowance(p)
        fix = got['adjustment']
        self.assertTrue(fix['feasible_on_known_links'])
        self.assertEqual(got['status'], 'hold')
        self.assertEqual(fix['on_grid_mm'], ['0.16', '0.2'])
        self.assertEqual(fix['nearest_change_mm'], '0.16')
        self.assertEqual(fix['proposed_limits_mm'], ['12.11', '12.21'])
        self.assertFalse(fix['applied'])
        cut['size_mm'] = fix['proposed_limits_mm']
        self.assertEqual(allowance(p)['status'], 'review_only')

    def test_no_rounding_to_zero_stock_or_repair_of_unrelated_chain(self):
        p = blank()
        p['setups'][1]['cuts'][0].update(size_mm=[12, 12], adjust=adjust())
        p['setups'][2]['cuts'][0].pop('allowance_mm')
        r = allowance(p)
        self.assertEqual(r['issues'][0]['limits_mm'][0], '0')
        self.assertEqual(r['adjustment']['nearest_change_mm'], '0.01')
        p['checks'][0]['limits_mm'] = [11.91, 11.99]
        self.assertFalse(allowance(p)['adjustment']['feasible_on_known_links'])

    def test_undeclared_incoming_is_not_invented(self):
        p = blank()
        del p['incoming']
        cut = p['setups'][0]['cuts'][0]
        cut['adjust'] = adjust()
        r = allowance(p)
        self.assertEqual(r['unknown_stock'], [dict(setup='rough', face='R')])
        self.assertEqual(r['issues'][0]['kind'], 'unknown_stock')
        self.assertFalse(r['adjustment']['feasible_on_known_links'])
        del cut['allowance_mm']
        r = allowance(p)
        self.assertEqual(r['status'], 'review_only')
        self.assertIsNone(r['setups'][0]['cuts'][0]['removal'])
        self.assertTrue(r['unknown_stock'])

    def test_reversed_step_caught_even_if_both_distances_positive(self):
        p = blank()
        p['faces'].insert(1, ['M', '-'])
        p['setups'][0]['cuts'].append(dict(face='M', size_mm=[12.9, 13]))
        r = allowance(p)
        self.assertTrue(any(row['kind'] == 'order' for row in r['issues']))

    def test_preserves_intermediate_instead_of_allowing_self_reference(self):
        for change in ('same', 'duplicate', 'absent', 'grid', 'new_adjust', 'negative'):
            p = blank()
            first = p['setups'][0]
            if change == 'same':
                first['datum'] = 'R'
            if change == 'duplicate':
                first['cuts'] *= 2
            if change == 'absent':
                p.pop('incoming')
                first['datum'] = 'R'
            if change == 'grid':
                first['cuts'][0]['adjust'] = adjust(step=0)
            if change == 'new_adjust':
                for q in p['setups']:
                    q['cuts'][0]['adjust'] = adjust()
            if change == 'negative':
                first['cuts'][0]['allowance_mm'] = [-.5, 1]
            with self.subTest(change=change), self.assertRaises(ValueError):
                allowance(p)

    def test_adjustment_limits_against_explicit_stepped_search(self):
        rng = Random(73)
        for n in range(24):
            p = blank()
            i = n % 3
            cut = p['setups'][i]['cuts'][0]
            base = [Decimal(str(v))+Decimal(rng.randrange(-35, 36))/100 for v in cut['size_mm']]
            base.sort()
            cut.update(size_mm=base, adjust=adjust(-.4, .4, .05))
            fix = allowance(p)['adjustment']
            choices = []
            del cut['adjust']
            for j in range(-8, 9):
                step = Decimal(j)/20
                cut['size_mm'] = [x+step for x in base]
                if not allowance(p)['issues']:
                    choices.append(step)
            self.assertEqual(fix['feasible_on_known_links'], bool(choices))
            if choices:
                self.assertEqual(list(map(Decimal, fix['on_grid_mm'])), [min(choices), max(choices)])
                self.assertEqual(Decimal(fix['nearest_change_mm']), min(choices, key=abs))
