"""Cross-check normal span limits without relying on rounded work dimensions."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from unittest import TestCase

from process_fitting import fit


def job(**kw):
    d = dict(method='die_span', operation='blank', basis='模拟轮廓',
             work=[23.8, 24], endpoints='diameter', wear_fraction=.6,
             master_tolerance=.015, manufacture='independent',
             clearance={'two_sides': [.08, .12]}, max_offset=.002)
    return {**d, **kw}


class DieSpanTests(TestCase):
    def test_blank(self):
        d = job(mate_tolerance=.017)
        saved = deepcopy(d)
        r = fit(d)
        self.assertEqual(d, saved)
        self.assertEqual((r['master'], r['mate']), ('die', 'punch'))
        self.assertEqual(r['master_limits'], ['23.88', '23.895'])
        self.assertEqual(r['wear_to_work_limit'], '0.0525')
        self.assertEqual(r['permitted_mate'], ['23.779', '23.796'])
        self.assertEqual(r['mate_limits'], r['permitted_mate'])
        self.assertEqual(r['actual_per_side'], ['0.04', '0.06'])
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['released'])
        self.assertEqual(r, fit(dict(d, clearance={'per_side': [.04, .06]})))
        d['mate_tolerance'] = '0.017000000000000001'
        r = fit(d)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['actual_per_side'][1], '0.0600000000000000005')

    def test_pierce_and_feature_of_same_nominal_on_blank(self):
        opening = fit(job(operation='pierce', mate_tolerance=.017))
        slot = fit(job(endpoints=['+', '-'], mate_tolerance=.017))
        tongue = fit(job(endpoints=['-', '+'], mate_tolerance=.017))
        self.assertEqual(opening['master'], 'punch')
        self.assertEqual(slot['master'], 'die')
        self.assertEqual(opening['master_limits'], ['23.905', '23.92'])
        self.assertEqual(slot['master_limits'], opening['master_limits'])
        self.assertEqual(slot['mate_limits'], ['24.004', '24.021'])
        self.assertEqual(slot['actual_per_side'], ['0.04', '0.06'])
        self.assertEqual(slot['change'], 'shrink')
        self.assertEqual(tongue['change'], 'grow')
        self.assertNotEqual(slot['master_limits'], tongue['master_limits'])

    def test_one_edge_drives_the_distance(self):
        for ends in [['-', 'center'], ['center', '+']]:
            r = fit(job(endpoints=ends))
            self.assertEqual(r['wear_coefficient'], 1)
            self.assertEqual(r['wear_to_work_limit'], '0.105')
            self.assertEqual(r['permitted_mate'], ['23.837', '23.838'])
            self.assertFalse(r['gap_checked'])
        r = fit(job(endpoints=['center', '-'], mate_tolerance=.001))
        self.assertEqual(r['wear_coefficient'], -1)
        self.assertEqual(r['mate_limits'], ['23.962', '23.963'])
        self.assertEqual(r['actual_per_side'], ['0.04', '0.06'])

    def test_equal_shift_does_not_prove_clearance(self):
        for end in ['center', '+', '-']:
            d = dict(method='die_span', operation='blank', basis='模拟尺寸链',
                     work=[23.8, 24], endpoints=[end, end], master_tolerance=.015)
            r = fit(d)
            self.assertEqual(r['master_limits'], ['23.8925', '23.9075'])
            self.assertTrue(r['position_only'])
            self.assertFalse(r['gap_checked'])
            self.assertNotIn('mate_limits', r)
            self.assertEqual(fit(dict(d, master_tolerance=.201))['status'], 'hold')
            with self.assertRaises(ValueError):
                fit(job(endpoints=[end, end]))

    def test_uncertainty_can_preclude_matching(self):
        d = job(manufacture='matched', master_tolerance=.08, mate_tolerance=.028)
        self.assertEqual(fit(d)['status'], 'hold')
        r = fit(dict(d, master_reading=[23.95, 23.954]))
        self.assertTrue(r['feasible'])
        self.assertEqual(r['master_limits'], ['23.88', '23.96'])
        self.assertEqual(r['mate_limits'], ['23.838', '23.866'])
        self.assertEqual(r['actual_per_side'], ['0.04', '0.06'])
        self.assertEqual(r['wear_to_work_limit'], '0.023')
        for limits in [[23.95, 23.955], [23.957, 23.961], [23.879, 23.88]]:
            self.assertEqual(fit(dict(d, master_reading=limits))['status'], 'hold')
        independent = fit(dict(d, manufacture='independent'))
        self.assertEqual(independent['mate_width_available'], '-0.048')
        self.assertIsNone(independent['permitted_mate'])
        self.assertFalse(independent['feasible'])

    def test_narrow_mate_band_can_still_be_misplaced(self):
        for limits, issue in [([23.798, 23.799], '最小'), ([23.76, 23.765], '最大')]:
            r = fit(job(mate_limits=limits))
            self.assertFalse(r['feasible'])
            self.assertIn(issue, r['reason'])
        self.assertEqual(fit(job(mate_limits=[23.78, 23.79]))['status'], 'review_only')
        self.assertFalse(fit(job(wear_fraction=.05))['feasible'])
        self.assertFalse(fit(job(work=[.04, .05], master_tolerance=.001, mate_tolerance=0))['feasible'])
        self.assertFalse(fit(job(max_offset=.011, master_tolerance=0))['feasible'])

    def test_every_end_combination_against_all_corners(self):
        for op, left, right, offset, width in product(
                ['blank', 'pierce'], [-1, 0, 1], [-1, 0, 1], ['0', '.003', '.01'], ['0', '.01', '.03']):
            k = right-left
            if k == 0:
                continue
            ends = [['center', '+', '-'][i] for i in (left, right)]
            d = job(operation=op, endpoints=ends, max_offset=offset, master_tolerance=width)
            r = fit(d)
            available = F(r['mate_width_available'])
            self.assertEqual(r['feasible'], available >= 0)
            if available < 0:
                self.assertFalse(fit(dict(d, mate_tolerance=0))['feasible'])
                continue
            band = r['permitted_mate']
            spread = [F(u)/k-F(v)/k+e*F(offset)
                      for u, v, e in product(r['master_limits'], band, [1, -1])]
            self.assertEqual((min(spread), max(spread)), (F('.04'), F('.06')))
            self.assertTrue(fit(dict(d, mate_limits=band))['feasible'])
            for i, direction in enumerate([-1, 1]):
                widened = list(band)
                widened[i] = (int(F(widened[i])*1000000)+direction)/1000000
                self.assertFalse(fit(dict(d, mate_limits=widened))['feasible'])

    def test_ambiguous_inputs_are_rejected(self):
        for changes in [dict(clearance={}), dict(clearance={'two_sides': [0, .2]}),
                        dict(clearance={'two_sides': [.03, .04], 'per_side': [.015, .02]}),
                        dict(endpoints=['+', 1]), dict(endpoints=['/', '+']),
                        dict(endpoints='outside'), dict(wear_fraction=1.1), dict(wear_fraction=-.01),
                        dict(max_offset=-.01), dict(operation='trim'), dict(basis=''),
                        dict(master_tolerance=-1), dict(master_reading=[23.88, 23.89]),
                        dict(mate_limits=[23.79, 23.8], mate_tolerance=0),
                        dict(mate_tolerance=-.001), dict(manufacture='unknown')]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                fit(job(**changes))
        for name in job():
            with self.subTest(name=name), self.assertRaises(ValueError):
                fit({k: v for k, v in job().items() if k != name})
