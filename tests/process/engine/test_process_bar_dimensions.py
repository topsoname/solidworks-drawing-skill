"""A valid span or a matching number alone cannot establish a drawing datum."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck
from .test_process_chamfer import sample
from .test_process_groove import route
from .test_process_turning import profile


def cut(a, b, lo, hi):
    return {'from': a, 'to': b, 'role': 'control', 'limits_mm': [lo, hi]}


def ref(a, b, value):
    return {'from': a, 'to': b, 'role': 'reference', 'value_mm': value}


def data(*items, op='T', plan=None):
    return dict(method='bar_dimensions', basis='mock', operation=op,
                route=profile() if plan is None else plan, items=list(items))


class BarDimensionTests(TestCase):
    def setUp(self):
        self.c = cut('E', 'C', 32.95, 33.05)
        self.d = cut('E', 'D', 13.97, 14.03)

    def test_independent_reference_uses_shared_end_once(self):
        request = data(self.c, self.d, ref('C', 'D', 19))
        before = deepcopy(request)
        report = recheck(request)
        self.assertEqual(report['status'], 'review_only')
        self.assertEqual(report['items'][2]['derived_mm'], ['18.92', '19.08'])
        self.assertEqual([item['direction'] for item in report['items']], ['-Z', '-Z', '+Z'])
        self.assertEqual([item.get('step') for item in report['items']], [2, 1, None])
        self.assertEqual(report['missing'], [])
        self.assertFalse(any(report[k] for k in ('released', 'applied', 'approved')))
        self.assertEqual(report, recheck(request))
        self.assertEqual(request, before)

    def test_datum_survives_even_if_the_dimension_matches(self):
        for a, b, issue in (('C', 'E', 'reversed_datum'), ('A', 'C', 'wrong_datum'),
                            ('s', 'C', 'not_current_face'), ('C', 'future', 'not_current_face')):
            with self.subTest(a=a, b=b):
                report = recheck(data(cut(a, b, 32.95, 33.05), self.d))
                self.assertEqual(report['items'][0]['issues'], [issue])
                self.assertEqual(report['missing'], [report['planned'][1]])
                self.assertEqual(report['status'], 'hold')

    def test_all_independent_controls_required(self):
        self.assertEqual(len(recheck(data())['missing']), 2)
        request = data(ref('C', 'E', 33), self.d)
        report = recheck(request)
        self.assertEqual(report['status'], 'hold')
        self.assertEqual(report['unresolved'], [])
        self.assertEqual([d['to'] for d in report['missing']], ['C'])

    def test_no_implicit_tolerance_substitution(self):
        for tol in ([32.96, 33.04], [32.9, 33.1], [32.94, 33.04]):
            result = recheck(data(cut('E', 'C', *tol), self.d))
            self.assertEqual(result['items'][0]['issues'], ['limits_mismatch'])
            self.assertEqual(result['status'], 'hold')
        self.assertEqual(recheck(data(cut('E', 'C', '32.950', '33.050'), self.d))['status'],
                         'review_only')

    def test_reference_limits_inclusive(self):
        for value in ('18.92', 19.08):
            self.assertEqual(recheck(data(self.c, self.d, ref('D', 'C', value)))['status'],
                             'review_only')
        result = recheck(data(self.c, self.d, ref('D', 'C', '19.0800001')))
        self.assertEqual(result['items'][2]['issues'], ['reference_outside_range'])

    def test_reference_pair_cannot_use_opposite_stock_extremes(self):
        first = ref('A', 'C', 36.83)
        second = ref('D', 'A', 56.15)
        for single in (first, second):
            self.assertEqual(recheck(data(self.c, self.d, single))['status'], 'review_only')
        for group in ((first, second), (second, first)):
            report = recheck(data(self.c, self.d, *group))
            self.assertEqual(report['reference_conflict'], [3, 4])
            self.assertEqual(report['unresolved'], [3, 4])
            self.assertEqual(report['items'][2]['issues'], ['inconsistent_references'])
            self.assertEqual(report['status'], 'hold')
        accepted = recheck(data(self.c, self.d, first, ref('A', 'D', 55.91)))
        self.assertEqual(accepted['status'], 'review_only')
        self.assertEqual(accepted['reference_conflict'], [])

    def test_jointly_impossible_references_with_compatible_pairs(self):
        refs = [ref('C', 'A', 37), ref('A', 'D', 56), ref('C', 'D', 19.01)]
        for i in range(3):
            subset = refs[:i]+refs[i+1:]
            self.assertEqual(recheck(data(self.c, self.d, *subset))['status'], 'review_only')
        result = recheck(data(self.c, self.d, *refs))
        self.assertEqual(result['reference_conflict'], [3, 4, 5])
        refs[-1]['value_mm'] = 19
        self.assertEqual(recheck(data(self.c, self.d, *refs))['status'], 'review_only')

    def test_triplet_forms_loop_only_if_controlled(self):
        last = cut('C', 'D', 18.92, 19.08)
        for order in ((self.c, self.d, last), (last, self.c, self.d), (self.d, last, self.c)):
            report = recheck(data(*order))
            self.assertEqual(report['status'], 'hold')
            self.assertCountEqual(report['items'][-1]['cycle'], [1, 2, 3])
            self.assertIn('closed_chain', report['items'][-1]['issues'])
        self.assertEqual(recheck(data(self.c, self.d))['status'], 'review_only')

    def test_repeated_span_ignores_direction_and_role(self):
        for last in (self.c, ref('C', 'E', 33), cut('C', 'E', 32.95, 33.05)):
            result = recheck(data(self.c, self.d, last))
            self.assertEqual(result['unresolved'], [3])
            row = result['items'][2]
            self.assertEqual(row['same_span_as'], 1)
            self.assertIn('repeated_span', row['issues'])
            self.assertNotIn('cycle', row)

    def test_groove_near_face_and_width_are_separate(self):
        spec = data(cut('B', 'C', 4.98, 5.02), cut('C', 'D', 3.95, 4.05),
                    ref('B', 'D', 9), plan=route(), op='G2')
        report = recheck(spec)
        self.assertEqual(report['status'], 'review_only')
        a, b, c = report['items']
        self.assertEqual((a['origin_state'], b['origin_state']), ('retained', 'created'))
        self.assertEqual(c['derived_mm'], ['8.93', '9.07'])
        spec['items'][1] = cut('A', 'B', 3.95, 4.05)
        report = recheck(spec)
        self.assertEqual(report['items'][1]['issues'], ['unexpected_control'])
        self.assertEqual(report['missing'][0]['origin'], 'C')

    def test_recut_without_reusing_old_controls(self):
        request = data(cut('A', 'C', 36.73, 36.77), ref('E', 'C', 33.25), op='G')
        report = recheck(request)
        self.assertEqual(report['status'], 'review_only')
        self.assertEqual(report['items'][0]['destination_state'], 'recut')
        self.assertEqual(report['items'][1]['derived_mm'], ['33.11', '33.39'])
        request['items'][1] = self.c
        self.assertEqual(recheck(request)['status'], 'hold')

    def test_removal_does_not_create_a_span_to_a_vanished_face(self):
        plan = profile()
        plan['operations'][2]['steps'] = [
            dict(method='grind_face', feature='E', removal=[.45, .55])]
        result = recheck(data(ref('E', 'D', 13.5), op='L', plan=plan))
        self.assertEqual(result['planned'], [])
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['items'][0]['derived_mm'], ['13.42', '13.58'])
        self.assertEqual(result['removals'], [dict(step=1, face='E', removal_mm=['0.45', '0.55'])])

    def test_chamfer_is_not_an_independent_axial_control(self):
        request = data(plan=sample(), op='ends')
        self.assertEqual(recheck(request)['planned'], [])
        request['items'] = [ref('C', 'e2', 1)]
        self.assertEqual(recheck(request)['items'][0]['issues'], ['not_current_face'])

    def test_bad_route_cannot_be_waived(self):
        plan = profile()
        plan['operations'][2]['steps'][0]['size'] = [72, 72]
        result = recheck(data(self.c, self.d, plan=plan))
        self.assertEqual((result['status'], result['failed']), ('hold', 'L'))
        self.assertEqual(result['unresolved'], [1, 2])

    def test_schema(self):
        for item in (None, {}, ref('C', 'C', 33), ref('E', 'C', 0), ref('E', 'C', True),
                     dict(self.c, role='reference'), dict(self.c, role='cut'),
                     dict(self.c, value_mm=33), cut('E', 'C', 33, 32)):
            with self.subTest(item=item), self.assertRaises(ValueError):
                recheck(data(item))
        for key, value in [('operation', 'missing'), ('basis', ''), ('items', None)]:
            with self.assertRaises(ValueError):
                recheck(dict(data(), **{key: value}))
