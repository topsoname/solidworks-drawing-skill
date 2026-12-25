"""Repeated bar parting is limited by the last setup, not just the total consumed."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_parting import parting
from process_route import review
from process_sequence import sequence
from process_stage import stage
from .test_process_turning import bar, blank, profile


def example():
    return dict(units='mm', lengths=dict(card=[182.5, 183], issue=[182.5, 183]), pieces=4,
                initial_trim=[1, 1.5], cut_length=[38.9, 39.1], face_loss=[.1, .2],
                kerf=[1.95, 2.05], projection=[46, 46.5], min_grip=10, clearance=4.5)


class Parting(TestCase):
    def test_cut_width_and_initial_trim_are_counted_once(self):
        doc = example()
        first = deepcopy(doc)
        result = parting(doc)
        self.assertEqual(doc, first)
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['pitch'], ['40.95', '41.35'])
        self.assertEqual(result['jaw_gap'], ['4.65', '5.55'])
        self.assertEqual(result['minimum_stock_for_grip'], '182.05')
        final = result['by_source']['card']
        self.assertEqual(final['guaranteed_count'], 4)
        self.assertEqual(final['capacity_upper_bound'], 4)
        self.assertEqual(final['last_stock'], ['56.95', '59.15'])
        self.assertEqual(final['behind_jaws'], ['10.45', '13.15'])
        self.assertEqual(final['last_grip_margin'], ['0.45', '3.15'])
        self.assertEqual(final['remnant'], ['15.6', '18.2'])
        self.assertFalse(result['released'])

    def test_supplies_remain_distinct_even_if_their_ranges_overlap(self):
        doc = example()
        for interval in ([175, 175], [182.8, 183.2], [200, 200]):
            doc['lengths']['issue'] = interval
            result = parting(doc)
            self.assertEqual(result['status'], 'hold')
            self.assertIn('不一致', result['reason'])
            self.assertIn('issue', result['by_source'])
            self.assertIn('card', result['by_source'])
        self.assertEqual(result['by_source']['issue']['stock'], ['200', '200'])

    def test_missing_assumptions_allow_only_bounds(self):
        for key in ('min_grip', 'clearance', 'kerf', 'face_loss'):
            doc = example()
            del doc[key]
            result = parting(doc)
            self.assertEqual(result['status'], 'hold')
            self.assertEqual(result['missing'], [key])
            row = result['by_source']['issue']
            self.assertNotIn('guaranteed_count', row)
            self.assertNotIn('minimum_stock_for_grip', result)
            if key in ('kerf', 'face_loss'):
                self.assertNotIn('pitch', result)
                self.assertNotIn('last_stock', row)
        result = parting(dict(units='mm', lengths={'A': [180, 180]}, pieces=5,
                              cut_length=[34, 34], projection=[48, 48]))
        self.assertIn('第 5 件', result['reason'])
        self.assertEqual(result['by_source']['A']['behind_jaws_at_most'], '-4')

    def test_support_and_front_clearance_are_distinct(self):
        doc = example()
        doc.update(lengths={'card': [182.05, 182.05]}, clearance=4.65)
        self.assertEqual(parting(doc)['status'], 'review_only')
        for key, value in [('clearance', 4.65001), ('min_grip', 10.00001), ('pieces', 5),
                           ('projection', [46, 46.50001]), ('initial_trim', [1, 1.50001])]:
            out = parting(dict(doc, **{key: value}))
            self.assertEqual(out['status'], 'hold')
            self.assertLessEqual(out['by_source']['card']['first_uncovered'], out['pieces'])
        row = parting(dict(doc, clearance=6))['by_source']['card']
        self.assertEqual(row['capacity_upper_bound'], 0)
        self.assertEqual(row['first_uncovered'], 1)

    def test_shared_overhang_cannot_be_used_at_both_favorable_extremes(self):
        doc = dict(units='mm', lengths={'t': [32, 32]}, pieces=1, cut_length=[20, 20],
                   face_loss=[0, 0], kerf=[2, 2], projection=[21, 26], min_grip=8, clearance=3)
        out = parting(doc)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(out['by_source']['t']['capacity_upper_bound'], 0)
        # 25 is necessary in front and 8 behind. At 33 a setting exists but is not guaranteed.
        out = parting(dict(doc, lengths={'t': [33, 33]}))
        self.assertEqual(out['by_source']['t']['capacity_upper_bound'], 1)
        self.assertEqual(out['by_source']['t']['guaranteed_count'], 0)

    def test_capacity_against_simulated_cycles(self):
        for material, grip, clearance in product(range(30, 98, 3), (2, 5), (1, 3, 5)):
            doc = dict(units='mm', lengths={'s': [material, material+1]}, pieces=3,
                       cut_length=[12, 13], face_loss=[0, 1], kerf=[2, 2],
                       projection=[17, 20], min_grip=grip, clearance=clearance)
            counts = []
            for width, reach, bar_length in product(range(14, 17), range(17, 21),
                                                   (material, material+1)):
                count = 0
                while bar_length >= reach+grip and reach >= width+clearance:
                    count += 1
                    bar_length -= width
                counts.append(count)
            result = parting(doc)
            row = result['by_source']['s']
            self.assertEqual((row['guaranteed_count'], row['capacity_upper_bound']),
                             (min(counts), max(counts)))
            self.assertEqual(result['status'] == 'review_only', min(counts) >= 3)

    def test_uses_bar_stock_length_before_first_facing(self):
        doc = profile()
        spec = dict(lengths={'sheet': [235, 235]}, pieces=3, projection=[78, 79],
                    kerf=[2, 2], face_loss=[.5, .5], min_grip=10, clearance=2)
        doc['stock']['s']['parting'] = spec
        report = review(doc)
        self.assertEqual(report['status'], 'review_only', report.get('reason'))
        proof = stage(doc, 'T', blank(), bar(), same_frame=True)
        self.assertEqual(proof['status'], 'review_only', proof.get('reason'))
        self.assertEqual(proof['parting']['cut_length'], ['69.88', '70.12'])
        spec['pieces'] = 4
        for out in (review(doc), stage(doc, 'T', blank(), bar(), same_frame=True),
                    sequence(doc, [blank(), bar()], same_frame=True)):
            self.assertEqual(out['status'], 'hold')
            self.assertIn('parting', out)
            self.assertNotIn('edge_plan', out)
            self.assertFalse(out.get('operations'))

    def test_signed_blade_reference_propagates_to_route_and_invalidates_wrong_edge(self):
        doc = profile()
        spec = dict(lengths={'sheet': [235, 235]}, pieces=3, projection=[78, 79],
                    kerf=[2, 2], face_loss=[.5, .5], min_grip=10, clearance=2,
                    axial=dict(basis='A', toward_bar='+Z',
                               cut=dict(station=[71.88, 72.12], reference='bar')))
        doc['stock']['s']['parting'] = spec
        good = review(doc)
        self.assertEqual(good['status'], 'review_only')
        self.assertEqual(good['parting']['separation']['cut_length'], ['69.88', '70.12'])
        spec['axial']['cut']['reference'] = 'piece'
        for out in (review(doc), stage(doc, 'T', blank(), bar(), same_frame=True),
                    sequence(doc, [blank(), bar()], same_frame=True)):
            self.assertEqual(out['status'], 'hold')
            self.assertEqual(out['parting']['checkpoints'][0]['kind'], 'declared_length')
            self.assertFalse(out.get('operations'))

    def test_bad_inputs_cannot_disappear_into_the_estimate(self):
        for key, values in dict(units=['inch'], pieces=[0, -1, True, 1.1],
                                initial_trim=[[-1, 0]], face_loss=[[-1, 2]],
                                kerf=[[0, 2], [2, 1]], min_grip=[0, -1, False],
                                clearance=[-.1], projection=[[0, 0]], lengths=[{}, [], {'': [1, 2]}],
                                cut_length=[[0, 1]], grip=[2]).items():
            for item in values:
                with self.assertRaises(ValueError):
                    parting(dict(example(), **{key: item}))
