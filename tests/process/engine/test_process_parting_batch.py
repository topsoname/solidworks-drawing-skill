"""Bar counts for one homogeneous lot. All examples use synthetic dimensions."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_parting import parting, plan


def material(n=19):
    return dict(units='mm', lengths={'card': [120, 120]}, cut_length=[9, 9],
                initial_trim=[2, 2], combined_loss=[1, 1],
                batch=dict(quantity=n, reserve_after_cut=18))


def setup(n=19):
    return dict(material(n), projection=[12, 12], min_grip=16, clearance=2)


def result(doc):
    return parting(doc)['by_source']['card']


class PartingBatch(TestCase):
    def test_last_bar_and_initial_trim_counted_once_each(self):
        doc = material(21)
        copy = deepcopy(doc)
        report = parting(doc)
        self.assertEqual(doc, copy)
        self.assertEqual(report['scope'], 'material_only')
        self.assertFalse(report['grip_checked'])
        self.assertFalse(report['released'])
        self.assertEqual(report['status'], 'review_only')
        row = report['by_source']['card']
        self.assertNotIn('setup_capacity', row)
        self.assertNotIn('last_grip_margin', row['last_bar'])
        self.assertEqual(row['guaranteed_count'], 10)
        self.assertEqual(row['preceding_full_bars'], 2)
        self.assertEqual(row['bars_required'], 3)
        self.assertEqual(row['full_bar'], dict(pieces=10, remnant=['18', '18']))
        self.assertEqual(row['last_bar'], dict(pieces=1, remnant=['108', '108']))
        self.assertEqual(row['total_remnant'], ['144', '144'])
        self.assertEqual(row['above_reserve'], ['90', '90'])
        split = dict(doc, face_loss=[.2, .2], kerf=[.8, .8])
        del split['combined_loss']
        self.assertEqual(parting(split), report)

    def test_tail_and_grip_can_use_the_same_material(self):
        doc = setup(20)
        report = parting(doc)
        self.assertEqual(report['scope'], 'axial_setup')
        self.assertTrue(report['grip_checked'])
        row = report['by_source']['card']
        self.assertEqual(row['last_bar'], row['full_bar'])
        self.assertEqual(row['last_bar']['last_grip_margin'], ['0', '0'])
        self.assertEqual(row['above_reserve'], ['0', '0'])
        self.assertEqual(row['bars_required'], 2)
        self.assertEqual(row['last_bar']['pieces'], 10)
        self.assertEqual(row['setup_capacity'], 10)
        self.assertEqual(row['material_capacity'], 10)
        self.assertEqual(result(dict(doc, min_grip='16.000000000000000001'))['bars_required'], 3)
        doc['batch']['reserve_after_cut'] = '18.000000000000000001'
        self.assertEqual(result(doc)['bars_required'], 3)

    def test_yield_and_extra_change_last_bar_despite_same_bar_count(self):
        doc = material(80)
        batch = doc['batch']
        batch['extra_percent'] = 10
        self.assertEqual(parting(doc)['planned_pieces'], 88)
        self.assertEqual(result(doc)['last_bar']['pieces'], 8)
        self.assertEqual(result(doc)['bars_required'], 9)
        del batch['extra_percent']
        batch['yield_percent'] = 90
        self.assertEqual(parting(doc)['planned_pieces'], 89)
        self.assertEqual(result(doc)['last_bar']['pieces'], 9)
        self.assertEqual(result(doc)['bars_required'], 9)
        batch['yield_percent'] = '99.999999999999999999'
        self.assertEqual(parting(doc)['planned_pieces'], 81)
        batch['yield_percent'] = 100
        self.assertEqual(parting(doc)['planned_pieces'], 80)
        del batch['yield_percent']
        batch['extra_percent'] = '0.000000000000000001'
        self.assertEqual(parting(doc)['planned_pieces'], 81)

    def test_conflict_per_source_and_known_available_stock(self):
        doc = material()
        doc['batch']['available_bars'] = 2
        self.assertEqual(parting(doc)['status'], 'review_only')
        doc['lengths']['bin'] = [119, 120]
        out = parting(doc)
        self.assertEqual(out['status'], 'hold')
        self.assertIn('不一致', out['reason'])
        self.assertEqual(out['by_source']['bin']['shortage_bars'], 1)
        self.assertEqual(out['by_source']['card']['shortage_bars'], 0)
        doc['batch']['available_bars'] = 0
        del doc['lengths']['bin']
        self.assertEqual(parting(doc)['status'], 'hold')
        self.assertEqual(result(doc)['shortage_bars'], 2)

    def test_no_guaranteed_piece_does_not_make_a_schedule(self):
        for changes in (dict(lengths={'card': [29, 30]}), dict(projection=[10, 12]),
                        dict(min_grip=107), dict(clearance=2.01), dict(initial_trim=[124, 127])):
            doc = dict(setup(1), **changes)
            row = result(doc)
            self.assertEqual(row['guaranteed_count'], 0)
            self.assertNotIn('last_bar', row)
            self.assertNotIn('bars_required', row)
            self.assertEqual(parting(doc)['status'], 'hold')
        doc = dict(setup(1), lengths={'card': [29, 29]}, projection=[10, 12])
        doc['batch']['reserve_after_cut'] = 0
        self.assertEqual(result(doc)['capacity_upper_bound'], 0)
        doc['lengths']['card'][1] = 30
        self.assertEqual(result(doc)['capacity_upper_bound'], 1)

    def test_counts_against_stepping_through_whole_bars(self):
        for raw, reserve, grip, reach in product(range(25, 128, 7), (0, 9, 23), (2, 13), (11, 13)):
            doc = dict(setup(17), lengths={'card': [raw, raw+1]}, combined_loss=[1, 2],
                       initial_trim=[1, 2], projection=[reach, reach+2], min_grip=grip)
            doc['batch']['reserve_after_cut'] = reserve
            cases = []
            for width, front, stick, trim in product((10, 11), range(reach, reach+3),
                                                    (raw, raw+1), (1, 2)):
                left = stick-trim
                n = 0
                while front >= width+2 and left >= grip+front and left-width >= reserve:
                    left -= width
                    n += 1
                cases.append(n)
            row = result(doc)
            self.assertEqual((row['guaranteed_count'], row['capacity_upper_bound']),
                             (min(cases), max(cases)))
            if min(cases):
                total = min(cases)*row['preceding_full_bars']+row['last_bar']['pieces']
                self.assertEqual(total, 17)
                self.assertGreaterEqual(int(row['above_reserve'][0]), 0)
                self.assertEqual(parting(doc)['status'], 'review_only')
        self.assertNotIn('full_bar', result(setup(1)))

    def test_malformed_conditions_not_accepted(self):
        for key in ('initial_trim', 'combined_loss', 'projection', 'min_grip', 'clearance',
                    'lengths', 'cut_length', 'units'):
            doc = setup()
            del doc[key]
            with self.assertRaises(ValueError):
                parting(doc)
        for key, vals in dict(quantity=[False, 1.2, 0], extra_percent=[-1, True, 'NaN'],
                              yield_percent=[-1, 0, 101], available_bars=[False, -1, 2.5],
                              reserve_after_cut=[-.1, True], extra=[1]).items():
            for val in vals:
                doc = material()
                doc['batch'][key] = val
                with self.assertRaises(ValueError):
                    parting(doc)
        for opts in (dict(kerf=[1, 1]), dict(face_loss=[0, 0]), dict(combined_loss=[0, 1]),
                     dict(initial_trim=[-1, 0]), dict(min_grip=0), dict(clearance=-1),
                     dict(batch=None), dict(batch={'quantity': 2}), dict(pieces=2),
                     dict(batch=dict(quantity=1, reserve_after_cut=0, yield_percent=90, extra_percent=0))):
            with self.assertRaises(ValueError):
                parting(dict(setup(), **opts))
        doc = material()
        del doc['combined_loss']
        for opts in (dict(kerf=[1, 1]), dict(face_loss=[0, 0]),
                     dict(kerf=[1, 1], face_loss=[-1, 0]), dict(kerf=[0, 1], face_loss=[0, 0])):
            with self.assertRaises(ValueError):
                parting(dict(doc, **opts))

    def test_batch_cannot_be_substituted_for_single_part_setup(self):
        doc = setup()
        del doc['units']
        length = doc.pop('cut_length')
        with self.assertRaises(ValueError):
            plan(doc, length)
