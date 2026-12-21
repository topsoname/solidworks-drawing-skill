"""Signed setup dimensions on a stepped shaft keep their declared datum."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_axial import on_paper
from process_projection import DIRECTIONS, frames, vector
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_ball_gauge import sample
from .test_process_compare import bore
from .test_process_stage import plate
from .test_process_turning import bar, blank, finish, profile


def screen(proof, front='-Y', up='-X', view='F'):
    setup = dict(front=front, up=up)
    proof['fixture']['setup_view'] = setup
    basis = frames(setup)[view]
    right, vertical, normal = map(vector, basis)
    matrix = [v for row in zip(right, vertical, normal) for v in row]+[.2, .4, 0., 2., 0., 0., 0.]
    pairs = {}
    for rim in proof['profile_edges']:
        name = rim['journal']
        item = pairs.setdefault(name, dict(journal=name, view=view))
        z = rim['center'][2]
        xy = [200+right[2]*z*2, 400+vertical[2]*z*2]
        item['start' if rim['entry'][0] == '-' else 'stop'] = dict(
            xy_mm=xy, face=rim['face'], source='display', feature=name)
    return matrix, list(pairs.values())


class AxialTests(TestCase):
    def test_reverse_interval_does_not_change_ownership_or_check_magnitude(self):
        data = profile()
        check = review(data)['operations'][1]['distances'][0]
        self.assertEqual(check['ends'], ['C', 'D'])
        self.assertEqual((check['origin'], check['to']), ('D', 'C'))
        proof = stage(data, 'G', bar(), finish(), same_frame=True)
        cut, check = proof['axial_paths']
        self.assertEqual(cut['purpose'], 'cut')
        self.assertEqual((cut['origin'], cut['to'], cut['model_delta']), ('A', 'C', '36.75'))
        self.assertEqual(check['purpose'], 'check_only')
        self.assertEqual((check['origin'], check['to'], check['model_delta']), ('D', 'C', '-19.25'))
        self.assertEqual(check['size'], '19.25')
        self.assertEqual((check['origin_state'], check['destination_state']), ('retained', 'recut'))
        self.assertEqual(proof['control'], {'j1': ['grind_od'], 'C': ['grind_face']})

    def test_same_measurement_across_every_axis_aligned_setup(self):
        proof = stage(profile(), 'T', blank(), bar(), same_frame=True)
        sides = []
        for front, up in product(DIRECTIONS, repeat=2):
            if front[1] == up[1]:
                continue
            view = 'F' if front[1] != 'Z' else 'R'
            matrix, journals = screen(proof, front, up, view)
            output = on_paper(proof, view, matrix, journals)
            first = output[0]
            self.assertEqual((first['origin'], first['to']), ('E', 'D'))
            self.assertEqual(first['destination_state'], 'created')
            self.assertEqual(first['size'], '14')
            self.assertEqual(first['model_delta'], '-14')
            self.assertEqual(abs(first['paper_delta_mm']), 28)
            self.assertEqual(len(output), 4)
            self.assertEqual([p['purpose'] for p in output], ['cut', 'cut', 'check_only', 'check_only'])
            sides.append((first['paper_axis'], first['paper_delta_mm']))
        self.assertEqual(len(sides), 24)
        self.assertEqual(set(sides), set(product('XY', (-28, 28))))

    def test_a_mirror_or_a_swapped_endpoint_can_preserve_every_absolute_length(self):
        p = stage(profile(), 'G', bar(), finish(), same_frame=True)
        m, j = screen(p)
        for defect in ('mirror', 'swap', 'move', 'wrong_view', 'repeat', 'omit', 'reverse',
                       'change_kind', 'origin', 'rotate'):
            proof, matrix, items = deepcopy((p, m, j))
            if defect in ('move', 'mirror'):
                for item in items:
                    for field in ('start', 'stop'):
                        xy = item[field]['xy_mm']
                        xy[0] = 400-xy[0] if defect == 'mirror' else xy[0]+.005
            if defect == 'swap':
                items[1]['start'], items[1]['stop'] = items[1]['stop'], items[1]['start']
            if defect == 'wrong_view':
                items[1]['view'] = 'R'
            if defect == 'repeat':
                items.append(items[1])
            if defect == 'omit':
                items.pop()
            if defect == 'reverse':
                proof['axial_paths'][1]['model_delta'] = '19.25'
            if defect == 'change_kind':
                proof['axial_paths'][1]['purpose'] = 'cut'
            if defect == 'origin':
                proof['axial_paths'][0]['origin'] = 'E'
            if defect == 'rotate':
                matrix[6] = -matrix[6]
            with self.subTest(defect=defect), self.assertRaises(ValueError):
                on_paper(proof, 'F', matrix, items)

    def test_both_directions_of_same_check_remain_inspection_only(self):
        data = profile()
        data['operations'][1]['distances'].append({'from': 'C', 'to': 'D'})
        proof = stage(data, 'G', bar(), finish(), same_frame=True)
        matrix, journals = screen(proof)
        cut, first, second = on_paper(proof, 'F', matrix, journals)
        self.assertEqual(first['origin_xy'], second['to_xy'])
        self.assertEqual(first['paper_delta_mm'], -second['paper_delta_mm'])
        self.assertEqual(first['purpose'], second['purpose'])
        self.assertEqual(first['purpose'], 'check_only')
        self.assertNotIn('D', proof['control'])
        self.assertEqual(second['same_span_as'], 2)

    def test_matching_span_uses_identities_instead_of_dimension_text(self):
        d = profile()
        d['operations'][0]['distances'].extend([
            {'from': 'D', 'to': 'E', 'target': [13, 15]},
            {'from': 'E', 'to': 'D'}])
        proof = stage(d, 'T', blank(), bar(), same_frame=True)
        matrix, journals = screen(proof)
        records = on_paper(proof, 'F', matrix, journals)
        self.assertEqual([r.get('same_span_as') for r in records], [None]*4+[1, 1])
        self.assertEqual([r['purpose'] for r in records[-2:]], ['check_only']*2)
        self.assertEqual(records[-2]['origin'], 'D')
        self.assertEqual(records[-1]['origin'], 'E')
        # An inverted tolerance target still blocks review of that same pair.
        d['operations'][0]['distances'][-1]['target'] = [14, 14.05]
        self.assertEqual(review(d)['status'], 'hold')

    def test_sequence_keeps_each_stages_own_measurement(self):
        data = profile()
        data['operations'].pop()
        r = sequence(data, [blank(), bar(), finish()], same_frame=True)
        self.assertEqual(r['status'], 'review_only')
        a, b = r['operations']
        self.assertEqual(a['axial_paths'][1]['origin'], 'E')
        self.assertEqual(a['axial_paths'][1]['destination_state'], 'created')
        self.assertEqual(b['axial_paths'][0]['origin'], 'A')
        self.assertEqual(b['axial_paths'][0]['destination_state'], 'recut')
        gauge = sample()
        gauge['operations'].pop()
        seq = sequence(gauge, [plate(), plate(bore(4.87))], same_frame=True)
        g = seq['operations'][0]['ball_gauge']
        self.assertEqual(g['inferred']['diameter'], ['9.75']*2)
        self.assertEqual(g['model']['diameter'], '9.74')
        self.assertFalse(g['contact_verified'])

    def test_end_on_front_does_not_reverse_the_right_view_when_only_up_flips(self):
        proof = stage(profile(), 'T', blank(), bar(), same_frame=True)
        signs = []
        for front, up in (('+Z', '+X'), ('+Z', '-X'), ('-Z', '-X')):
            m, j = screen(proof, front, up, 'R')
            first = on_paper(proof, 'R', m, j)[0]
            self.assertEqual(first['paper_axis'], 'X')
            signs.append(first['paper_delta_mm'])
        self.assertEqual(signs, [28, 28, -28])
