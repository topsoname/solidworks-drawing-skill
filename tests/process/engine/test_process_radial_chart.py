"""Independent extrema, common intermediate stages and reverse placement."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_allowance import allowance
from process_route import _allowance


def chain(stages, surface='outer', **options):
    return dict(kind='radial', units='mm', surface=surface, stages=stages, **options)


def cut(name, offset, stock, **source):
    return dict(name=name, max_offset_mm=offset, stock_mm=stock, **source)


def example():
    return chain([
        dict(name='feed', radius_bounds_mm=[17.1, 17.2]),
        cut('rough', .04, [.7, 1.2], diameter_tolerance_mm=.30),
        cut('semi', .02, [.6, 1], diameter_tolerance_mm=.12),
        cut('final', .015, [.21, .40], ideal_diameter_mm=[30, 30.04])
    ], diameter_step_mm=.05)


class RadialChartTests(TestCase):
    def test_axis_offset_widens_one_side_only_and_intermediate_bands_cancel(self):
        bands = [[17.2, 17.4], [16.1, 16.3], [15.1, 15.16]]
        for surface, seq in [('outer', bands), ('inner', bands[::-1])]:
            result = allowance(chain([
                dict(name='start', ideal_diameter_mm=seq[0]),
                dict(name='mid', max_offset_mm=.08, ideal_diameter_mm=seq[1]),
                dict(name='end', max_offset_mm=.02, ideal_diameter_mm=seq[2])
            ], surface))
            full = result['overall']
            self.assertEqual(full['diameter_difference_mm'], ['2.04', '2.3'])
            self.assertEqual(full['diameter_width_mm'], '0.26')
            self.assertEqual(full['radial_stock_mm'], ['0.92', '1.25'])
            self.assertEqual(full['radial_width_mm'], '0.33')
            self.assertEqual(full['radial_width_parts_mm']['axis_offset'], '0.2')
            self.assertEqual(sum(Fraction(c['diameter_width_mm']) for c in result['cuts']),
                             Fraction('0.66'))
        # The outside of a form envelope is not a specified two-point size.
        result = allowance(chain([dict(name='stock', ideal_diameter_mm=[20, 20.2]),
                                  dict(name='rough', max_offset_mm=.05, radius_bounds_mm=[9, 9.2])]))
        self.assertNotIn('diameter_width_mm', result['overall'])
        self.assertNotIn('diameter_difference_mm', result['cuts'][0])
        self.assertEqual(result['cuts'][0]['radial_width_mm'], '0.4')

    def test_both_neighbours_limit_one_band(self):
        plan = example()
        saved = deepcopy(plan)
        out = allowance(plan)
        self.assertEqual(saved, plan)
        self.assertEqual(out, allowance(plan))
        self.assertEqual(out['status'], 'review_only')
        self.assertFalse(out['applied'] or out['approved'] or out['released'])
        a, b = out['proposals']
        self.assertEqual(a['allowed_lower_mm'], ['32.1', '32.3'])
        self.assertEqual(b['allowed_lower_mm'], ['30.5', '30.65'])
        self.assertEqual(a['suggested_diameter_mm'], ['32.1', '32.4'])
        self.assertEqual(b['suggested_diameter_mm'], ['30.5', '30.62'])
        self.assertEqual([c['radial_stock_mm'] for c in out['cuts']],
                         [['0.86', '1.19'], ['0.72', '0.97'], ['0.215', '0.325']])
        self.assertEqual(out['overall'], dict(max_offset_sum_mm='0.075',
                                              radial_stock_mm=['2.005', '2.275'],
                                              radial_width_mm='0.27',
                                              radial_width_parts_mm=dict(before='0.1', after='0.02',
                                                                         axis_offset='0.15')))
        self.assertNotIn('diameter_difference_mm', out['cuts'][0])
        self.assertEqual(out['cuts'][1]['diameter_width_mm'], '0.42')
        plan.pop('diameter_step_mm')
        for item, answer in zip(plan['stages'][1:3], out['proposals']):
            item.pop('diameter_tolerance_mm')
            item['ideal_diameter_mm'] = answer['suggested_diameter_mm']
        self.assertEqual(allowance(plan)['cuts'], out['cuts'])
        # Two individually feasible endpoints need not work together.
        plan['stages'][1]['ideal_diameter_mm'] = [32.3, 32.6]
        held = allowance(plan)
        self.assertEqual(held['issues'], [dict(kind='excess_stock', after='semi', upper_mm='1.07')])

    def test_incompatible_neighbours_hold_with_known_total(self):
        plan = example()
        plan['stages'][0]['radius_bounds_mm'] = [17.25, 17.35]
        held = allowance(plan)
        self.assertEqual(held['status'], 'hold')
        self.assertEqual(held['issues'][0]['reason'], 'sequence')
        self.assertEqual(held['overall']['radial_stock_mm'], ['2.155', '2.425'])
        self.assertNotIn('proposals', held)
        self.assertEqual(held['cuts'], [])

    def test_bore_off_grid_final_stays_fixed(self):
        plan = chain([
            dict(name='pilot', diameter_tolerance_mm='.08'),
            cut('finished', '.02', ['.1', '.25'], ideal_diameter_mm=['17.003', '17.031'])
        ], 'inner', diameter_step_mm='.01')
        out = allowance(plan)
        item, = out['proposals']
        self.assertEqual(item['allowed_lower_mm'], ['16.58', '16.68'])
        self.assertEqual(item['suggested_diameter_mm'], ['16.68', '16.76'])
        self.assertEqual(out['cuts'][0]['radial_stock_mm'], ['0.1015', '0.1955'])
        self.assertEqual(out['stages'][-1]['ideal_diameter_mm'], ['17.003', '17.031'])

    def test_rounding_only_applies_to_free_lower_diameters(self):
        p = chain([dict(name='a', diameter_tolerance_mm=0),
                   cut('b', 0, [.11, .11], diameter_tolerance_mm=0),
                   cut('c', 0, [.2, .5], ideal_diameter_mm=[5, 5])], diameter_step_mm=.1)
        out = allowance(p)
        self.assertEqual(out['issues'][0]['reason'], 'cut')
        self.assertNotIn('overall', out)
        self.assertNotIn('proposals', out)
        p['diameter_step_mm'] = .01
        a, b = allowance(p)['proposals']
        self.assertEqual(a['allowed_lower_mm'], ['5.62', '6.22'])
        self.assertEqual(b['allowed_lower_mm'], ['5.4', '6'])

    def test_infeasible_if_only_zero_or_negative_bores(self):
        plan = chain([dict(name='pilot', diameter_tolerance_mm=.1),
                      cut('a', 0, [.7, .9], ideal_diameter_mm=[1.5, 1.6])],
                     'inner', diameter_step_mm=.01)
        self.assertEqual(allowance(plan)['status'], 'hold')

    def test_full_radius_bounds_instead_of_opposed_contact_size(self):
        plan = chain([dict(name='in', radius_bounds_mm=[11.96, 12.04]),
                      dict(name='out', max_offset_mm=.005, ideal_diameter_mm=[23.9, 23.93])])
        out = allowance(plan)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(out['issues'][0]['kind'], 'no_positive_stock')
        self.assertEqual(out['cuts'][0]['radial_stock_mm'], ['-0.01', '0.095'])
        self.assertEqual(out['stages'][0], dict(name='in', radius_bounds_mm=['11.96', '12.04']))

    def test_both_limits_checked_against_independent_sizes(self):
        plan = chain([dict(name='p', ideal_diameter_mm=[6, 6.2]),
                      cut('q', .02, [.44, .6], ideal_diameter_mm=[7, 7.3])], 'inner')
        out = allowance(plan)
        self.assertEqual(out['cuts'][0]['radial_stock_mm'], ['0.38', '0.67'])
        self.assertEqual([x['kind'] for x in out['issues']], ['insufficient_stock', 'excess_stock'])
        plan['stages'][1]['stock_mm'] = [.38, .67]
        self.assertEqual(allowance(plan)['status'], 'review_only')
        plan['stages'][1].update(stock_mm=[.37, .8], max_offset_mm=.4)
        self.assertEqual(allowance(plan)['issues'][0]['lower_mm'], '0')

    def test_route_and_chart_match_all_extreme_combinations(self):
        for direction, shift in product(['outer', 'inner'], [0, .02, .07]):
            inside = direction == 'inner'
            a, b = [1005, 1031], [1160, 1202]
            if not inside:
                a, b = b, a
            first, last = [[t/100 for t in ends] for ends in (a, b)]
            plan = chain([dict(name='a', ideal_diameter_mm=first),
                          dict(name='b', ideal_diameter_mm=last, max_offset_mm=shift)], direction)
            out = allowance(plan)['overall']['radial_stock_mm']
            values = [Fraction(abs(x-y), 200)+s*Fraction(str(shift))
                      for x, y, s in product(a, b, [-1, 1])]
            self.assertEqual(list(map(Fraction, out)), [min(values), max(values)])
            self.assertEqual(out, _allowance(first, last, dict(max_offset=shift), inside)['radial_stock'])

    def test_all_positions_by_independent_enumeration(self):
        for side, grid, gap in product(('inner', 'outer'), (3, 5, 7), (14, 22, 27, 34)):
            fixed = [(200, 202), (200+gap, 204+gap)]
            if side == 'outer':
                fixed.reverse()
            a, b = fixed
            p = chain([dict(name='a', ideal_diameter_mm=list(a)),
                       cut('b', 1, [1, 8], diameter_tolerance_mm=2),
                       cut('c', 0, [1, 7], diameter_tolerance_mm=1),
                       cut('d', 1, [1, 8], ideal_diameter_mm=list(b))], side,
                      diameter_step_mm=grid)
            possible = []
            for x, y in product(range(grid, 240, grid), repeat=2):
                if not min(a[0], b[0]) < x < max(a[0], b[0]):
                    continue
                stages = [a, (x, x+2), (y, y+1), b]
                for i, (prev, curr) in enumerate(zip(stages, stages[1:])):
                    sign = 1 if side == 'inner' else -1
                    e = 0 if i == 1 else 1
                    values = [(v-u)*sign+2*s for u, v, s in product(prev, curr, [-e, e])]
                    if min(values) < 2 or max(values) > (14 if i == 1 else 16):
                        break
                else:
                    possible.append((x, y))
            out = allowance(p)
            self.assertEqual(out['status'] == 'review_only', bool(possible))
            if possible:
                selected = []
                for values, row in zip(zip(*possible), out['proposals']):
                    self.assertEqual(list(map(int, row['allowed_lower_mm'])), [min(values), max(values)])
                    selected.append(int(row['suggested_diameter_mm'][0]))
                self.assertIn(tuple(selected), possible)

    def test_wrong_or_incomplete_sources_are_refused(self):
        for patch in [dict(units='in'), dict(kind='bad'), dict(surface='OD'),
                      dict(diameter_step_mm=False), dict(diameter_step_mm=-1), dict(stages=[])]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(dict(example(), **patch))
        for i, patch in [(0, {'max_offset_mm': 0}), (0, {'two_point_mm': 34.4}),
                         (0, {'radius_bounds_mm': [17, 0]}), (1, {'diameter_tolerance_mm': -1}),
                         (1, {'stock_mm': [0, 1]}), (1, {'stock_mm': [1, .5]}),
                         (2, {'name': 'feed'}), (2, {'max_offset_mm': -.1}),
                         (3, {'diameter_tolerance_mm': .2})]:
            plan = example()
            plan['stages'][i].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(plan)
        for i, key in [(1, 'stock_mm'), (0, 'radius_bounds_mm'), (3, 'max_offset_mm')]:
            p = example()
            del p['stages'][i][key]
            with self.assertRaises(ValueError):
                allowance(p)
        p = example()
        del p['diameter_step_mm']
        with self.assertRaises(ValueError):
            allowance(p)
        with self.assertRaises(ValueError):
            allowance(example(), {})
