"""Full rectangular blank checks. All dimensions are synthetic."""
from copy import deepcopy
from itertools import permutations, product
from unittest import TestCase

from process_allowance import allowance


def box(s=(60, 40, 24), t=(58, 37, 20), order='XYZ', **extra):
    def widths(values):
        return {k: v if isinstance(v, list) else [v, v] for k, v in zip('XYZ', values)}
    return dict(kind='block', units='mm', stock_mm=widths(s), target_mm=widths(t),
                stock_axes=order, **extra)


def cuts(mode='individual', minus=(1, 2), plus=(0, 1)):
    return dict(mode=mode, minus_mm=list(minus), plus_mm=list(plus))


class BlockTests(TestCase):
    def test_separate_geometry_from_face_requirements(self):
        data = box(t=(60, 40, 24))
        snapshot = deepcopy(data)
        r = allowance(data)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['axes']['Z']['total_mm'], ['0', '0'])
        self.assertEqual(r['unchecked_cuts'], list('XYZ'))
        self.assertFalse(r['approved'] or r['released'] or r['applied'])
        self.assertEqual(data, snapshot)
        data['cuts'] = {'Y': cuts()}
        r = allowance(data)
        self.assertEqual(r['status'], 'hold')
        self.assertIn(dict(axis='Y', kind='below_minimum_cut'), r['issues'])
        self.assertEqual(r['size_only_orders'], ['XYZ'])
        self.assertFalse(r['rotation_exclusions'])

    def test_each_explicit_order_uses_target_labels(self):
        for q in permutations('XYZ'):
            order = ''.join(q)
            size = dict(X=90, Y=50, Z=30)
            data = box(tuple(size.values()), [size[k]-i for i, k in enumerate(q, 1)],
                       order, cuts={'Y': cuts('fixed_minus', (2, 2), (0, 0))})
            r = allowance(data)
            self.assertFalse(r['issues'])
            self.assertEqual(r['size_only_orders'], [order])
            self.assertEqual(r['axes']['Y']['stock_axis'], q[1])
            self.assertEqual(r['axes']['Y']['allocation']['fixed_minus_mm'], ['2', '2'])
            self.assertEqual(r['axes']['Z']['total_mm'], ['3', '3'])
            if order != 'XYZ':
                wrong = allowance(dict(data, stock_axes='XYZ'))
                self.assertEqual(wrong['status'], 'hold')
                self.assertEqual(wrong['stock_axes'], 'XYZ')
                self.assertEqual(wrong['size_only_orders'], [order])

    def test_rotation_certificates_do_not_assert_sufficiency(self):
        for key, s, t in [
                ('minimum_width', (100, 60, 10), (45, 35, 11)),
                ('diagonal', (30, 30, 30), (55, 4, 4)),
                ('volume', (100, 20, 20), (60, 50, 18))]:
            with self.subTest(key=key):
                r = allowance(box(s, t))
                self.assertEqual(r['rotation_exclusions'], [key])
                self.assertEqual(r['size_only_orders'], [])
        r = allowance(box((50, 50, 16), (54, 5, 5)))
        self.assertFalse(r['size_only_orders'] or r['rotation_exclusions'])
        self.assertEqual(r['status'], 'hold')

    def test_independent_limits_and_exact_touch(self):
        r = allowance(box(([58, 60], 40, 24), ([58, 61], 37, 20)))
        self.assertEqual(r['axes']['X']['total_mm'], ['-3', '2'])
        self.assertEqual(r['issues'], [dict(axis='X', kind='possible_shortage')])
        self.assertFalse(r['rotation_exclusions'])
        r = allowance(box(([58, 60], 40, 24), (60, 37, 20)))
        self.assertEqual(r['issues'][0]['kind'], 'possible_shortage')
        r = allowance(box(([58, 60], 40, 24), ('60.000000000000000001', 37, 20)))
        self.assertEqual(r['issues'][0]['kind'], 'too_small')
        self.assertEqual(r['axes']['X']['total_mm'][1], '-0.000000000000000001')

    def test_shared_depth_is_stricter_than_individual(self):
        data = box(([59, 61], 40, 24), cuts={'X': cuts()})
        result = allowance(data)
        self.assertFalse(result['issues'])
        a = result['axes']['X']['allocation']
        self.assertIsNone(a['fixed_minus_mm'])
        self.assertIsNone(a['fixed_plus_mm'])
        for mode in ('fixed_minus', 'fixed_plus'):
            data['cuts']['X']['mode'] = mode
            self.assertEqual(allowance(data)['issues'], [dict(axis='X', kind='no_common_cut')])

    def test_cut_bounds_and_both_directions(self):
        data = box(([58.9, 61.1], 40, 24), cuts={'X': cuts('fixed_plus')})
        r = allowance(data)
        self.assertEqual([i['kind'] for i in r['issues']], ['below_minimum_cut', 'above_maximum_cut'])
        self.assertEqual(r['axes']['X']['allocation']['capacity_remaining_mm'], '-0.1')
        data['stock_mm']['X'] = [59, 60]
        for mode in ('fixed_minus', 'fixed_plus'):
            data['cuts']['X']['mode'] = mode
            r = allowance(data)
            self.assertFalse(r['issues'])
            a = r['axes']['X']['allocation']
            self.assertEqual(a['fixed_minus_mm'], ['1', '1'])
            self.assertEqual(a['fixed_plus_mm'], ['0', '0'])

    def test_small_integer_oracle(self):
        for m, p, low, extra in product(range(3), range(3), range(4), range(3)):
            possible = [(a, b) for a in range(1, 2+m) for b in range(p+1)]
            totals = range(low, low+extra+1)
            fixed = [[x for x in sorted({ab[i] for ab in possible})
                      if all(any(ab[i] == x and sum(ab) == d for ab in possible) for d in totals)]
                     for i in (0, 1)]
            flags = [all(any(sum(ab) == d for ab in possible) for d in totals), *map(bool, fixed)]
            for ok, mode in zip(flags, ('individual', 'fixed_minus', 'fixed_plus')):
                r = allowance(box(([58+low, 58+low+extra], 40, 24),
                                  cuts={'X': cuts(mode, (1, 1+m), (0, p))}))
                self.assertEqual(r['status'] == 'review_only', ok)
                for key, values in zip(('fixed_minus_mm', 'fixed_plus_mm'), fixed):
                    expected = [str(min(values)), str(max(values))] if values else None
                    self.assertEqual(r['axes']['X']['allocation'][key], expected)

    def test_strict_scope(self):
        for patch in [dict(stock_axes=x) for x in ('XXY', 'YzX', ' YZX', [], None)] + [
                dict(units='cm'), dict(stock_mm={}), dict(target_mm=[28, 22, 26]),
                dict(cuts={'A': cuts()}), dict(cuts={}), dict(cuts={'X': cuts('auto')}),
                dict(cuts={'Y': cuts(minus=(-1, 0))}), dict(cuts={'Z': cuts(plus=(2, 1))}),
                dict(cuts={'X': dict(cuts(), fixed=True)}), dict(cuts={'X': dict(plus_mm=[1, 1])}),
                dict(extrapolate=True), dict(stock_mm=box(s=(True, 40, 24))['stock_mm']),
                dict(target_mm=box(t=([0, 1], 37, 20))['target_mm'])]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                allowance(dict(box(), **patch))
        with self.assertRaises(ValueError):
            allowance(box(), source={})
