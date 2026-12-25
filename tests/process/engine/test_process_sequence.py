"""A sequence has one stock state and exactly one result per operation."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_case import hardened
from .test_process_coating import model, steps
from .test_process_layers import blank_with_hole, blind, counter_plan
from .test_process_point import pointed
from .test_process_stage import bore, plan, plate
from .test_process_turning import bar, blank, finish, profile


def models():
    return [plate(), plate(bore(4.87)), plate(bore(4.87), bore(4.87, x=14))]


def run(route, reports):
    return sequence(route, reports, same_frame=True)


class SequenceTests(TestCase):
    def test_same_record_at_handoff_and_no_duplicate_reporting(self):
        d, scans = plan(), models()
        frozen = deepcopy((d, scans))
        r = run(d, scans)
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['released'])
        self.assertEqual([p['after'] for p in r['states']], [None, 'A', 'B'])
        self.assertEqual([set(s['features']) & {'h', 'p'} for s in r['states']],
                         [set(), {'h'}, {'h', 'p'}])
        a, b = r['operations']
        self.assertEqual(a['outgoing'], b['incoming'])
        self.assertEqual(r['states'][b['incoming']]['model_digest'], scans[1]['model_digest'])
        self.assertEqual((d, scans), frozen)
        self.assertEqual(run(d, scans), r)

    def test_first_missing_or_inconsistent_scan_stops_dependent_states(self):
        d = plan()
        for scans in [[], models()[:1], models()[::2], models()[::-1], models()+[plate()]]:
            r = run(d, scans)
            self.assertEqual((r['status'], r['operations']), ('hold', []))
        self.assertEqual(sequence(d, models(), same_frame=False)['pending'], ['A', 'B'])
        for scans in [models()[:2], models()[:2]+[plate()], models()[:2]+[models()[1]]]:
            r = run(d, scans)
            self.assertEqual(r['status'], 'hold')
            self.assertEqual([o['id'] for o in r['operations']], ['A'])
            self.assertEqual((r['failed'], r['pending']), ('B', []))

    def test_bad_operation_preserves_prior_verified_prefix(self):
        d = plan()
        d['operations'][1]['steps'][0]['feature'] = 'h'
        d['operations'].append(dict(d['operations'][1], id='C'))
        r = run(d, models()+[plate()])
        self.assertEqual((r['failed'], r['pending']), ('B', ['C']))
        self.assertEqual(len(r['states']), 2)
        self.assertIn('重复', r['reason'])

    def test_conflicting_geometry_for_one_digest_and_configuration(self):
        scans = models()
        scans[2]['model_digest'] = scans[0]['model_digest']
        r = run(plan(), scans)
        self.assertEqual((r['status'], r['failed']), ('hold', 'B'))
        self.assertIn('记录矛盾', r['reason'])
        scans[2]['config'] = 'other'
        self.assertEqual(run(plan(), scans)['status'], 'review_only')

    def test_three_turning_setups_preserve_actual_stations_across_redatuming(self):
        d = profile()
        scans = [blank(), bar(), finish(), bar((0, 36.75, 56, 69.5), (22, 15.8, 12))]
        result = run(d, scans)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertEqual([s['features']['E']['coordinate'] for s in result['states']], [70, 70, 70, 69.5])
        self.assertEqual(result['operations'][1]['actual'][0]['radial_stock'], '0.1')

    def test_retain_substrate_across_removed_material_without_double_counting(self):
        s = [model(), model(65.1), model(65.025), model(65.025, 37.9), model(65.025, 37.975)]
        result = run(steps(), s)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        for i, key in [(0, 'shaft'), (2, 'h')]:
            a, b = [op['layers'][key] for op in result['operations'][i:i+2]]
            self.assertEqual((a['source_state'], b['source_state']), (i, i))
            self.assertEqual(a['remaining'], ['0.05', '0.05'])
            self.assertEqual(b['remaining'], ['0.0125', '0.0125'])
            self.assertFalse(b['inspection_verified'])

    def test_heat_treatment_is_only_an_assumed_interval_even_if_inferred(self):
        for initial in ('solve', [.708, .95]):
            d = hardened()
            d['operations'][0]['steps'][0]['case_depth'] = initial
            r = run(d, [model(38.35, 16), model(37.99, 16)])
            self.assertEqual(r['status'], 'review_only', r.get('reason'))
            layer = r['operations'][0]['layers']['shaft']
            self.assertEqual(layer['evidence'], 'conditional')
            self.assertEqual(layer['remaining'], ['0.528', '0.77'])
            self.assertEqual(layer['inferred'], initial == 'solve')
            self.assertFalse(layer['inspection_verified'])

    def test_measurements_keep_ranges_that_have_no_model_binding(self):
        d = counter_plan()
        d['operations'][1]['chains'] = dict(pilot=dict(
            terms=[['wall', 1], ['counter', -1], ['uncertainty', 1]],
            bind=dict(wall=['incoming', 'top', 'size'], counter=['outgoing', 'h', 'counterbore_depth']),
            ranges=dict(uncertainty=[-.01, .01]), target=[6.9, 7.1]))
        r = run(d, [plate(), blank_with_hole(), blank_with_hole(True)])
        item = r['operations'][1]['measured_chains']['pilot']
        self.assertEqual(item['readings'], {'wall': '10', 'counter': '3'})
        self.assertEqual(item['assumed'], ['uncertainty'])
        self.assertEqual(item['closed'], ['6.99', '7.01'])
        self.assertEqual(review(d)['operations'][1]['chains']['pilot']['closed'], ['6.95', '7.05'])

    def test_blind_depth_and_solve_do_not_infer_a_larger_permitted_range(self):
        for d, after in (blind(), pointed()):
            op = d['operations'][0]
            op['chains'] = dict(axis=dict(terms=[['h', 1], ['unknown', -1]], solve='unknown',
                                          bind=dict(h=['outgoing', 'h', 'depth']), target=[3, 4]))
            proof = stage(d, 'A', plate(), after, same_frame=True)
            self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
            link = proof['measured_chains']['axis']
            self.assertEqual(link['other_links'], ['6', '6'])
            self.assertNotIn('permitted', link)
            self.assertEqual(proof['chains']['axis']['permitted'], ['2.1', '2.9'])
