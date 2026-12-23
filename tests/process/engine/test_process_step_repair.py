"""Signed ground steps on a rigid plate. Lengths in mm."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_fitting import fit


def plate(sign=-1, **kwargs):
    defaults = dict(method='step_repair', terms=[['gap', 1], ['diff', sign]],
                    link='diff', ranges={'gap': [0, .08]}, target=[.02, .06],
                    positive_face='B', negative_face='A', basis='共用背面，高度同向',
                    removals_mm={'A': [0, .03], 'B': [0, .03]})
    defaults.update(kwargs)
    return defaults


class StepRepairTests(TestCase):
    def test_signed_stock_and_opposite_effects(self):
        for sign in [-1, 1]:
            data = plate(sign, stock=[-.01, .01])
            before = deepcopy(data)
            r = fit(data)
            self.assertEqual(data, before)
            self.assertEqual(r, fit(data))
            self.assertEqual(r['status'], 'review_only')
            self.assertTrue(r['individual_fit'])
            self.assertFalse(r['approved'] or r['applied'] or r['released'])
            self.assertEqual(r['allowed_stock'], ['-0.01', '0.01'])
            self.assertEqual(r['before'], ['-0.01', '0.09'])
            self.assertEqual(r['after'], ['0.02', '0.06'])
            self.assertEqual(r['max_required_removal'], {'A': '0.03', 'B': '0.03'})
            self.assertEqual(r['increases'], 'B' if sign < 0 else 'A')
            self.assertEqual(r['decreases'], 'A' if sign < 0 else 'B')

    def test_a_locked_face_cannot_be_used_for_either_minimum_or_extra_cut(self):
        d = plate(stock=[-.04, -.02], removals_mm={'A': [.0, .06], 'B': [0, 0]})
        r = fit(d)
        self.assertEqual(r['allowed_stock'], ['-0.04', '-0.02'])
        self.assertEqual(r['correction'], ['-0.06', '0'])
        self.assertEqual(r['max_required_removal'], {'A': '0.06', 'B': '0'})
        self.assertTrue(r['feasible'])
        d['stock'][1] = '-0.019999'
        r = fit(d)
        self.assertEqual(r['status'], 'hold')
        self.assertNotIn('after', r)
        self.assertEqual(r['shortfalls'], {'A': '0', 'B': '0.000001'})

    def test_minimum_cuts_are_included_in_both_maxima(self):
        r = fit(plate(stock=[-.01, .01], removals_mm={'A': [.01, .05], 'B': [.02, .04]}))
        self.assertEqual(r['after_minimum'], ['0', '0.1'])
        self.assertEqual(r['max_required_removal'], {'A': '0.05', 'B': '0.04'})
        self.assertEqual(r['after'], r['target'])
        r = fit(plate(1, stock=[-.01, .01], removals_mm={'A': [.01, .049], 'B': [.02, .039]}))
        self.assertEqual(r['shortfalls'], {'A': '0.001', 'B': '0.001'})

    def test_width_only_all_centers_or_no_centers_without_sorting(self):
        for sign in [-1, 1]:
            self.assertEqual(fit(plate(sign, width=.02))['centers'], ['0', '0'])
            r = fit(plate(sign, width=.0201))
            self.assertFalse(r['feasible'])
            self.assertEqual(r['shortfall'], '0.0001')
            self.assertIsNone(r['centers'])
            self.assertNotIn('stock', r)
            d = plate(sign, width=0, removals_mm={'A': [0, 0], 'B': [0, 0]})
            r = fit(d)
            self.assertIsNone(r['allowed_stock'])
            self.assertIsNone(r['centers'])
            self.assertEqual(r['shortfall'], '0.04')
            d['ranges']['gap'] = [.03, .04]
            self.assertEqual(fit(d)['centers'], ['-0.02', '0.01'] if sign < 0 else ['-0.01', '0.02'])
            self.assertEqual(fit(plate(sign, stock=[0, 0], ranges=d['ranges'],
                                       removals_mm=d['removals_mm']))['after'], ['0.03', '0.04'])

    def test_discrete_trial_cuts_independent_of_inverse(self):
        for sign, p, n, step, w in product((-1, 1), (0, 1, 3), (0, 2, 4), range(-3, 4), (0, 1)):
            d = plate(sign, stock=[step, step+w], ranges={'gap': [0, 3]}, target=[1, 3],
                      removals_mm={'A': [0, n], 'B': [0, p]})
            expected = all(any(1 <= g+sign*(s+i-j) <= 3
                               for i in range(n+1) for j in range(p+1))
                           for s in range(step, step+w+1) for g in range(4))
            self.assertEqual(fit(d)['feasible'], expected, d)

    def test_malformed_or_ambiguous_input(self):
        for change in [dict(positive_face='A'), dict(negative_face=' '), dict(basis=None),
                       dict(width=.02), dict(stock=[.02, .01]), dict(stock=[0, False]),
                       dict(removals_mm={'A': [0, 1]}), dict(removals_mm=[]),
                       dict(removals_mm={'A': [-1, 0], 'B': [0, 0]}),
                       dict(removals_mm={'A': [0, 1], 'B': [0, 0], 'C': [0, 0]}),
                       dict(terms=[['gap', 1], ['diff', 2]]), dict(sign=-1)]:
            data = plate(stock=[-.01, .01])
            data.update(change)
            with self.assertRaises(ValueError, msg=str(data)):
                fit(data)
        for d in [plate(), plate(width=-1), plate(width=False)]:
            with self.assertRaises(ValueError):
                fit(d)
