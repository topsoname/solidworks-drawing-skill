"""Full-length internal cuts with and without verified intermediate solids."""
from copy import deepcopy
from hashlib import sha256
from unittest import TestCase

from process_route import review
from process_sequence import sequence
from process_sleeve import readback
from process_stage import stage
from process_views import view_plan
from .test_process_axial import screen
from .test_process_sleeve import perforate
from .test_process_turning import bar, blank, profile


def turning():
    doc = profile()
    op = doc['operations'][0]
    doc['operations'] = [op]
    op['steps'] = [
        dict(method='drill', feature='p', entry='E', end='through', diameter=[5.9, 6.1],
             max_offset=.02, min_wall=4.9),
        dict(method='enlarge', feature='p', entry='E', diameter=[9.95, 10.05],
             max_offset=.01, allowance=[1.915, 2.085]),
        dict(method='bore', feature='p', entry='E', diameter=[11.78, 11.82], max_offset=.01),
        dict(method='ream', feature='p', entry='E', diameter=[12, 12.02], max_offset=.01)]
    op['distances'] = [{'from': 'E', 'to': 'A'}]
    return doc


def solid(d, x=0., height=70):
    state = perforate(bar((0, height), (22,)), d/2, x)
    state['model_digest'] = sha256(repr(state['faces']).encode()).hexdigest()
    return state


def snapshots():
    return [solid(d) for d in (6, 10, 11.8)]


def evaluate(doc):
    return stage(doc, 'T', blank(), solid(12), same_frame=True, intermediate=snapshots())


class InternalCuts(TestCase):
    def test_distinct_cuts_in_one_setup(self):
        doc = turning()
        original = deepcopy(doc)
        proof = evaluate(doc)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertEqual(doc, original)
        self.assertEqual(proof['control'], {'p': ['drill', 'enlarge', 'bore', 'ream']})
        self.assertNotIn('p', proof['context_only'])
        self.assertNotIn('retained_bore', proof)
        self.assertEqual(proof['machined_bore']['entry'], 'E')
        self.assertEqual(proof['outgoing']['p']['walls']['s']['guaranteed'], '4.93')
        actual = proof['geometry']['actual']
        self.assertEqual([v['diameter'] for v in actual], ['6', '10', '11.8', '12'])
        self.assertTrue(all(v['entry_source'] == v['method_source'] == 'route' for v in actual))
        self.assertNotIn('radial_stock', actual[0])
        self.assertEqual([v['radial_stock'] for v in actual[1:]], ['2', '0.9', '0.1'])
        self.assertEqual([s['step'] for s in proof['intermediate']], [1, 2, 3])
        self.assertFalse(proof['released'])
        self.assertEqual(proof['changes'][1]['radial_stock'], ['1.915', '2.085'])

    def test_only_evidence_present_at_the_time_of_the_cut_counts(self):
        doc = turning()
        a, b, c = snapshots()
        for scans in ([], [a, c], [a, b, c, c], [b, a, c], [a, a, c],
                      [a, solid(10.06), c], [a, solid(10, height=69.97), c],
                      [a, dict(b, model_digest=a['model_digest']), c],
                      [a, dict(b, issues=['unresolved']), c],
                      [a, dict(b, wizards=[{}]), c]):
            result = stage(doc, 'T', blank(), solid(12), same_frame=True, intermediate=scans)
            self.assertEqual(result['status'], 'hold')
            self.assertFalse(result['released'])
            self.assertNotIn('geometry', result)
        self.assertIn('工步 2', stage(doc, 'T', blank(), solid(12), same_frame=True,
                                    intermediate=[a, c, b])['reason'])

    def test_route_and_unchanged_external_dimensions(self):
        for index, extra in [(0, dict(end='blind')), (0, dict(feature='s')), (0, dict(entry='p')),
                             (0, dict(min_wall=4.931)), (0, dict(max_offset=-.01)),
                             (1, dict(allowance=[1.916, 2.085])), (1, dict(feature='other')),
                             (1, dict(method='drill', end='through')), (1, dict(max_offset=2)),
                             (1, dict(diameter=[6, 6])), (2, dict(entry='D')),
                             (2, dict(depth=[20, 20])), (3, dict(entry='A'))]:
            doc = turning()
            doc['operations'][0]['steps'][index].update(extra)
            self.assertEqual(review(doc)['status'], 'hold', extra)
        doc = turning()
        doc['operations'][0]['steps'].pop(0)
        self.assertEqual(review(doc)['status'], 'hold')

    def test_first_cut_cannot_inherit_an_unplanned_center_shift(self):
        doc = turning()
        step = doc['operations'][0]['steps'][0]
        step.update(max_offset=0)
        rest = snapshots()[1:]
        result = stage(doc, 'T', blank(), solid(12), same_frame=True,
                       intermediate=[solid(6, .0001), *rest])
        self.assertEqual(result['status'], 'hold')
        step.update(max_offset=.0001)
        result = stage(doc, 'T', blank(), solid(12), same_frame=True,
                       intermediate=[solid(6, .0001), *rest])
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertEqual(result['geometry']['actual'][1]['radial_limits'], ['1.9999', '2.0001'])
        doc['operations'][0]['steps'][1].update(max_offset=0)
        result = stage(doc, 'T', blank(), solid(12), same_frame=True,
                       intermediate=[solid(6, .0001), *rest])
        self.assertEqual(result['status'], 'hold')

    def test_declared_entry_and_visibility_survive_flip(self):
        for name, sign, z in [('A', '-', 0), ('E', '+', 70)]:
            doc = turning()
            op = doc['operations'][0]
            op.update(shaft_view=name)
            for step in op['steps']:
                step['entry'] = name
            proof = evaluate(doc)
            self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
            edge, = proof['edge_plan']
            self.assertFalse(edge['retained'] or edge['is_exit'])
            self.assertEqual(edge['center'], [0, 0, z])
            self.assertEqual(proof['view_from']['p'], sign+'Z')
            plan = view_plan([22, 22, 70], proof['view_from'], op['setup_view'], proof['outgoing'])
            self.assertEqual(len(plan['basis']), 2)
            self.assertEqual(plan['basis'][plan['feature_views']['p']][2], sign+'Z')
            del op['shaft_view'], op['highlight']
            plain = evaluate(doc)
            self.assertNotIn('edge_plan', plain)
            self.assertEqual(plain['view_from']['p'], sign+'Z')

    def test_change_diameter_then_keep_bore_during_later_facing(self):
        doc = turning()
        op, = doc['operations']
        doc['operations'].append(dict(id='F', locate=['A'], clamp=['s'], inspect_from=['A'],
                                      steps=[dict(method='face', feature='E', removal=[1, 1])]))
        scans = [blank(), solid(12), solid(12, height=69)]
        result = sequence(doc, scans, same_frame=True, intermediate={'T': snapshots()})
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertEqual(len(result['states']), 3)
        self.assertEqual(len(result['operations'][0]['intermediate']), 3)
        proof = stage(doc, 'F', *scans[1:], same_frame=True)
        self.assertIn('retained_bore', proof)
        self.assertNotIn('machined_bore', proof)
        self.assertIn('p', proof['context_only'])
        for records in ({}, {'X': snapshots()}, {'T': snapshots(), 'F': [scans[-1]]}):
            result = sequence(doc, scans, same_frame=True, intermediate=records)
            self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['failed'], 'F')
        self.assertEqual(len(result['operations']), 1)

    def test_machined_bore_must_be_the_same_surface_in_both_views(self):
        proof = evaluate(turning())
        _, journals = screen(proof, up='+Z')
        side = {s: dict(cylinder='p1', xy_mm=[[200+12*s, 400], [200+12*s, 540]]) for s in (-1, 1)}
        entry = dict(feature='p', retained=False, entry='+Z', view='U', wall_mm=70,
                     diameter_mm=12, cylinder='p1', entry_source='route')
        result = readback(proof, [entry], side, journals, 'F', 2.)
        self.assertEqual(result['entry'], 'E')
        self.assertEqual(result['methods'], ['drill', 'enlarge', 'bore', 'ream'])
        for extra in (dict(retained=True), dict(entry='-Z'), dict(cylinder='p2'),
                      dict(entry_source='model'), dict(wall_mm=69.9)):
            with self.assertRaises(ValueError):
                readback(proof, [dict(entry, **extra)], side, journals, 'F', 2.)
