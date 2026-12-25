"""Retain the generating stations of stock and same-fixture cuts."""
from copy import deepcopy
from unittest import TestCase

from process_allowance import allowance


def link(face, lo, hi):
    return {'from': face, 'size_mm': [lo, hi]}


def span(start, end, lo, hi):
    return {'from': start, 'to': end, 'limits_mm': [lo, hi]}


def chart():
    return dict(kind='axial', units='mm', origin='L',
                faces=[['L', '-'], ['H', '+'], ['R', '+']],
                incoming=dict(H=link('R', 9.8, 10.2), R=[40, 42]),
                setups=[dict(id='T', datum='R', shift_mm=[-.05, .05], cuts=[
                    dict(face='L', size_mm=[38.6, 38.8]),
                    dict(face='H', minimum_removal_mm=1.25, **link('L', 27, 27.1))])],
                checks=[span('H', 'R', 11, 12.2), span('L', 'H', 27, 27.1)])


def pocket():
    return dict(kind='axial', units='mm', origin='L',
                faces=[['L', '-'], ['N', '+'], ['R', '+']],
                incoming=dict(R=[32.1, 32.4]),
                setups=[dict(id='mill', datum='L', cuts=[
                    dict(face='N', stock_face='R', size_mm=[27, 27.2], allowance_mm=[4.9, 5.4])]),
                    dict(id='grind', datum='L', cuts=[dict(face='R', size_mm=[31.85, 31.94])])],
                checks=[span('N', 'R', 4.65, 4.94)])


def overlap():
    return dict(kind='axial', units='mm', origin='L',
                faces=[['L', '-'], ['A', '+'], ['B', '+'], ['R', '+']],
                incoming=dict(A=[10, 12], B=[11, 13], R=[20, 21]),
                radial_spans_mm=dict(A=[12, 29], B=[0, 9]),
                setups=[dict(id='end', datum='L', cuts=[dict(face='R', size_mm=[19, 19.1])])],
                checks=[span('B', 'R', 6, 8.1)])


class SourceTests(TestCase):
    def test_right_origin_depth_retains_length_and_shared_shift_once(self):
        p = chart()
        before = deepcopy(p)
        r = allowance(p)
        self.assertEqual(p, before)
        self.assertEqual(r['status'], 'review_only', r['issues'])
        self.assertFalse(r['released'] or r['approved'])
        setup = r['setups'][0]
        left, floor = setup['cuts']
        self.assertEqual(r['links']['x1']['datum'], 'R')
        self.assertEqual(r['links'][floor['distance']]['datum'], 'L')
        self.assertEqual(floor['from'], 'L')
        self.assertEqual(floor['removal']['limits_mm'], ['1.25', '2.05'])
        self.assertEqual(floor['removal']['terms'], {
            'x1': -1, setup['shift']: -1, left['distance']: 1, floor['distance']: -1})
        self.assertEqual(r['checks'][0]['limits_mm'], ['11.45', '11.85'])
        self.assertEqual(r['checks'][1]['terms'], {floor['distance']: 1})
        p['incoming']['H'] = [29.8, 32.2]
        flat = allowance(p)
        self.assertEqual(flat['status'], 'hold')
        self.assertEqual(flat['issues'][0]['limits_mm'], ['-0.75', '4.05'])

    def test_recut_uses_latest_pass(self):
        p = chart()
        cuts = p['setups'][0]['cuts']
        cuts[0]['pass_id'] = 'fine'
        cuts.insert(0, dict(face='L', pass_id='first', size_mm=[39, 39.1]))
        first, fine, last = allowance(p)['setups'][0]['cuts']
        self.assertNotIn(first['distance'], last['removal']['terms'])
        self.assertEqual(last['removal']['terms'][fine['distance']], 1)
        self.assertEqual(last['removal']['limits_mm'], ['1.25', '2.05'])

    def test_shift_and_adjustable_link_reach_dependent_cuts(self):
        p = chart()
        a, b = p['setups'][0]['cuts']
        a['adjust'] = dict(range_mm=[-1, 1], increment_mm=.05)
        b['minimum_removal_mm'] = 1.45
        r = allowance(p)
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['adjustment']['on_grid_mm'], ['0.2', '0.35'])
        self.assertEqual(r['adjustment']['proposed_limits_mm'], ['38.8', '39'])
        self.assertFalse(r['adjustment']['applied'])

    def test_missing_self_cyclic_and_extra_incoming_references(self):
        for edge in [dict(H=link('R', 3, 4)), dict(H=link('H', 1, 2), R=[40, 42]),
                     dict(H=link('R', 2, 3), R=link('H', 2, 3)),
                     dict(L=link('R', 40, 42), R=[40, 42]), dict(R=[-1, 1]),
                     dict(H=link('Z', 9.8, 10.2)), dict(H={'from': ['R'], 'size_mm': [9, 10]}),
                     dict(R=[40, 42], H=dict(link('R', 9, 10), offset=.1))]:
            with self.subTest(edge=edge), self.assertRaises(ValueError):
                allowance(dict(chart(), incoming=edge))

    def test_cannot_recut_fixture_or_use_future_datum(self):
        for edit in ['unreached', 'same', 'fixture', 'previous_setup', 'unknown']:
            p = chart()
            row = p['setups'][0]
            a, b = row['cuts']
            if edit == 'unreached':
                a['from'] = 'H'
            if edit == 'same':
                b['from'] = 'H'
            if edit == 'fixture':
                b['face'] = 'R'
            if edit == 'previous_setup':
                row['cuts'] = [a]
                p['setups'].append(dict(id='other', datum='R', cuts=[b]))
            if edit == 'unknown':
                b['from'] = 'Z'
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                allowance(p)

    def test_local_cut_and_finished_depth_have_distinct_origins(self):
        p = pocket()
        out = allowance(p)
        self.assertEqual(out['status'], 'review_only', out['issues'])
        self.assertFalse(out['unknown_stock'])
        first = out['setups'][0]['cuts'][0]
        self.assertEqual(first['stock_face'], 'R')
        self.assertEqual(first['removal']['limits_mm'], ['4.9', '5.4'])
        self.assertEqual(out['checks'][0]['limits_mm'], ['4.65', '4.94'])
        self.assertNotIn('x1', out['checks'][0]['terms'])
        del p['setups'][0]['cuts'][0]['stock_face']
        self.assertEqual(allowance(p)['issues'][0]['kind'], 'unknown_stock')

    def test_mirror_local_cut_and_control_against_new_face(self):
        p = pocket()
        p['faces'] = [['R', '-'], ['N', '-'], ['L', '+']]
        out = allowance(p)
        self.assertEqual(out['status'], 'review_only')
        self.assertEqual(out['checks'][0]['limits_mm'], ['4.65', '4.94'])
        p['setups'][0]['cuts'][0]['allowance_mm'][1] = 5.3999
        self.assertEqual(allowance(p)['issues'][0]['kind'], 'removal')

    def test_local_cut_cannot_replace_existing_or_disjoint_material(self):
        for mode in ['repeated', 'missing', 'opposite', 'side', 'touching', 'clear']:
            p = pocket()
            if mode == 'repeated':
                p['incoming']['N'] = [29, 30]
            if mode == 'missing':
                p['setups'][0]['cuts'][0]['stock_face'] = 'T'
            if mode == 'opposite':
                p['faces'][1][1] = '-'
            if mode == 'side':
                p['faces'][1][1] = p['faces'][2][1] = '-'
            if mode in ('touching', 'clear'):
                p['radial_spans_mm'] = dict(N=[2, 3], R=[3 if mode == 'touching' else 4, 5])
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                allowance(p)

    def test_separate_radial_bands_preserve_projected_crossing(self):
        p = overlap()
        out = allowance(p)
        self.assertEqual(out['status'], 'review_only')
        first = out['disjoint_projections'][0]
        self.assertEqual(first['faces'], ['A', 'B'])
        self.assertEqual(first['signed_distance_mm'], ['-1', '3'])
        self.assertEqual(first['radial_clearance_mm'], '3')
        for x in [12, 15]:
            p['radial_spans_mm']['B'][1] = x
            self.assertEqual(allowance(p)['issues'][0]['kind'], 'order')
        p.pop('radial_spans_mm')
        self.assertEqual(allowance(p)['status'], 'hold')

    def test_separation_does_not_remove_checks_across_other_bands(self):
        p = overlap()
        p['faces'].insert(3, ['C', '+'])
        p['incoming']['C'] = [11.5, 14]
        p['radial_spans_mm']['C'] = [15, 18]
        out = allowance(p)
        self.assertEqual(out['status'], 'hold')
        self.assertTrue(any('A→C' in q['label'] for q in out['issues']))

    def test_separation_never_exempts_a_controlled_dimension(self):
        p = overlap()
        p['checks'].append(span('A', 'B', .05, 4))
        self.assertEqual(allowance(p)['issues'][0]['kind'], 'final')
        p = overlap()
        p['setups'] = [dict(id='turn', datum='A', shift_mm=[-2, -2],
                            cuts=[dict(face='B', size_mm=[.1, .5])])]
        out = allowance(p)
        self.assertEqual(out['issues'][0]['kind'], 'order')
        self.assertEqual(out['issues'][0]['limits_mm'], ['-1.9', '-1.5'])

    def test_invalid_radial_evidence(self):
        for spans in [None, {}, {'A': [1, 2]}, {'A': [0, 2], 'F': [2, 4]},
                      {'A': [0, 0], 'B': [2, 3]}, {'A': [-1, 0], 'B': [2, 3]}]:
            with self.subTest(spans=spans), self.assertRaises(ValueError):
                allowance(dict(overlap(), radial_spans_mm=spans))
