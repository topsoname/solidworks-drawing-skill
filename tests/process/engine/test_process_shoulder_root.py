from copy import deepcopy
from decimal import Decimal
from unittest import TestCase

from process_allowance import allowance


def sample(**changes):
    p = dict(kind='shoulder_root', units='mm', basis='synthetic',
             surface='outer', face_normal='+Z', max_axis_shift_mm=0, stock_mm=[0.3, 0.5])
    for key, d, z in (('rough', 30.6, 0.4), ('finish', 30, 0)):
        p[key] = dict(seat_mm=[d, d], shoulder_mm=[42, 42], face_z_mm=[z, z],
                      length_mm=[20, 20], radius_mm=[0.5, 0.5])
    p.update(changes)
    return p


def table(**changes):
    t = dict(maker='example', designation='A', basis='sample', radius_max_mm=0.5,
             shoulder_min_mm=42, shoulder_max_mm=43)
    t.update(changes)
    return t


class ShoulderRootTests(TestCase):
    def test_extrema_and_rerun(self):
        p = sample()
        old = deepcopy(p)
        r = allowance(p)
        self.assertEqual(old, p)
        self.assertEqual(r, allowance(p))
        self.assertEqual(r['status'], 'review_only')
        self.assertFalse(r['applied'] or r['approved'] or r['released'])
        self.assertEqual(r['minimum']['stock_mm'], ['0.3']*2)
        self.assertEqual(r['minimum']['region'], 'seat')
        self.assertEqual(r['maximum']['stock_mm'], ['0.5']*2)
        self.assertEqual(r['maximum']['region'], 'arc')
        self.assertEqual(r['maximum']['normal_ratio'], ['0.4', '0.3'])
        self.assertNotIn('catalog', r)

    def test_arc_can_lose_stock_despite_positive_straight_margins(self):
        p = sample()
        p['finish']['radius_mm'] = [2, 2]
        r = allowance(p)
        self.assertEqual(r['issues'], ['stock_min'])
        self.assertEqual(r['status'], 'hold')
        self.assertEqual(r['axial_mm'], ['0.4']*2)
        self.assertEqual(r['radial_mm'], ['0.3']*2)
        self.assertEqual(r['maximum']['region'], 'face')
        self.assertEqual(r['minimum']['normal_ratio'], ['1.1', '1.2'])
        lo, hi = map(Decimal, r['minimum']['stock_mm'])
        expected = Decimal('1.5')-Decimal('2.65').sqrt()
        self.assertLess(lo, expected)
        self.assertGreater(hi, expected)
        self.assertLess(hi, Decimal('-0.127'))

    def test_inner_reversed_and_wrong_side(self):
        p = sample(surface='inner', face_normal='-Z')
        for k in ('rough', 'finish'):
            p[k]['shoulder_mm'] = [22, 22]
        p['rough'].update(seat_mm=[29.4, 29.4], face_z_mm=[-0.4, -0.4])
        r = allowance(p)
        self.assertEqual(r['issues'], [])
        self.assertEqual(r['minimum'], allowance(sample())['minimum'])
        self.assertEqual(r['maximum'], allowance(sample())['maximum'])
        p['face_normal'] = '+Z'
        self.assertEqual(allowance(p)['minimum']['stock_mm'], ['-0.4']*2)
        p['rough']['seat_mm'] = [30.6, 30.6]
        self.assertEqual(allowance(p)['minimum']['stock_mm'], ['-0.5']*2)

    def test_radius_difference_exact_boundary_and_mixed_sign(self):
        p = sample(stock_mm=[0, 0.5])
        p['rough'].update(radius_mm=[0, 0], face_z_mm=[0.2, 0.2], seat_mm=[30.2, 30.2])
        r = allowance(p)
        self.assertEqual(r['minimum']['stock_mm'], ['0']*2)
        self.assertTrue(r['minimum']['meets'])
        self.assertEqual(r['maximum']['stock_mm'], ['0.2']*2)
        p['stock_mm'][0] = '0.000000000000000001'
        self.assertEqual(allowance(p)['issues'], ['stock_min'])
        p['rough']['seat_mm'] = [31.4, 31.4]
        r = allowance(p)
        self.assertEqual(r['minimum']['region'], 'face')
        self.assertEqual(r['maximum']['region'], 'seat')
        self.assertEqual(r['issues'], ['stock_max'])

    def test_exact_limit_inside_display_enclosure(self):
        p = sample(stock_mm=[0, '0.565685424949238019'])
        p['rough']['seat_mm'] = [30.8, 30.8]
        self.assertEqual(allowance(p)['issues'], ['stock_max'])
        p['stock_mm'][1] = '0.565685424949238020'
        self.assertEqual(allowance(p)['issues'], [])
        p['rough']['seat_mm'] = [30.2, 30.2]
        p['rough']['face_z_mm'] = [0.1, 0.1]
        p['finish']['radius_mm'] = [0.8, 0.8]
        p['stock_mm'][0] = '0.017157287525380990'
        self.assertEqual(allowance(p)['issues'], [])
        p['stock_mm'][0] = '0.017157287525380991'
        self.assertEqual(allowance(p)['issues'], ['stock_min'])

    def test_intervals_and_rechucking(self):
        p = sample(max_axis_shift_mm=0.06)
        p['rough'].update(face_z_mm=[0.35, 0.45], seat_mm=[30.5, 30.7], radius_mm=[0.4, 0.7])
        p['finish'].update(face_z_mm=[-0.05, 0.05], seat_mm=[29.9, 30.1], radius_mm=[0.3, 0.8])
        r = allowance(p)
        self.assertEqual(r['issues'], ['stock_min', 'stock_max'])
        self.assertEqual(r['axial_mm'], ['0.3', '0.5'])
        self.assertEqual(r['radial_mm'], ['0.14', '0.46'])
        self.assertEqual(r['minimum']['radius_change_mm'], '-0.4')
        self.assertEqual(r['maximum']['radius_change_mm'], '0.4')
        self.assertEqual(r['common_axial_min_mm'], '18.8')
        self.assertEqual(r['common_radial_min_mm'], '4.89')

    def test_no_shared_lands(self):
        for key, field, value in (('finish', 'length_mm', 0.9),
                                  ('rough', 'length_mm', 0.5),
                                  ('finish', 'shoulder_mm', 31.6),
                                  ('rough', 'shoulder_mm', 31.6)):
            p = sample()
            p[key][field] = [value]*2
            with self.subTest(key=key, field=field):
                r = allowance(p)
                self.assertEqual(r['issues'], ['tangent_extent'])
                self.assertNotIn('minimum', r)
                self.assertNotIn('maximum', r)

    def test_table_checks_finish_only(self):
        p = sample(catalog=table())
        p['rough'].update(shoulder_mm=[44, 45], radius_mm=[0.6, 0.6])
        p['stock_mm'][1] = 1
        r = allowance(p)
        self.assertEqual(r['issues'], [])
        self.assertEqual(r['catalog']['margins_mm']['radius_max'], '0')
        p['finish'].update(shoulder_mm=[41.9, 43.2], radius_mm=[0.5, 0.55])
        r = allowance(p)
        self.assertEqual(r['issues'], ['catalog'])
        self.assertEqual(r['catalog']['issues'], ['radius_max', 'shoulder_min', 'shoulder_max'])
        self.assertEqual(r['catalog']['margins_mm'],
                         dict(radius_max='-0.05', shoulder_min='-0.1', shoulder_max='-0.2'))

    def test_inner_table_requires_upper_limit(self):
        p = sample(surface='inner', catalog=table(shoulder_max_mm=22))
        del p['catalog']['shoulder_min_mm']
        for k in ('rough', 'finish'):
            p[k]['shoulder_mm'] = [22, 22.3]
        p['rough']['seat_mm'] = [29.4, 29.4]
        r = allowance(p)
        self.assertEqual(r['issues'], ['catalog'])
        self.assertEqual(r['catalog']['issues'], ['shoulder_max'])
        p['catalog']['shoulder_min_mm'] = 21
        del p['catalog']['shoulder_max_mm']
        with self.assertRaises(ValueError):
            allowance(p)

    def test_invalid_input(self):
        for changes in (dict(units='cm'), dict(surface='shaft'), dict(extra=1),
                        dict(face_normal='Z'), dict(max_axis_shift_mm=-1), dict(basis=''),
                        dict(max_axis_shift_mm=16), dict(stock_mm=[-1, 1]),
                        dict(catalog=table(shoulder_min_mm=44)),
                        dict(catalog=table(radius_max_mm=-1)), dict(catalog=table(basis=''))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                allowance(sample(**changes))
        for key, value in (('seat_mm', [42, 43]), ('length_mm', [0, 10]),
                           ('radius_mm', [-1, 3]), ('face_z_mm', [2, 1])):
            p = sample()
            p['rough'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                allowance(p)
