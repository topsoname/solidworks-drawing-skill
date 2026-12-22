"""Wall stock bounds concern finite in-cut traces, not a bounding box or a program."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def wall(plane=0, span=(0, 24), stock=(0, 0), normal='+Y'):
    return dict(normal=normal, plane=plane, span=list(span), stock=list(stock))


def check(*paths, spec=None, diameter=(10, 10), offset=0):
    return dict(method='wall_pass', basis='synthetic paths', at_z=-3,
                diameter=list(diameter), max_offset=offset, paths=list(paths),
                walls={'outer': spec or wall()})


def detail(*args, **kwargs):
    return recheck(check(*args, **kwargs))['walls']['outer']


class WallPassTests(TestCase):
    def test_touch_at_maximum_radius_and_inward_worst_position(self):
        d = check([[-1, 5.5], [28, 5.5]], spec=wall(stock=(.45, .55)),
                  diameter=(9.94, 10.06), offset=.02)
        before = deepcopy(d)
        out = recheck(d)
        self.assertEqual(d, before)
        self.assertEqual(out, recheck(d))
        self.assertEqual(out['status'], 'review_only')
        self.assertFalse(out['approved'] or out['released'] or out['applied'])
        row = out['walls']['outer']
        self.assertEqual(row['nearest']['distance'], ['5.05']*2)
        self.assertEqual(row['covered'], [['0', '24']])
        self.assertEqual(row['issues'], [])

    def test_both_limits_can_fail_independently(self):
        options = dict(spec=wall(stock=(.45, .55)), diameter=(9.94, 10.06), offset=.02)
        for y, issue in (('5.499999999999999999', 'keep_at_risk'),
                         ('5.500000000000000001', 'reach_unverified')):
            with self.subTest(y=y):
                self.assertEqual(detail([[0, y], [24, y]], **options)['issues'], [issue])

    def test_axes_and_material_side(self):
        for normal, sign in (('+Y', 1), ('-Y', -1), ('-X', -1), ('+X', 1)):
            with self.subTest(normal=normal):
                spec = wall(12, (-11, 8), (1, 1), normal)
                path = [[v, 12+sign*6] for v in (8, -11)]
                if normal[1] == 'X':
                    path = [p[::-1] for p in path]
                r = detail(path, spec=spec)
                self.assertEqual(r['issues'], [])
                self.assertEqual(r['keep'], str(12+sign))
                self.assertEqual(r['reach'], r['keep'])
        self.assertEqual(detail([[0, -5], [24, -5]])['issues'], ['reach_unverified'])

    def test_false_join_and_missing_final_edge(self):
        a = [[0, 5], [11, 5]]
        b = [[12, 5], [24, 5]]
        self.assertEqual(detail(a, b)['unverified'], [['11', '12']])
        self.assertEqual(detail(a+b)['issues'], [])
        path = [[0, 5], [0, 10], [24, 10], [24, 5]]
        row = detail(path)
        self.assertEqual(row['unverified'], [['0', '24']])
        self.assertEqual(row['covered'], [['0', '0'], ['24', '24']])
        self.assertEqual(detail(path+[path[0]])['issues'], [])

    def test_exact_end_caps_and_overlap_at_one_point(self):
        p = wall(span=(0, 18), stock=(0, 1))
        left, right = [[3, 5], [6, 5]], [[12, 5], [15, 5]]
        self.assertEqual(detail(left, right, spec=p)['covered'], [['0', '18']])
        right[0][0] = 12.01
        self.assertEqual(detail(left, right, spec=p)['unverified'], [['9', '9.01']])

    def test_sloped_side_not_just_end_caps(self):
        # x=5, y=1 and x=13, y=7 relative to the reach line. The nearest
        # foot for x=12 is interior, and its distance is exactly 5.
        path = [[5, 6], [13, 12]]
        p = wall(span=(1, 13), stock=(0, 5))
        for order in (path, path[::-1]):
            r = detail(order, spec=p)
            self.assertEqual(r['covered'], [['1', '12']])
            self.assertEqual(r['unverified'], [['12', '13']])

    def test_sloped_keep_crossing_and_endpoints(self):
        r = detail([[-10, -7], [34, 7]])
        self.assertEqual(r['nearest']['distance'], ['0', '0'])
        self.assertIn('keep_at_risk', r['issues'])
        p = [[-3, 4], [-3, 12]]
        self.assertEqual(detail(p)['nearest']['distance'], ['5', '5'])
        self.assertEqual(detail(p)['issues'], ['reach_unverified'])
        p[0][0] = -2.99999
        self.assertIn('keep_at_risk', detail(p)['issues'])

    def test_gaps_below_one_micron_are_not_clamped(self):
        r = detail([[0, 5], [4, 5]], [['4.0000000000001', 5], [25, 5]])
        self.assertEqual(r['unverified'], [['4', '4.0000000000001']])

    def test_irrational_bounds_round_inward(self):
        p = wall(span=(-10, 10), stock=(0, 3))
        r = detail([[0, 5], [0, 8]], spec=p)
        lo, hi = map(float, r['covered'][0])
        self.assertEqual(lo, -hi)
        self.assertLessEqual(hi**2, 21)
        self.assertAlmostEqual(hi**2, 21, places=9)

    def test_path_indices_and_missing_end_before_retract(self):
        a = check([[-5, -5], [-5, 25], [35, 25], [35, -5]])
        a['walls'] = dict(left=wall(0, (0, 20), normal='-X'),
                          right=wall(30, (0, 20), normal='+X'),
                          top=wall(20, (0, 30)), bottom=wall(0, (0, 30), normal='-Y'))
        out = recheck(a)
        self.assertEqual(out['status'], 'hold')
        self.assertEqual(out['unresolved'], ['bottom'])
        self.assertEqual(out['walls']['right']['nearest']['segments'], [[1, 2], [1, 3]])
        self.assertEqual(out['walls']['right']['contributors'], [[1, 3]])
        a['paths'].append([[31, -5], [-3, -5]])
        self.assertEqual(recheck(a)['status'], 'review_only')

    def test_malformed_evidence(self):
        d = check([[0, 5], [24, 5]])
        for patch in (dict(at_z=False), dict(basis=''), dict(diameter=[0, 2]),
                      dict(max_offset=5), dict(max_offset=-1), dict(paths=[]),
                      dict(paths=[[[0, 5]]]), dict(paths=[[[0, 5], [0, 5]]]),
                      dict(paths=[[[0, 5, 0], [4, 5]]]), dict(walls={}),
                      dict(walls={'': wall()}), dict(walls={'A': wall(span=(5, 5))}),
                      dict(walls={'A': wall(normal='Z')}), dict(walls={'A': wall(stock=(-1, 2))}),
                      dict(allow=True)):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                recheck(dict(d, **patch))
