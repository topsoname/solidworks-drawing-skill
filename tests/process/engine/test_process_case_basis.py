"""A hardness profile and a machining allowance answer different questions."""
from copy import deepcopy
from unittest import TestCase

from process_case_basis import read
from process_route import review
from process_sequence import sequence
from .test_process_case import hardened
from .test_process_coating import model


def example(inside=False, kind='CHD'):
    d = hardened(inside)
    step = d['operations'][0]['steps'][0]
    basis = dict(reference='sample procedure 3', kind=kind, location='mid section', scale='HV',
                 force_N=9.807, limit=550)
    for name in ('case_depth', 'case_target'):
        step[name] = dict(range=step[name], basis=deepcopy(basis))
    return d, step


def profile():
    return dict(specimen='A', points=[[.7, 610], [.8, 570], [.9, 520]],
                zero_correction=[-.01, .01], max_spacing=.1)


class Basis(TestCase):
    def test_same_basis_different_units_or_locations(self):
        for kind in ('CHD', 'SHD', 'NHD'):
            d, step = example(True, kind)
            b = step['case_target']['basis']
            b['force_N'] = '9.80700'
            b['limit'] = '550.0'
            self.assertEqual(review(d)['status'], 'review_only')
            for field, value in [('force_N', 10), ('limit', 600), ('kind', 'total'), ('scale', 'HRC'),
                                 ('location', 'shoulder'), ('reference', 'sample procedure 4'),
                                 ('kind', 'SHD' if kind != 'SHD' else 'CHD')]:
                original = b[field]
                b[field] = value
                self.assertEqual(review(d)['status'], 'hold', field)
                b[field] = original
                del b[field]
                self.assertEqual(review(d)['status'], 'hold', field)
                b[field] = original

    def test_initial_target_or_both_untagged(self):
        for key in ('case_depth', 'case_target'):
            d, step = example()
            step[key] = step[key]['range']
            self.assertIn('依据不一致', review(d)['reason'])
        row = review(hardened())['operations'][0]['changes'][0]
        self.assertFalse(row['case_check']['basis_declared'])
        self.assertNotIn('basis', row['result']['hardened_case'])

    def test_previous_grind_and_inferred_initial(self):
        d, step = example()
        rough = deepcopy(d['operations'][0])
        rough['id'] = 'rough'
        rough['steps'][0]['diameter'] = [38.1, 38.2]
        del rough['steps'][0]['case_target']
        del step['case_depth']
        d['operations'].insert(0, rough)
        self.assertEqual(review(d)['status'], 'review_only')
        step['case_target']['basis']['limit'] = 580
        answer = review(d)
        self.assertEqual(answer['failed'], 'G')
        self.assertIn('判定硬度', answer['reason'])
        self.assertEqual(len(answer['operations']), 1)
        d, step = example()
        step['case_depth'] = 'solve'
        item = review(d)['operations'][0]['outgoing']['shaft']['hardened_case']
        self.assertTrue(item['inferred'])
        self.assertEqual(item['basis']['limit'], '550')
        self.assertFalse(item['inspection_verified'])

    def test_traverses_are_samples_only(self):
        d, step = example()
        step['case_depth']['traverse'] = profile()
        step['case_target']['traverse'] = dict(specimen='B', points=[[.6, 575], [.7, 550], [.8, 530]])
        saved = deepcopy(d)
        data = sequence(d, [model(38.35, 16), model(37.99, 16)], same_frame=True)
        self.assertEqual(d, saved)
        self.assertEqual(data['status'], 'review_only', data.get('reason'))
        item = data['operations'][0]['layers']['shaft']
        self.assertEqual(item['basis']['kind'], 'CHD')
        self.assertEqual(item['remaining'], ['0.528', '0.77'])
        self.assertEqual(item['initial'], ['0.708', '0.95'])
        first, last = item['traverses']
        self.assertEqual(first['source'], 'prior_traverse')
        self.assertEqual(first['result']['points'][1], ['0.8', '570'])
        self.assertEqual(first['result']['bracket'], [2, 3])
        self.assertEqual(first['result']['crossing'], '0.84')
        self.assertEqual(first['result']['corrected'], ['0.83', '0.85'])
        self.assertEqual(last['source'], 'target_traverse')
        self.assertEqual(last['result']['corrected'], ['0.7', '0.7'])
        for record in (first['result'], last['result'], item):
            self.assertFalse(record['inspection_verified'])

    def test_no_assumed_crossings_or_extrapolation(self):
        d, step = example()
        sample = profile()
        step['case_depth']['traverse'] = sample
        del sample['max_spacing']
        for points in ([], [[.84, 550]], [[.8, 550], [.9, 530]], [[.8, 580], [.9, 550]],
                       [[.8, 560], [.8, 540]], [[.9, 540], [.8, 560]],
                       [[.7, 610], [.8, 500], [.82, 565], [.9, 530]],
                       [[.7, 570], [.8, 550], [.82, 550], [.9, 530]],
                       [[.7, 610], [.8, 500], [.82, 550], [.9, 530]],
                       [[0, 600], [.9, 500]], [[.8, 555], [.9, 0]],
                       [[.7, 610], [.8, 580], [.9, True]], [[.8, 'nan'], [.9, 521]]):
            sample['points'] = points
            self.assertEqual(review(d)['status'], 'hold', points)
        sample['points'] = [[.7, 610], [.75, 615], [.8, 570], [.9, 520], [1, 530]]
        self.assertEqual(review(d)['status'], 'review_only')
        sample['max_spacing'] = .0999
        self.assertIn('步距', review(d)['reason'])

    def test_no_rounding_at_threshold(self):
        d, step = example()
        value = step['case_depth']
        value['traverse'] = dict(specimen='A', points=[[.4, 610], [.5, 540]])
        value['range'] = [.485714, .485715]
        check = {}
        read(value, check, 'sample')
        self.assertEqual(check['sample']['crossing'], '17/35')
        value['range'][1] = .485714
        with self.assertRaises(ValueError):
            read(value, check, 'sample')
        value['range'] = [.46, .50]
        value['traverse']['zero_correction'] = [0, .02]
        with self.assertRaises(ValueError):
            read(value, check, 'sample')
