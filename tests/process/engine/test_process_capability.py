"""Chart limits for a subgroup and engineering limits for a dimension stay separate."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from process_chain import chain
from process_route import review
from .test_process_turning import profile


def options(**kw):
    return dict(dict(stable=True, normal=True, independent_samples=True), **kw)


def specimen(mean='14.04'):
    return dict(terms=[['x', 1]], ranges={'x': [13.84, 14.16]}, target=[13.88, 14.12],
                statistics=dict(variables={'x': dict(mean=mean, sigma='.02')},
                                half_width_sigma=2, independent=True,
                                capability=options(subgroup_size=4)))


def estimate(doc):
    return chain(doc)['statistics']['capability']


class Capability(TestCase):
    def test_high_capability_does_not_change_worst_case(self):
        doc = specimen()
        initial = deepcopy(doc)
        result = chain(doc)
        self.assertEqual(doc, initial)
        self.assertFalse(result['feasible'])
        self.assertEqual(result['closed'], ['13.84', '14.16'])
        self.assertEqual(result['statistics']['interval'], ['14', '14.08'])
        value = estimate(doc)
        self.assertEqual(value['specification'], ['13.88', '14.12'])
        self.assertEqual(value['cp'], ['2', '2'])
        self.assertEqual(value['cpk'], ['4/3', '4/3'])
        self.assertEqual(value['cpu'], value['cpk'])
        self.assertEqual(value['nearer'], 'upper')
        self.assertEqual(value['xbar'], dict(subgroup_size=4, center='14.04',
                                             lcl=['14.01', '14.01'], ucl=['14.07', '14.07']))
        doc['statistics']['half_width_sigma'] = 5
        self.assertEqual(estimate(doc), value)
        del doc['statistics']['capability']
        self.assertNotIn('capability', chain(doc)['statistics'])

    def test_same_index_can_mask_a_reversal_of_drift(self):
        a, b = map(estimate, (specimen('13.96'), specimen()))
        self.assertEqual(a['cpk'], b['cpk'])
        self.assertEqual(a['cpl'], b['cpu'])
        self.assertEqual([a['mean_offset'], b['mean_offset']], ['-0.04', '0.04'])
        self.assertEqual([a['nearer'], b['nearer']], ['lower', 'upper'])
        self.assertEqual(estimate(specimen(14))['nearer'], 'both')
        self.assertEqual(estimate(specimen('14.12'))['cpk'], ['0', '0'])
        self.assertEqual(estimate(specimen('14.15'))['cpk'], ['-0.5', '-0.5'])

    def test_do_not_infer_process_stability_from_design_limits(self):
        for key in options():
            doc = specimen()
            doc['statistics']['capability'][key] = False
            self.assertEqual(estimate(doc), dict(status='not_applicable', unmet=[key]))
            doc['statistics']['capability'][key] = 1
            with self.assertRaises(ValueError):
                estimate(doc)
        doc = specimen()
        doc['statistics']['variables']['x']['sigma'] = 0
        self.assertEqual(estimate(doc)['unmet'], ['positive_variance'])
        for size in (True, -10, 0, 1, None, 3.5, '4'):
            doc = specimen()
            doc['statistics']['capability']['subgroup_size'] = size
            with self.assertRaises(ValueError):
                estimate(doc)
        doc = specimen()
        for limits in (None, [14, 14], [15, 13]):
            with self.assertRaises(ValueError):
                estimate(dict(doc, target=limits))
        del doc['target']
        with self.assertRaises(ValueError):
            estimate(doc)

    def test_irrational_sigma_preserves_negative_limits_and_correlation(self):
        doc = dict(terms=[['a', 1], ['b', -1]], target=[-1, 1],
                   ranges={'a': [-3, 5], 'b': [-3, 3]},
                   statistics=dict(variables=dict(a=dict(mean=2, sigma=1), b=dict(mean=0, sigma=1)),
                                   half_width_sigma=3, correlations=[['a', 'b', 0]],
                                   capability=options(subgroup_size=3)))
        values = estimate(doc)
        p, q = map(Fraction, values['cpk'])
        self.assertTrue(p < q < 0 and p*p > Fraction(1, 18) > q*q)
        for name, sign in [('lcl', -1), ('ucl', 1)]:
            x, y = map(Fraction, values['xbar'][name])
            self.assertTrue(x < y and sign*((x-2)**2-6) < 0 < sign*((y-2)**2-6))
        doc['statistics']['correlations'][0][2] = 1
        self.assertEqual(estimate(doc)['status'], 'not_applicable')

    def test_shoulder_interval_uses_its_own_specification(self):
        doc = profile()
        distance = doc['operations'][0]['distances'][0]
        distance['statistics'] = dict(variables={'1.1': dict(mean=14, sigma=.003),
                                                '1.2': dict(mean=33, sigma=.004)},
                                      independent=True, half_width_sigma=3, capability=options())
        out = review(doc)
        self.assertEqual(out['status'], 'review_only', out.get('reason'))
        item = out['operations'][0]['distances'][0]['statistics']['capability']
        self.assertEqual(item['specification'], ['18.92', '19.08'])
        self.assertEqual(item['cpk'], ['16/3', '16/3'])
        self.assertNotIn('xbar', item)
        del distance['target']
        self.assertEqual(review(doc)['status'], 'hold')
