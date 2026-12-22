"""Check the actual intersection of work and receiver at part transfer."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_parting import parting


def example():
    return dict(units='mm', cut_length=[40, 40], pickup=dict(
        basis='setup-2', nose_gap=[20, 21], cut_offset=[4, 4],
        min_face_gap=2, insert_limit=25, min_grip=6.95, min_ratio=.7,
        land={'feature': 'J1', 'from': 'tip', 'offset': [10, 10],
              'length': [12, 12], 'diameter': [9.9, 10]},
        jaw=dict(lead_in=[2, 2], width=[8, 8], od_range=[9.9, 10.1])))


class Pickup(TestCase):
    def test_insertion_and_width_and_required_contact_are_different(self):
        data = example()
        saved = deepcopy(data)
        row = parting(data)
        self.assertEqual(data, saved)
        self.assertEqual(row['status'], 'review_only')
        self.assertFalse(row['released'])
        self.assertEqual(row['face_gap'], ['16', '17'])
        self.assertEqual(row['insertion'], ['23', '24'])
        self.assertEqual(row['contact_length'], ['8', '8'])
        self.assertEqual(row['required_contact'], ['6.95', '7'])
        self.assertEqual(row['margin'], ['1', '1.05'])
        self.assertEqual(row['nose_gap_window'], ['19', '25'])

    def test_both_ends_can_miss_peak(self):
        data = example()
        spec = data['pickup']
        spec['nose_gap'] = [17, 27]
        row = parting(data)
        self.assertEqual(row['contact_length'], ['5', '8'])
        self.assertEqual(row['status'], 'hold')
        for issue in ('过浅', '过深', '插入上限'):
            self.assertIn(issue, row['reason'])
        for gap in (19, 25):
            spec['nose_gap'] = [gap, gap]
            row = parting(data)
            self.assertEqual(row['status'], 'review_only')
            self.assertEqual(row['contact_length'], ['7', '7'])
        for gap in ('18.99999999999999999', '25.00000000000000001'):
            spec['nose_gap'] = [gap, gap]
            self.assertEqual(parting(data)['status'], 'hold')

    def test_cut_datum_removes_total_length_from_contact(self):
        data = example()
        spec = data['pickup']
        data['cut_length'] = [38, 42]
        spec.update(nose_gap=[24, 24], insert_limit=30)
        self.assertEqual(parting(data)['contact_length'], ['6', '8'])
        spec['land'].update({'from': 'cut', 'offset': [18, 18]})
        row = parting(data)
        self.assertEqual(row['insertion'], ['18', '22'])
        self.assertEqual(row['contact_length'], ['8', '8'])
        self.assertEqual(row['status'], 'review_only')
        spec['land']['length'] = [11, 13]
        self.assertEqual(parting(data)['contact_length'], ['7', '8'])

    def test_only_one_threshold_is_needed_and_no_ratio_is_inferred(self):
        data = example()
        spec = data['pickup']
        del spec['min_ratio']
        self.assertEqual(parting(data)['required_contact'], ['6.95', '6.95'])
        del spec['min_grip']
        with self.assertRaises(ValueError):
            parting(data)
        spec['min_ratio'] = '.81'
        row = parting(data)
        self.assertIsNone(row['nose_gap_window'])
        self.assertIn('接触带过短', row['reason'])
        self.assertEqual(row['margin'], ['-0.1', '-0.019'])

    def test_wrong_diameter_or_short_land_or_no_shared_window(self):
        for field, value, expected in (
                ('diameter', [9.8, 10], '认可范围'),
                ('length', [6.5, 12], '自身长度'),
                ('offset', [0, 21], '过浅')):
            data = example()
            data['pickup']['land'][field] = value
            row = parting(data)
            self.assertIsNone(row['nose_gap_window'])
            self.assertIn(expected, row['reason'])
            self.assertEqual(row['status'], 'hold')
        data = example()
        data['pickup']['min_face_gap'] = 17
        row = parting(data)
        self.assertEqual(row['nose_gap_window'], ['21', '25'])
        self.assertEqual(row['contact_length'], ['8', '8'])
        self.assertIn('最小间隙', row['reason'])

    def test_separated_contact_bands_and_no_insertion(self):
        for g in (5, 12, 32, 46):
            data = example()
            data['pickup']['nose_gap'] = [g, g]
            row = parting(data)
            self.assertEqual(row['contact_length'], ['0', '0'])
            self.assertEqual(row['status'], 'hold')
        self.assertEqual(row['insertion'], ['-2', '-2'])

    def test_zero_lower_bound_does_not_allow_coincident_noses(self):
        data = example()
        spec = data['pickup']
        spec.update(cut_offset=[0, 0], min_face_gap=0, insert_limit=45)
        spec['jaw']['width'] = [45, 45]
        row = parting(data)
        self.assertEqual(row['nose_gap_window'], ['0', '21'])
        self.assertTrue(row['nose_gap_lower_open'])
        spec['nose_gap'] = [0, 0]
        with self.assertRaises(ValueError):
            parting(data)

    def test_ranges_against_direct_interval_intersection(self):
        for origin in ('tip', 'cut'):
            data = example()
            p = data['pickup']
            data['cut_length'] = [39, 41]
            p.update(nose_gap=[17, 23], cut_offset=[2, 3])
            p['land'].update({'from': origin, 'offset': [12, 13], 'length': [10, 12]})
            p['jaw'].update(lead_in=[1, 2], width=[7, 9])
            lengths = []
            for n, g, c, a, j, s, w in product(
                    range(39, 42), range(17, 24), (2, 3), (12, 13), range(10, 13),
                    (1, 2), range(7, 10)):
                start = c+a if origin == 'cut' else c+n-a-j
                lengths.append(max(0, min(start+j, g+s+w)-max(start, g+s)))
            self.assertEqual(parting(data)['contact_length'], [str(min(lengths)), str(max(lengths))])

    def test_strict_input_and_mode_separation(self):
        for location, field, value in [
                ('', 'units', 'in'), ('', 'cut_length', [20, 22]),
                ('', 'pieces', 1), ('', 'batch', {}), ('', 'kerf', [3, 3]),
                ('pickup', 'basis', ' '), ('pickup', 'kerf', [3, 3]),
                ('pickup', 'min_ratio', 0), ('pickup', 'min_grip', -1),
                ('pickup', 'insert_limit', False), ('pickup', 'min_face_gap', -1),
                ('pickup', 'cut_offset', [-1, 0]), ('pickup', 'nose_gap', [1, 0]),
                ('land', 'from', 'stock'), ('land', 'length', [0, 0]),
                ('land', 'offset', [-1, 3]), ('land', 'feature', 'X '),
                ('land', 'diameter', ['NaN', 20]), ('jaw', 'lead_in', [-2, 3]),
                ('jaw', 'width', [0, 12]), ('jaw', 'od_range', [9.9, 9.8])]:
            with self.subTest(location=location, field=field):
                data = example()
                obj = data if not location else (data['pickup'] if location == 'pickup'
                                                  else data['pickup'][location])
                obj[field] = value
                with self.assertRaises(ValueError):
                    parting(data)
