"""Keep sampled profile evidence separate from the solid and the drawing."""
from copy import deepcopy
from fractions import Fraction
from itertools import combinations, product
from unittest import TestCase

from process_route import review
from process_sequence import sequence
from process_stage import stage
from process_zone import minimum
from .test_process_milling import block, case, verify


def grid():
    # A saddle with a vertical offset and a tilt in both directions.
    points = [[x, y, (36001+2*i+3*j+i*j)/1000]
              for i, x in enumerate([10, 60, 110], -1)
              for j, y in enumerate([10, 40, 70], -1)]
    return dict(feature='face', method='heights', basis='distance', datum='rest',
                basic_height=36, points=points, three_points=[0, 2, 8], diagonals=[0, 8, 2, 6])


def line():
    return dict(feature='face', method='level', start=[100, 30], travel='-X',
                pitch=20, mm_per_m=.05, sense='rise', forward=[2, -2, 3, -1],
                return_pass=dict(same_orientation=True, readings=[-1, 3, -2, 2],
                                 max_difference_div=.25))


def with_scans(**items):
    data = case()
    data['operations'][0]['surface_measurements'] = items
    return data


class ProfileTests(TestCase):
    def test_crossed_supports_and_three_distinct_references(self):
        item = grid()
        original = deepcopy(item)
        data = with_scans(plane=item)
        r = verify(data)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        m = r['surface_measurements']['plane']
        self.assertEqual(m['spans'], dict(minimum_span='0.002', parallel_span='0.01',
                                         centered_span='0.014', three_point_span='0.004',
                                         diagonal_span='0.002'))
        self.assertEqual(m['minimum_zone']['maximum_indices'], [0, 8])
        self.assertEqual(m['minimum_zone']['minimum_indices'], [2, 6])
        self.assertEqual(m['axes'], ['X', 'Y'])
        self.assertTrue(m['model_locations_checked'])
        self.assertFalse(m['inspection_verified'])
        self.assertEqual(m['model_planes']['face']['coordinate'], 36)
        self.assertEqual(m['model_planes']['rest']['coordinate'], 0)
        self.assertEqual(item, original)
        self.assertNotIn('model_locations_checked', r['fixture']['surface_measurements']['plane'])
        self.assertEqual(r['control'], {'face': ['face']})

    def test_indicator_readings_do_not_define_an_absolute_height(self):
        measure = grid()
        measure['basis'] = 'indicator'
        del measure['datum'], measure['basic_height']
        for row in measure['points']:
            row[2] = (round(row[2]*1000)-36000)/1000
        d = with_scans(test=measure)
        q = verify(d)['surface_measurements']['test']
        self.assertEqual(q['spans']['minimum_span'], '0.002')
        self.assertNotIn('centered_span', q['spans'])
        self.assertNotIn('parallel_span', q['spans'])
        measure['datum'] = 'rest'
        self.assertEqual(verify(d)['surface_measurements']['test']['spans']['parallel_span'], '0.01')
        measure['basic_height'] = 36
        self.assertIn('相对表', review(d)['reason'])

    def test_range_is_compared_only_to_the_named_quantity(self):
        for field, value in [('parallel_span', .01), ('minimum_span', .002), ('centered_span', .014),
                             ('three_point_span', .004), ('diagonal_span', .002)]:
            d = with_scans(row=dict(grid(), limits={field: value}))
            self.assertEqual(review(d)['status'], 'review_only')
            d['operations'][0]['surface_measurements']['row']['limits'][field] -= .000001
            self.assertIn(field, review(d)['reason'])

    def test_return_trip_is_paired_by_segment_without_turning_the_bridge(self):
        m = line()
        d = with_scans(line=m)
        r = sequence(d, [block(), block((120, 80, 36))], same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        result = r['operations'][0]['surface_measurements']['line']
        self.assertEqual(result['coordinates'][0], ['100', '30'])
        self.assertEqual(result['coordinates'][-1], ['20', '30'])
        self.assertEqual(result['heights'], ['0', '0.002', '0', '0.003', '0.002'])
        self.assertEqual(result['differences_div'], ['0']*4)
        m['return_pass']['readings'][2] = -1.74
        self.assertIn('第 2 段', review(d)['reason'])
        m['return_pass']['readings'][2] = -1.75
        self.assertEqual(verify(d)['surface_measurements']['line']['segment_divisions'][1], '-1.875')
        m['return_pass']['same_orientation'] = False
        self.assertIn('保持朝向', review(d)['reason'])

    def test_zero_shift_and_instrument_polarity_do_not_change_spans(self):
        a = line()
        b = dict(a, zero=80, sense='fall')
        r = verify(with_scans(a=a, b=b))['surface_measurements']
        self.assertEqual(r['a']['spans'], r['b']['spans'])
        self.assertNotEqual(r['a']['heights'], r['b']['heights'])
        self.assertNotIn('parallel_span', r['a']['spans'])

    def test_wrong_or_incomplete_input_holds_without_changing_prior_state(self):
        for alt in [dict(grid(), datum='stop'), dict(grid(), feature='rest'),
                    dict(grid(), points=[[1, i, 33] for i in range(5)]),
                    dict(grid(), points=grid()['points']*2),
                    dict(grid(), three_points=[0, 1, 2]), dict(grid(), diagonals=[0, 1, 2, 3]),
                    dict(grid(), three_points=[-1, 2, 8]), dict(grid(), limits={'overall': .02}),
                    dict(line(), pitch=0), dict(line(), mm_per_m=-1), dict(line(), travel='-Z'),
                    dict(line(), forward=[2]), dict(line(), sense='unknown'),
                    dict(line(), return_pass=dict(readings=[0, 1], same_orientation=True))]:
            r = review(with_scans(M=alt))
            self.assertEqual(r['operations'], [], alt)
            self.assertIn('M · ', r['reason'])

    def test_measurements_must_be_inside_the_actual_finished_face(self):
        d = with_scans(row=dict(line(), start=[120.00001, 30]))
        self.assertEqual(review(d)['status'], 'review_only')
        self.assertIn('超出 X', verify(d)['reason'])
        d = with_scans(row=dict(line(), start=[120, 30]))
        self.assertEqual(verify(d)['status'], 'review_only')
        del d['operations'][0]['slab'], d['operations'][0]['highlight']
        bad = block((120, 80, 36))
        bad['faces'][0]['code'][1] *= .9
        self.assertEqual(stage(d, 'mill', block(), bad, same_frame=True)['status'], 'hold')

    def test_minimum_plane_is_invariant_to_point_order_tilt_and_offset(self):
        flat = [(0, 0, 0), (8, 0, 0), (0, 8, 0), (1, 2, 3), (2, 2, 0)]
        for rows in (flat, flat[::-1], [(x, y, z+x*7-3*y+20) for x, y, z in flat]):
            width, result = minimum(rows)
            self.assertEqual(width, 3)
            self.assertEqual(len(result['supports']), 4)
        self.assertEqual(minimum([(x, y, 5*x+3*y) for x, y, _ in flat])[0], 0)

    def test_line_width_matches_independent_all_chords(self):
        for readings in product([-1, 0, 2], repeat=4):
            points = list(zip([0, 2, 3, 8], readings))
            widths = []
            for (a, p), (b, q) in combinations(points, 2):
                tilt = Fraction(q-p, b-a)
                heights = [z-x*tilt for x, z in points]
                widths.append(max(heights)-min(heights))
            self.assertEqual(minimum(points)[0], min(widths))
