"""Collapse intermediate measurements before evaluating limits or allocating a tolerance."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from process_chain import chain


def example():
    return dict(terms=[['face', 1], ['gap', 1], ['after', 1], ['end', -1]],
                definitions=dict(gap=[['total', 1], ['face', -1], ['before', -1]],
                                 after=[['before', 1], ['growth', 1]]),
                ranges=dict(total=[59.88, 60.12], face=[3.95, 4.05], before=[31.82, 31.98],
                            growth=[.07, .11], end=[31.95, 32.05]),
                target=[27.9, 28.28])


class ExpandedChainTests(TestCase):
    def test_shared_before_length_and_face_cancel(self):
        data = example()
        original = deepcopy(data)
        r = chain(data)
        self.assertEqual(r['closed'], ['27.9', '28.28'])
        self.assertTrue(r['feasible'])
        self.assertEqual(r['budget'], '0')
        self.assertEqual(data, original)
        self.assertEqual(chain(data), r)
        detail = r['expansion']
        self.assertEqual(detail['intermediates']['gap']['closed'], ['23.85', '24.35'])
        self.assertEqual(detail['cancelled'], ['face', 'before'])
        self.assertEqual(detail['if_separated'], dict(closed=['27.64', '28.54'],
                                                    for_comparison_only=True, extra_width='0.52'))

    def test_different_sources_with_identical_endpoints(self):
        r = chain(dict(terms=[['a', 1], ['b', -1]],
                       definitions={'a': [['x', 1]], 'b': [['y', 1]]},
                       ranges={'x': [2, 3], 'y': [2, 3]}, target=[0, 0]))
        self.assertFalse(r['feasible'])
        self.assertEqual(r['closed'], ['-1', '1'])
        self.assertEqual(r['expansion']['if_separated']['extra_width'], '0')

    def test_unordered_diamond_and_negative_multiplier(self):
        r = chain(dict(terms=[['difference', -.5]],
                       definitions={'difference': [['a', 1], ['b', -1]],
                                    'b': [['c', 2], ['v', -2]], 'a': [['c', 2], ['v', 1]],
                                    'c': [['u', .5], ['w', 1]]},
                       ranges={'u': [12, 13], 'w': [1, 2], 'v': [-.2, .9]}))
        self.assertEqual(r['coefficients'], dict(u='0', w='0', v='-1.5'))
        self.assertEqual(r['closed'], ['-1.35', '0.3'])
        self.assertEqual(r['expansion']['intermediates']['difference']['closed'], ['-0.6', '2.7'])

    def test_inner_repetition_and_exact_decimal_product(self):
        r = chain(dict(terms=[['b', '0.00000000001']],
                       definitions={'b': [['a', -1], ['a', 2]], 'a': [['x', '0.00000000002']]},
                       ranges={'x': [1, 3]}))
        self.assertEqual(list(map(Fraction, r['closed'])), [Fraction(i, 10**22) for i in (2, 6)])

    def test_solve_leaf_with_increment_and_card(self):
        data = example()
        data['solve'] = 'growth'
        del data['ranges']['growth']
        data['increment'] = .02
        data['reported'] = dict(basis='prior calculation', component=[.08, .10],
                                closed=[27.91, 28.27], meets_target=True)
        r = chain(data)
        self.assertTrue(r['feasible'])
        self.assertEqual(r['permitted'], ['0.07', '0.11'])
        self.assertEqual(r['on_grid'], ['0.08', '0.1'])
        self.assertNotIn('closed', r['expansion']['intermediates']['after'])
        self.assertNotIn('if_separated', r['expansion'])

    def test_incorrect_folded_card_never_becomes_target(self):
        data = example()
        data['reported'] = dict(basis='separate subchains', closed=[27.64, 28.54],
                                meets_target=False)
        r = chain(data)
        self.assertTrue(r['calculated_feasible'])
        self.assertFalse(r['feasible'])
        self.assertFalse(r['reported']['closed_matches'])
        self.assertFalse(r['reported']['decision_matches'])
        self.assertEqual(r['closed'], ['27.9', '28.28'])

    def test_statistics_on_primitives_only(self):
        data = dict(terms=[['delta', 1], ['old', -1]],
                    definitions={'delta': [['old', 1], ['stretch', 1]]},
                    statistics=dict(independent=True, half_width_sigma=3,
                                    variables=dict(old=dict(mean=15, sigma=.2),
                                                   stretch=dict(mean=.12, sigma=.01))))
        r = chain(data)
        self.assertEqual(r['statistics']['variance'], '0.0001')
        self.assertEqual(r['statistics']['interval'], ['0.09', '0.15'])
        self.assertEqual(r['status'], 'estimate_only')
        self.assertNotIn('if_separated', r['expansion'])

    def test_reject_unbound_inputs_collisions_and_cycles(self):
        for definitions in ({}, [], {'gap': []}, {'gap': [['gap', 1]]},
                            {'gap': [['term', 1]], 'term': [['gap', 1]]},
                            {'bad': [['before', 1]]}, {'before': [['end', -1]]},
                            {'gap': [['before', 0]]}, {'gap': [['missing', 1]]}):
            with self.subTest(definitions=definitions), self.assertRaises(ValueError):
                data = example()
                if isinstance(definitions, dict) and definitions:
                    data['definitions'].update(definitions)
                else:
                    data['definitions'] = definitions
                chain(data)

    def test_do_not_solve_for_cancelled_or_derived_dimension(self):
        for key in ('gap', 'face', 'before'):
            data = example()
            data['ranges'].pop(key, None)
            with self.subTest(key=key), self.assertRaises(ValueError):
                chain(dict(data, solve=key))

    def test_zero_result_is_a_valid_identity(self):
        data = dict(terms=[['x', 1], ['d', -1]], ranges={'x': [-10, 10]},
                    definitions={'d': [['x', 1]]})
        self.assertEqual(chain(data)['closed'], ['0', '0'])
        with self.assertRaises(ValueError):
            chain(data, evaluate=lambda *_: (0, 0))

    def test_long_route_and_repeated_use_do_not_recurse(self):
        defs = {'s'+str(i): [['s'+str(i-1), 1], ['extra', 1]] for i in range(1, 1101)}
        data = dict(terms=[['s1100', 1], ['s500', -1]], definitions=defs,
                    ranges={'s0': [2, 4], 'extra': [.01, .02]})
        self.assertEqual(chain(data)['closed'], ['6', '12'])
