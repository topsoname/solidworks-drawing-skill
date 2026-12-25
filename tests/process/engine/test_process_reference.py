"""Keep incoming, in-process and inspection references distinct even for reused face names."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from process_stage import stage
from .test_process_groove import route as grooved
from .test_process_route import drill, op, route, FACE, REAM
from .test_process_sequence import run, models
from .test_process_stage import plan
from .test_process_turning import profile


def claim(role, feature, origin, **where):
    return dict(role=role, feature=feature, origin=origin, **where)


def at(name, step=1, **method):
    return dict(operation=name, step=step, **method)


def records(row):
    return {(v['role'], v['feature'], v.get('step')): v for v in row['reference_trace']['uses']}


class ReferenceStageTests(TestCase):
    def test_current_name_is_not_proof_of_a_future_machined_surface(self):
        setup = op('mill', drill(), reference_stages=[claim('locate', 'stop', at('late'))])
        setup['locate'].append('stop')
        face = dict(FACE, feature='stop')
        card = route(setup, op('late', face))
        card['stock']['stop'] = dict(kind='plane')
        checkpoint = deepcopy(card)
        result = review(card)
        self.assertEqual(card, checkpoint)
        self.assertEqual(result['status'], 'hold')
        self.assertIn('late', result['reason'])
        self.assertEqual(result['failed'], 'mill')
        self.assertEqual(result['pending'], ['late'])
        self.assertFalse(result['operations'])
        card['operations'].reverse()
        success = review(card)
        self.assertEqual(success['status'], 'review_only')
        item = records(success['operations'][1])['locate', 'stop', None]
        self.assertEqual(item['origin'], at('late', method='face'))
        self.assertTrue(item['specified'])
        setup['reference_stages'][0]['origin'] = 'stock'
        self.assertEqual(review(card)['status'], 'hold')
        card['operations'].reverse()
        self.assertEqual(review(card)['status'], 'review_only')

    def test_different_uses_of_a_recut_face_and_two_pass_hole(self):
        work = op('cut', FACE, drill(), REAM, reference_stages=[
            claim('feature', 'top', 'stock', step=1),
            claim('from', 'base', 'stock', step=1),
            claim('entry', 'top', at('cut', 1), step=2),
            claim('feature', 'h', at('cut', 2, method='drill'), step=3),
            claim('inspect_from', 'h', at('cut', 3, method='ream'))])
        work['inspect_from'] = ['h']
        row, = review(route(work))['operations']
        self.assertFalse(row['reference_trace']['contact_verified'])
        self.assertFalse(records(row)['locate', 'base', None]['specified'])
        self.assertEqual(records(row)['entry', 'top', 3]['origin'], at('cut', 1, method='face'))
        for j, wrong in enumerate([at('cut'), at('cut'), 'stock', at('cut', 3), at('cut', 2)]):
            copy = deepcopy(work)
            copy['reference_stages'][j]['origin'] = wrong
            with self.subTest(j=j):
                self.assertEqual(review(route(copy))['status'], 'hold')

    def test_later_cut_replaces_old_datum_and_failed_setup_cannot_commit(self):
        use = op('use', drill(), reference_stages=[claim('clamp', 'top', at('rough'))])
        use['clamp'] = ['top']
        card = route(op('rough', FACE), op('finish', dict(FACE, size=[29, 29.1])), use)
        bad = review(card)
        self.assertEqual(bad['status'], 'hold')
        self.assertIn('finish', bad['reason'])
        self.assertEqual([s['id'] for s in bad['operations']], ['rough', 'finish'])
        use['reference_stages'][0]['origin'] = at('finish')
        self.assertEqual(review(card)['status'], 'review_only')

    def test_stage_and_sequence_report_exactly_the_same_sources(self):
        card = plan()
        card['operations'][1]['inspect_from'].append('h')
        card['operations'][1]['reference_stages'] = [claim('inspect_from', 'h', at('A'))]
        scans = models()
        out = run(card, scans)
        self.assertEqual(out['status'], 'review_only')
        row = stage(card, 'B', *scans[1:], same_frame=True)
        self.assertEqual(row['status'], 'review_only')
        self.assertEqual(row['reference_trace'], out['operations'][1]['reference_trace'])
        self.assertEqual(records(row)['inspect_from', 'h', None]['origin'], at('A', method='drill'))
        card['operations'][1]['reference_stages'][0]['origin'] = at('B')
        self.assertEqual(stage(card, 'B', *scans[1:], same_frame=True)['status'], 'hold')
        stopped = run(card, scans)
        self.assertEqual(stopped['status'], 'hold')
        self.assertEqual(len(stopped['operations']), 1)
        self.assertEqual(len(stopped['states']), 2)

    def test_cut_on_a_shoulder_is_tracked_separately_from_the_land(self):
        card = profile()
        card['operations'][1]['reference_stages'] = [
            claim('feature', 'j1', at('T', 2), step=1),
            claim('feature', 'C', at('T', 2), step=2)]
        last = card['operations'][2]
        last['inspect_from'] = ['j1', 'C', 'D']
        last['reference_stages'] = [claim('inspect_from', 'C', at('G', 2)),
                                    claim('inspect_from', 'j1', at('G', 1)),
                                    claim('inspect_from', 'D', at('T', 1))]
        self.assertEqual(review(card)['status'], 'review_only')
        last['reference_stages'][0]['origin'] = at('T', 2)
        self.assertEqual(review(card)['status'], 'hold')

    def test_groove_creates_shoulders_but_retained_cylinder_is_not_turned_again(self):
        card = grooved()
        last = card['operations'][-1]
        last['inspect_from'] = ['A', 'B', 'tip', 'mid', 'rim']
        last['reference_stages'] = [claim('inspect_from', 'A', at('G1')),
                                    claim('inspect_from', 'B', at('G1')),
                                    claim('inspect_from', 'tip', at('T')),
                                    claim('inspect_from', 'mid', at('T')),
                                    claim('inspect_from', 'rim', 'stock')]
        out = review(card)
        self.assertEqual(out['status'], 'review_only', out.get('reason'))
        last['reference_stages'][2]['origin'] = at('G1')
        self.assertEqual(review(card)['status'], 'hold')

    def test_only_real_uses_and_unambiguous_claims(self):
        valid = claim('entry', 'top', 'stock', step=1)
        for bad in [[], {}, [valid, valid], [dict(valid, step=0)], [dict(valid, step=True)],
                    [dict(valid, step=2)], [dict(valid, feature='side')],
                    [dict(valid, role='source')], [dict(valid, role='locate')],
                    [dict(valid, origin='raw')], [dict(valid, origin=at('A', False))],
                    [dict(valid, origin=at('A', extra='x'))], [dict(valid, force=True)],
                    [claim('clamp', 'base', 'stock')], [claim('entry', 'top', 'stock')]]:
            with self.subTest(bad=bad):
                result = review(route(op('A', drill(), reference_stages=bad)))
                self.assertEqual(result['status'], 'hold')

    def test_hole_end_condition_can_never_name_a_datum(self):
        card = route(op('drill', drill()))
        card['stock']['through'] = dict(kind='plane')
        attempt = claim('end', 'through', 'stock', step=1)
        card['operations'][0]['reference_stages'] = [attempt]
        self.assertEqual(review(card)['status'], 'hold')
        shaft = profile()
        shaft['operations'][0]['reference_stages'] = [claim('end', 'D', at('T'), step=2)]
        self.assertEqual(review(shaft)['status'], 'review_only')

    def test_wrong_method_rejected_even_at_the_same_stage_and_step(self):
        cut = op('B', FACE, drill())
        cut['reference_stages'] = [claim('entry', 'top', at('B', method='drill'), step=2)]
        result = review(route(cut))
        self.assertEqual(result['status'], 'hold')
        self.assertIn('face', result['reason'])
        self.assertIn('drill', result['reason'])
