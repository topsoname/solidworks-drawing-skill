"""The dimensional part of a case-depth budget must survive every later grind."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_chain import bounds, number
from process_route import review
from process_stage import stage
from .test_process_coating import model
from .test_process_stage import sleeve


def hardened(inside=False):
    route = sleeve()
    key = 'h' if inside else 'shaft'
    route['stock']['shaft']['diameter'] = [64.99, 65.01] if inside else [38.3, 38.4]
    route['stock']['h']['diameter'] = [37.6, 37.7] if inside else [16, 16]
    grind = dict(method='grind_id' if inside else 'grind_od', feature=key, max_offset=0,
                 diameter=[38, 38.016] if inside else [37.984, 38],
                 case_depth=[.708, .95], case_target=[.5, .8])
    if inside:
        grind['entry'] = 'top'
    route['operations'] = [dict(id='G', steps=[grind], clamp=['top'], inspect_from=[key],
                                locate=['base', 'shaft' if inside else 'h'])]
    return route


class CaseTests(TestCase):
    def test_removal_is_radial_for_both_id_and_od(self):
        for inside in [True, False]:
            d = hardened(inside)
            frozen = deepcopy(d)
            p = review(d)
            self.assertEqual(p['status'], 'review_only')
            self.assertEqual(d, frozen)
            c = p['operations'][0]['changes'][0]
            self.assertEqual(c['case_check']['permitted_initial'], ['0.708', '0.95'])
            self.assertEqual(c['case_check']['cumulative_removal'], ['0.15', '0.208'])
            layer = c['result']['hardened_case']
            self.assertFalse(layer['inferred'])
            self.assertFalse(layer['inspection_verified'])
            self.assertEqual(layer['remaining'], ['0.5', '0.8'])

    def test_solve_is_an_explicit_proposal(self):
        d = hardened()
        d['stock']['shaft']['diameter'] = [25.216, 25.3]
        step = d['operations'][0]['steps'][0]
        step.update(diameter=[24.986, 25], case_depth='solve', case_target=[.9, 1.1])
        c = review(d)['operations'][0]['changes'][0]
        layer = c['result']['hardened_case']
        self.assertEqual(c['case_check']['cumulative_removal'], ['0.108', '0.157'])
        self.assertEqual(layer['initial'], ['1.057', '1.208'])
        self.assertEqual(layer['remaining'], ['0.9', '1.1'])
        self.assertTrue(layer['inferred'])
        self.assertFalse(layer['inspection_verified'])
        del step['case_target']
        self.assertIn('需给定', review(d)['reason'])
        del step['case_depth']
        step['case_target'] = [.9, 1.1]
        self.assertIn('磨前', review(d)['reason'])

    def test_both_limits_and_offsets_matter(self):
        for inside, initial in product([True, False], [[.7079, .95], [.708, .9501]]):
            d = hardened(inside)
            step = d['operations'][0]['steps'][0]
            step.update(case_depth=initial)
            self.assertIn('须落入', review(d)['reason'])
            step.update(case_depth=[.708, .95], max_offset=.001)
            self.assertIn('须落入', review(d)['reason'])
            step.update(case_depth='solve', case_target=[.5, .559])
            self.assertIn('波动过大', review(d)['reason'])
            step['case_target'] = [.5, .56]
            c = review(d)['operations'][0]['changes'][0]
            self.assertEqual(c['case_check']['permitted_initial'], ['0.709', '0.709'])

    def test_double_grind_eliminates_the_shared_diameter(self):
        for inside in [True, False]:
            d = hardened(inside)
            final = d['operations'][0]
            rough = deepcopy(final)
            rough['id'] = 'G0'
            step = rough['steps'][0]
            step.update(max_offset=.004, case_depth=[.718, .94],
                        diameter=[37.8, 37.9] if inside else [38.1, 38.2])
            del step['case_target']
            f = final['steps'][0]
            f['max_offset'] = .006
            del f['case_depth']
            d['operations'].insert(0, rough)
            before, after = review(d)['operations']
            change = after['changes'][0]
            self.assertEqual(change['case_check']['cumulative_removal'], ['0.14', '0.218'])
            self.assertEqual(change['case_check']['permitted_initial'], ['0.718', '0.94'])
            layer = change['result']['hardened_case']
            self.assertEqual(layer['cumulative_offset'], '0.01')
            self.assertEqual(layer['remaining'], ['0.5', '0.8'])
            self.assertNotEqual(before['outgoing'][f['feature']]['hardened_case'], layer)
            # Independent corner enumeration with the intermediate size shared once.
            samples = []
            for start, mid, end, t, e1, e2 in product(
                    bounds(layer['at_diameter']), bounds(step['diameter']), bounds(f['diameter']),
                    bounds(layer['initial']), [-1, 1], [-1, 1]):
                sign = 1 if inside else -1
                r1 = sign*(mid-start)/2 + e1*number(step['max_offset'])
                r2 = sign*(end-mid)/2 + e2*number(f['max_offset'])
                samples.append(t-r1-r2)
            self.assertEqual((min(samples), max(samples)), bounds(layer['remaining']))
            f['case_depth'] = [.718, .94]
            self.assertIn('不得重复', review(d)['reason'])

    def test_no_breakthrough_even_without_target(self):
        d = hardened()
        f = d['operations'][0]['steps'][0]
        del f['case_target']
        for interval in [[.208, .3], [.207, .3], [0, .5], [-.05, .3],
                         [.7, .6], [1, 20], 'auto', None, [False, 2]]:
            f['case_depth'] = interval
            self.assertEqual(review(d)['status'], 'hold', interval)
        f['case_depth'] = [.209, .3]
        layer = review(d)['operations'][0]['outgoing']['shaft']['hardened_case']
        self.assertEqual(layer['remaining'], ['0.001', '0.15'])

    def test_unsupported_processing_is_not_silently_inherited(self):
        d = hardened()
        op = d['operations'][0]
        f = op['steps'][0]
        f['method'] = 'turn'
        self.assertIn('只支持磨削', review(d)['reason'])
        f['method'] = 'grind_od'
        next_op = dict(deepcopy(op), id='M')
        d['operations'].append(next_op)
        for method in ['turn', 'coat']:
            next_op['steps'][0] = dict(method=method, feature='shaft')
            self.assertIn('只支持磨削', review(d)['reason'])
        next_op['steps'][0] = dict(method='coat', feature='shaft', thickness=[.02, .04])
        d['operations'].reverse()
        self.assertIn('附加涂层', review(d)['reason'])
        d = hardened(True)
        d['stock']['h'].update(end='blind', depth=[5, 6])
        self.assertIn('轴向区间', review(d)['reason'])

    def test_model_geometry_is_not_heat_treatment_evidence(self):
        d = hardened()
        d['operations'][0].update(shaft_view='top', highlight='red_thick')
        p = stage(d, 'G', model(38.35, 16), model(37.99, 16), same_frame=True)
        self.assertEqual(p['status'], 'review_only', p.get('reason'))
        self.assertFalse(p['released'])
        self.assertFalse(p['changes'][0]['result']['hardened_case']['inspection_verified'])
        self.assertEqual(len(p['edge_plan']), 1)
