"""Local keyseat measurements on the same axial land, before and after grinding."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_allowance import allowance


def reading(measure, limits):
    return dict(measure=measure, limits_mm=limits)


def example(inside=False):
    if inside:
        a, b, d = [0, .02], [0, .08], 24.4
        mode, before, after = 'across_bore', [27.2, 27.4], [27.4, 27.6]
    else:
        a, b, d = [0, .08], [0, .02], 24
        mode, before, after = 'across_shaft', [21.2, 21.4], [21, 21.2]
    first = dict(name='turn', deviations_mm=a)
    last = dict(name='grind', nominal_mm=d, diameter_allowance_mm=.4,
                deviations_mm=b, max_offset_mm=.01)
    slot = dict(feature='K', section='middle of journal', floor_preserved=True, cut_after='turn',
                width_mm=[5.98, 6], control=reading(mode, before), target=reading(mode, after))
    return dict(kind='diameter_schedule', units='mm', surface='inner' if inside else 'outer',
                basis='test', stages=[first, last], keyseat=slot)


class TransferTests(TestCase):
    def test_positive_stock_is_not_a_guarantee_of_an_unchanged_floor_dimension(self):
        for inside, result, limits in [
            (False, ['20.95', '21.22'], ['21.25', '21.38']),
            (True, ['27.38', '27.65'], ['27.22', '27.35']),
        ]:
            d = example(inside)
            untouched = deepcopy(d)
            out = allowance(d)
            self.assertEqual(d, untouched)
            self.assertEqual(out['issues'], [dict(kind='keyseat_outside_target', feature='K',
                                                  stage='grind', cut_after='turn')])
            self.assertEqual(out['status'], 'hold')
            self.assertEqual(out['cuts'][0]['radial_stock_mm'], ['0.18', '0.25'])
            q = out['keyseat']
            self.assertEqual(q['width_balance_mm'], '-0.07')
            self.assertEqual(q['dimensional_window_mm'], limits)
            self.assertEqual(q['result_mm'], result)
            self.assertFalse(q['comparison']['feasible'])
            self.assertFalse(out['applied'] or out['approved'] or out['released'])
            d['keyseat']['control']['limits_mm'] = limits
            new = allowance(d)
            self.assertEqual(new['status'], 'review_only')
            self.assertEqual(new['keyseat']['result_mm'], q['target_mm'])

    def test_both_tangents_against_direct_coordinates(self):
        for inside in (True, False):
            span = 'across_bore' if inside else 'across_shaft'
            for given, target in product(['depth', span], repeat=2):
                d = example(inside)
                key = d['keyseat']
                if given == 'depth':
                    key['control'] = reading(given, [3.1, 3.2])
                key['target'] = reading(target, [2.4, 3.8] if target == 'depth'
                                         else ([26.8, 28] if inside else [20.4, 21.8]))
                out = allowance(d)
                self.assertEqual(out['issues'], [])
                r0, r1 = [[Fraction(x)/2 for x in stage['limits_mm']] for stage in out['stages']]
                raw = [Fraction(x) for x in out['keyseat']['specified_mm']]
                samples = []
                for x, y, m, e in product(r0, r1, raw, [Fraction(-1, 100), Fraction(1, 100)]):
                    floor = (x+m if inside else x-m) if given == 'depth' else m-x
                    relative = floor-e
                    samples.append(abs(relative-y) if target == 'depth' else y+relative)
                self.assertEqual(list(map(Fraction, out['keyseat']['result_mm'])),
                                 [min(samples), max(samples)])

    def test_transfer_cancels_intermediate_diameter_and_ignores_earlier_setup_motion(self):
        d = example()
        d['stages'].insert(0, dict(name='stock', deviations_mm=[0, .2]))
        d['stages'][1].update(diameter_allowance_mm=2, max_offset_mm=.3)
        d['stages'].insert(2, dict(name='first', deviations_mm=[0, .04],
                                   max_offset_mm=.02, diameter_allowance_mm=.2))
        d['stages'][-1]['diameter_allowance_mm'] = .2
        q = allowance(d)['keyseat']
        self.assertEqual(q['max_offset_sum_mm'], '0.03')
        self.assertEqual(q['result_mm'], ['20.93', '21.24'])
        d['stages'][2]['deviations_mm'] = [-.05, .08]
        self.assertEqual(q, allowance(d)['keyseat'])
        del d['stages'][2]['deviations_mm']
        d['stages'][2]['unknown_limits'] = True
        out = allowance(d)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(out['keyseat']['missing_limits'], ['first'])
        self.assertNotIn('dimensional_window_mm', out['keyseat'])

    def test_empty_or_single_point_budget_and_opposite_reference(self):
        d = example()
        d['keyseat']['target']['limits_mm'] = [21, 21.06999]
        out = allowance(d)
        self.assertEqual(out['issues'][0]['kind'], 'keyseat_window_empty')
        self.assertIsNone(out['keyseat']['dimensional_window_mm'])
        d['keyseat']['target']['limits_mm'] = [21, 21.07]
        self.assertEqual(allowance(d)['keyseat']['dimensional_window_mm'], ['21.25', '21.25'])
        d['keyseat']['target'] = reading('depth', [2.8, 3.1])
        slot = allowance(d)['keyseat']
        self.assertEqual(slot['control_factor'], -1)
        self.assertEqual(slot['result_mm'], ['2.79', '3.06'])
        self.assertEqual(slot['dimensional_window_mm'], ['21.16', '21.39'])
        self.assertEqual(slot['comparison']['lower_margin'], '-0.01')
        self.assertEqual(slot['width_balance_mm'], '0.03')

    def test_no_slot_adjustment_if_cylinder_or_walls_cannot_be_preserved(self):
        d = example()
        d['stages'][0]['selected_nominal_mm'] = 23
        out = allowance(d)
        self.assertEqual(out['keyseat']['unconfirmed_cut'], ['grind'])
        self.assertNotIn('result_mm', out['keyseat'])
        for inside, limits, reason in [(False, [23.85, 23.92], 'shaft_slot_intersection'),
                                       (True, [24.16, 24.18], 'bore_slot_intersection')]:
            d = example(inside)
            d['keyseat']['control']['limits_mm'] = limits
            out = allowance(d)
            self.assertEqual(out['issues'][0]['kind'], reason)
            self.assertEqual(out['keyseat']['wall_check_failed'], 'grind')
            self.assertNotIn('dimensional_window_mm', out['keyseat'])
        d = example()
        d['keyseat']['width_mm'] = [.02, .02]
        self.assertEqual(allowance(d)['issues'][0]['kind'], 'axis_outside_slot')

    def test_declared_feature_and_section_are_required(self):
        for patch in (dict(feature=''), dict(section=' '), dict(floor_preserved=1),
                      dict(floor_preserved=False), dict(cut_after='grind'), dict(cut_after='unknown'),
                      dict(width_mm=[-1, 0]), dict(control=reading('across_bore', [32, 33])),
                      dict(target=reading('depth', [4, 3])), dict(target=reading('height', [4, 5])),
                      dict(slot_length=7)):
            d = example()
            d['keyseat'].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(d)
