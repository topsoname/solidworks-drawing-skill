"""Reference a previous model only when controlling stock removal."""
from copy import deepcopy
from unittest import TestCase

from process_axial import readback
from process_axial_history import step
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_axial import screen
from .test_process_turning import bar, blank, profile


def example():
    stock = dict(j=dict(kind='bar', axis='Z', xy=[0, 0], ends=['A', 'D'],
                        length=[39.9, 40.1], diameter=[31.95, 32.05]))
    setup = dict(front='-Y', up='+Z')
    ops = []

    def add(name, ref, grip, cuts, checks=None):
        ops.append(dict(id=name, locate=[ref], clamp=[grip], steps=cuts, inspect_from=[ref],
                        distances=checks or [], setup_view=setup))

    def split(name, previous, end, shoulder, origin, limits, diameter):
        return dict(method='turn_step', feature=name, source=previous, end=end, shoulder=shoulder,
                    size=limits, diameter=[diameter-.01, diameter+.01], max_offset=0, **{'from': origin})

    add('R', 'D', 'j', [
        {'method':'face', 'feature':'A', 'from':'D', 'size':[38.8, 39.2]},
        split('p', 'j', 'A', 'C', 'A', [28.9, 29.1], 26)])
    add('T', 'A', 'p', [
        split('m', 'p', 'C', 'B', 'A', [9.9, 10.1], 16),
        {'method':'face', 'feature':'D', 'from':'B', 'size':[27.8, 28.2]}])
    add('F', 'B', 'm', [
        {'method':'face', 'feature':'A', 'from':'B', 'size':[9.48, 9.52]},
        {'method':'face', 'feature':'C', 'from':'A', 'size':[29.57, 29.63]}])
    add('G', 'D', 'j', [dict(method='grind_face', feature='B', removal=[.18, .22])],
        [{'from':'A', 'to':'B', 'target':[9.26, 9.34]},
         {'from':'A', 'to':'D', 'target':[37.28, 37.72]},
         {'from':'C', 'to':'B', 'target':[20.23, 20.37]},
         {'from':'D', 'to':'B', 'target':[27.98, 28.42]}])
    return dict(stock=stock, units='mm', operations=ops)


def reports():
    return [bar((0, 40), (32,)), bar((1, 30, 40), (26, 32)), bar((1, 11, 30, 39), (26, 16, 32)),
            bar((1.5, 11, 31.1, 39), (26, 16, 32)), bar((1.5, 10.8, 31.1, 39), (26, 16, 32))]


class Recut(TestCase):
    def test_original_and_recut_datums_are_not_interchangeable(self):
        plan = review(example())
        self.assertEqual(plan['status'], 'review_only', plan.get('reason'))
        rough, turn, finish, grind = plan['operations']
        self.assertEqual(rough['changes'][0]['stock'], ['0.7', '1.3'])
        self.assertEqual(turn['changes'][1]['stock'], ['0.5', '1.5'])
        self.assertEqual(finish['changes'][1]['stock'], ['0.85', '1.35'])
        self.assertEqual(grind['changes'][0]['stock_terms'], {'4.1': 1})
        self.assertNotIn('reference', grind['changes'][0])
        self.assertEqual(grind['distances'][0]['terms'], {'3.1': 1, '4.1': -1})
        self.assertEqual(grind['distances'][1]['terms'], {'3.1': 1, '2.2': 1})
        self.assertEqual(grind['distances'][2]['terms'], {'3.2': 1, '3.1': -1, '4.1': 1})
        self.assertEqual(grind['distances'][3]['terms'], {'2.2': 1, '4.1': 1})

    def test_sequence_closes_from_real_prior_and_current_measurements(self):
        run = sequence(example(), reports(), same_frame=True)
        self.assertEqual(run['status'], 'review_only', run.get('reason'))
        old, turn, finish, end = [r['axial_history'] for r in run['operations']]
        self.assertEqual(old['links']['stock']['size'], '40')
        self.assertEqual(turn['links']['2.2']['origin_state'], 2)
        self.assertEqual(finish['links']['3.1']['origin_state'], 2)
        self.assertEqual(finish['links']['3.2']['origin_state'], 3)
        self.assertEqual(finish['face_stock']['C']['size'], '1.1')
        self.assertEqual(end['links']['4.1']['basis'], 'removal')
        self.assertEqual(end['links']['4.1']['origin_state'], 3)
        self.assertEqual(end['links']['4.1']['destination_state'], 4)
        self.assertEqual([d['size'] for d in end['distances']], ['9.3', '37.5', '20.3', '28.2'])
        self.assertEqual(set(p['purpose'] for p in run['operations'][-1]['axial_paths']), {'check_only'})

    def test_rejects_a_plausible_total_with_wrong_removal_or_old_reference(self):
        data = example()
        inputs = reports()
        # The new A-B distance is inside its wide limits, while the removal misses by .01.
        inputs[-1] = bar((1.5, 10.77, 31.1, 39), (26, 16, 32))
        result = sequence(data, inputs, same_frame=True)
        self.assertEqual(result['failed'], 'G')
        self.assertEqual(len(result['states']), 4)
        self.assertEqual(len(result['operations']), 3)
        self.assertIn('余量', result['reason'])
        inputs = reports()
        proof = stage(data, 'R', *inputs[:2], same_frame=True)
        proof['changes'][0]['stock_terms'] = {'stock': 1}
        with self.assertRaisesRegex(ValueError, '组成环'):
            step(data['stock']['j'], 0, proof, {})

    def test_never_shows_a_disappeared_datum_as_a_new_dimension(self):
        proof = stage(example(), 'G', *reports()[-2:], same_frame=True)
        matrix, pairs = screen(proof, up='+Z')
        result = readback(proof, 'F', matrix, pairs)
        move, = result['axial_stock']
        self.assertEqual((move['incoming_mm'], move['current_mm'], move['removed_mm']), ('11', '10.8', '0.2'))
        self.assertEqual(move['current_xy'], [200, 421.6])
        self.assertEqual(move['paper_direction'], '-')
        self.assertNotIn('incoming_xy', move)
        self.assertTrue(all(p['purpose'] == 'check_only' for p in result['axial_paths']))
        proof['geometry']['actual'][0]['before_mm'] = '10.99'
        with self.assertRaisesRegex(ValueError, '去量'):
            readback(proof, 'F', matrix, pairs)

    def test_removal_on_a_negative_normal_and_incompatible_inputs(self):
        data = profile()
        data['operations'] = [dict(id='L', locate=['E'], clamp=['s'], inspect_from=['E'],
                             steps=[dict(method='face', feature='A', removal=[.9, 1.1])])]
        proof = stage(data, 'L', blank(), bar((1, 70), (22,)), same_frame=True)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertEqual(proof['axial_paths'], [])
        self.assertEqual(proof['geometry']['actual'][0]['stock'], '1')
        for change in [{'from':'E'}, {'size':[69,69]}, {'removal':[0, 1]},
                       {'removal':[69.9,70]}, {'allowance':[1,2]}]:
            bad = deepcopy(data)
            bad['operations'][0]['steps'][0].update(change)
            self.assertEqual(review(bad)['status'], 'hold')
