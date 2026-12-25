"""A reflected symmetric part can have the right number and the wrong datum."""
from copy import deepcopy
from itertools import permutations, product
from unittest import TestCase

from process_blank_check import sheet
from process_blank_review import blank_review
from process_open_slots import openings
from process_slot_scheme import dimension_scheme, verify_datums
from test_process_blank_review import sample
from test_process_open_slots import solid


def recipe(**kwargs):
    return dict(dict(origin='-X', row='+Y', positioning='chain'), **kwargs)


class MeasuredScheme(TestCase):
    def test_axes_signs_and_common_datum(self):
        for perm in permutations(range(3)):
            for signs in product((1, -1), repeat=3):
                def rotate(p):
                    return [s*p[j] for j, s in zip(perm, signs)]
                u, v, z = (perm.index(i) for i in range(3))
                stock = sheet(solid(count=3, h=3., radius=5., depth=21., c=1.5,
                                    transform=rotate), '+'+'XYZ'[z])
                shape = openings(stock)
                for end, mode in product('+-', ('common', 'chain')):
                    spec = recipe(origin=end+'XYZ'[u], positioning=mode,
                                  row=('+' if signs[v] == 1 else '-')+'XYZ'[v])
                    p = dimension_scheme(stock, shape, spec)
                    self.assertEqual(p['order'], [0,1,2] if end == '-' else [2,1,0])
                    self.assertEqual(p['common_chamfer_mm'], 1.5)
                    self.assertEqual([v['value_mm'] for v in p['controls']],
                                     [84.,38.,3.,17.,18.,*([24.,24.] if mode == 'chain' else [42.,66.]),
                                      10.,5.])
                    self.assertEqual([v.get('quantity') for v in p['controls'][-2:]], [3,3])

    def test_different_widths_are_not_one_family(self):
        # Only exercise the grouping function here, not an alleged CAD contour.
        stock = sheet(solid(count=4), '+Z')
        shape = openings(stock)
        shape['slots'][2].update(width=9.,radius=4.5)
        p = dimension_scheme(stock, shape, recipe())
        grouped = [v for v in p['controls'] if 'members' in v]
        self.assertEqual([v['quantity'] for v in grouped], [3,3,1,1])
        self.assertEqual(grouped[0]['members'], [0,1,3])
        self.assertEqual(grouped[-1]['members'], [2])

    def test_reflection_keeps_the_value_but_changes_the_origin(self):
        for scale in (.5, 1., 2.):
            good = blank_review(dict(sample(scale), datums=recipe()))
            self.assertTrue(good['complete'])
            self.assertEqual(good['path']['joints'][0]['separation_mm'], 0.)
            for opt in [dict(origin='+X'), dict(row='-Y'), dict(positioning='common')]:
                bad = blank_review(dict(sample(scale), datums=recipe(**opt)))
                self.assertEqual(bad['status'], 'hold')
                problem, = bad['checkpoints']
                self.assertEqual(problem['kind'], 'slot_datum')
                if 'origin' in opt:
                    self.assertEqual(problem['expected'][0]['value_mm'], problem['observed'][0]['value'])

    def test_chain_does_not_follow_text_height(self):
        p = sample()
        draw = p['drawing']
        mark = draw['display']['pitch']['dd']
        for q in mark['arrows']:
            q[1] += .004
        record, = [q for q in draw['proof']['records'] if q['name'] == 'pitch']
        points = {id(v):v for line in record['lines'] for v in line}
        for pt in points.values():
            if pt[1] == 76.:
                pt[1] += 4.
        mark['segs'] = [[*a,0.,*b,0.] for a,b in record['lines']]
        out = blank_review(dict(p, datums=recipe()))
        problem, = out['checkpoints']
        self.assertEqual(problem['kind'], 'slot_chain_break')
        self.assertEqual(problem['separation_mm'], 4.)

    def test_order_of_sources_is_irrelevant(self):
        a = blank_review(sample())
        stock = sheet(solid(), '+Z')
        b = dimension_scheme(stock, openings(stock), recipe())
        rows = deepcopy(a['controls'][::-1])
        for row in rows:
            row['tips'].reverse()
            if 'slots' in row:
                row['slots'].reverse()
        self.assertTrue(verify_datums(b, rows)['complete'])
        for x in [dict(origin='-Z'), dict(row='+X'), dict(positioning='automatic'), dict(inferred=True)]:
            with self.assertRaises(ValueError):
                dimension_scheme(stock, openings(stock), recipe(**x))
