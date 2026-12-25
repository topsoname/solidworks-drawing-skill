"""Retained center bores in workpiece states with successive face cuts."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from process_outline import expected, match
from process_route import review
from process_sequence import sequence
from process_sleeve import readback
from process_stage import stage
from process_views import view_plan
from .test_process_axial import screen
from .test_process_axial_history import example, reports
from .test_process_compare import bore
from .test_process_turning import profile


def sleeve():
    doc = example()
    doc['stock']['j']['bore'] = dict(feature='i', diameter=[7.99, 8.01], min_wall=3.99)
    for op, end in zip(doc['operations'], 'ADAD'):
        op['shaft_view'] = end
    return doc


def perforate(report, radius=4., x=0.):
    flats = sorted((f['code'] for f in report['faces'] if f['code'][0] == 4001),
                   key=lambda code: code[2][2])
    for end in (flats[0], flats[-1]):
        end[1] -= pi*radius**2
    wall = bore(radius, x, start=flats[0][2][2], end=flats[-1][2][2])
    report['faces'].insert(1, wall)
    return report


def hollow():
    return [perforate(s) for s in reports()]


class Sleeve(TestCase):
    def test_reverse_and_recut_without_another_boring_operation(self):
        plan, states = sleeve(), hollow()
        actual = sequence(plan, states, same_frame=True)
        self.assertEqual(actual['status'], 'review_only', actual.get('reason'))
        for n, (op, length, sight) in enumerate(zip(plan['operations'],
                                                    ['39', '38', '37.5', '37.5'], '-+-+')):
            proof = stage(plan, op['id'], states[n], states[n+1], same_frame=True)
            self.assertIn('i', proof['context_only'])
            self.assertNotIn('i', proof['control'])
            self.assertEqual(proof['outgoing']['i']['length'], length)
            self.assertEqual(proof['view_from']['i'], sight+'Z')
            self.assertEqual(len(proof['through_edges']), 2)
            self.assertNotIn('breakthrough', proof)
            layout = view_plan([32, 32, float(length)], proof['view_from'],
                               op['setup_view'], proof['outgoing'])
            self.assertEqual(len(layout['basis']), 2)
            role = layout['feature_views']['i']
            self.assertEqual(layout['basis'][role][2], sight+'Z')
        wall = proof['outgoing']['i']['walls']['m']
        self.assertEqual(wall, dict(thinnest=['4', '4'], guaranteed='3.99'))

    def test_cumulative_offset_can_consume_remaining_wall(self):
        doc = sleeve()
        for n, k in [(0, 1), (1, 0)]:
            doc['operations'][n]['steps'][k]['max_offset'] = .02
        spec = doc['stock']['j']['bore']
        spec['min_wall'] = 3.95
        result = review(doc)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        wall = result['operations'][-1]['outgoing']['i']['walls']['m']
        self.assertEqual(wall, dict(max_offset='0.04', minimum='3.95'))
        spec['min_wall'] = '3.95000000001'
        self.assertEqual(review(doc)['status'], 'hold')

    def test_stock_wall_example_and_closest_limit(self):
        doc = profile()
        doc['operations'] = doc['operations'][:1]
        doc['stock']['s']['bore'] = dict(feature='pilot', diameter=[7.99, 8.01], min_wall=1.97)
        result = review(doc)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        bore = result['operations'][0]['outgoing']['pilot']
        self.assertEqual(bore['walls']['j2']['minimum'], '1.975')
        doc['stock']['s']['bore']['min_wall'] = 1.98
        self.assertEqual(review(doc)['status'], 'hold')

    def test_invalid_or_ambiguous_stock_and_names(self):
        for change in [dict(feature='A'), dict(feature='j'), dict(min_wall=-1),
                       dict(diameter=[0, 0]), dict(allowance=[.01, .02])]:
            doc = sleeve()
            doc['stock']['j']['bore'].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(doc)
        for change in [dict(feature='m'), dict(feature='B'), dict(min_wall=3.991),
                       dict(min_wall=0, diameter=[15, 15.99])]:
            doc = sleeve()
            doc['stock']['j']['bore'].update(change)
            with self.subTest(change=change):
                self.assertEqual(review(doc)['status'], 'hold')
        bad = sleeve()
        bad['operations'][0]['steps'][1]['source'] = 'i'
        self.assertEqual(review(bad)['status'], 'hold')
        bad = sleeve()
        bad['operations'][0]['steps'] = [dict(method='turn', feature='i',
                                             diameter=[7, 7.2], max_offset=0)]
        self.assertEqual(review(bad)['status'], 'hold')

    def test_bore_cannot_appear_or_be_recut_in_tolerance(self):
        before, after = hollow()[:2]
        for a, b in [(before, reports()[1]), (reports()[0], after),
                     (before, perforate(reports()[1], 4.001)),
                     (perforate(reports()[0], 4.001), after),
                     (before, perforate(reports()[1], x=.0001))]:
            self.assertEqual(stage(sleeve(), 'R', a, b, same_frame=True)['status'], 'hold')
        self.assertEqual(stage(example(), 'R', before, after, same_frame=True)['status'], 'hold')

    def test_end_annulus_and_full_wall_must_both_agree(self):
        before, after = hollow()[:2]
        for fault in range(7):
            bad = deepcopy(after)
            wall = bad['faces'][1]
            if fault == 0:
                wall['rev'] = False
            elif fault == 1:
                wall['code'][1] -= 1
            elif fault == 2:
                bad['faces'][1] = bore(4., start=1., end=39.95)
            elif fault == 3:
                bad['faces'][0]['code'][1] += pi*16
            elif fault == 4:
                bad['faces'].append(deepcopy(wall))
            elif fault == 5:
                bad['faces'][1] = bore(4., x=.1, start=1., end=40.)
            else:
                bad['faces'].pop(1)
            with self.subTest(fault=fault):
                self.assertEqual(stage(sleeve(), 'R', before, bad, same_frame=True)['status'], 'hold')

    def test_end_rings_do_not_paint_a_line_across_empty_space(self):
        doc = sleeve()
        doc['operations'][0]['highlight'] = 'red_thick'
        proof = stage(doc, 'R', *hollow()[:2], same_frame=True)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertFalse(proof['end_edges'])
        self.assertEqual([t['feature'] for t in proof['outline_plan']], ['p'])
        self.assertFalse(any(t['feature'] == 'i' for t in proof['edge_plan']))
        doc = sleeve()
        del doc['operations'][0]['shaft_view']
        proof = stage(doc, 'R', *hollow()[:2], same_frame=True)
        self.assertEqual(proof['view_from'], {'i': '+Z'})
        self.assertNotIn('entry_evidence', proof['outgoing']['i'])

    def test_native_inner_generators_and_end_view_share_a_single_cylinder(self):
        states = hollow()
        proof = stage(sleeve(), 'R', *states[:2], same_frame=True)
        screen_matrix, journals = screen(proof, up='+Z')
        target = dict(proof['outgoing']['i'], feature='i')
        side = {}
        for s in (-1, 1):
            points = expected(target, screen_matrix, s)
            surface = states[1]['faces'][1]
            self.assertEqual(match([target], screen_matrix, surface, points[::-1], 'inner'), [('i', s)])
            self.assertEqual(match([target], screen_matrix, surface, points), [])
            side[s] = dict(cylinder='same', xy_mm=[[200+8*s, 402], [200+8*s, 480]])
        end = dict(sight='-Z', feature='i', retained=True, view='D', wall_mm=39.,
                   diameter_mm=8., cylinder='same')
        result = readback(proof, [end], side, journals, 'F', 2.)
        self.assertEqual(result['length_mm'], '39')
        for change in [dict(view='F'), dict(sight='+Z'), dict(diameter_mm=8.01),
                       dict(wall_mm=39.1), dict(cylinder='other'), dict(retained=False)]:
            with self.assertRaises(ValueError):
                readback(proof, [dict(end, **change)], side, journals, 'F', 2.)
        for bad in [{-1: side[-1]}, dict.fromkeys([-1, 1], side[1]), deepcopy(side)]:
            if bad == side:
                bad[1]['xy_mm'][1][1] += .1
            with self.assertRaises(ValueError):
                readback(proof, [end], bad, journals, 'F', 2.)
