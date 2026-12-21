"""Angular stations measured from the real axis as seen from the selected entry."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from math import cos, pi, radians, sin
from unittest import TestCase

from process_indexing import moves, stations
from process_index_view import capture, on_paper
from process_projection import DIRECTIONS, frames, vector
from process_route import review
from process_stage import stage
from .test_process_compare import bore
from .test_process_route import drill, op, route
from .test_process_stage import plate


def pattern(count=6):
    return dict(count=count, first='p0', zero='+X', start_deg=0, sense='ccw',
                diameter=[119.999, 120.001], max_error_deg=.01)


def grouped():
    steps = [drill('p'+str(i), xy) for i, xy in enumerate([[15, 0], [0, 15], [-15, 0], [0, -15]])]
    group = dict(members=['p2', 'p0', 'p3', 'p1'], axis='h', tolerance=.001,
                 indexing=dict(pattern(4), diameter=[29.999, 30.001]))
    d = route(op('datum', drill()), op('bolt', *steps, groups=[group]))
    d['planes'] = dict(base='-Z', top='+Z', side='-X', tab='+X')
    d['stock']['top']['size'] = [10, 10]
    return d


def model(xy):
    holes = []
    for x, y in xy:
        c = bore(4.875, x)
        c['code'][2][1] += y
        c['code'][2][4] += y
        c['props'][1] = y
        holes.append(c)
    return plate(bore(4.875), *holes)


class MachineTests(TestCase):
    def test_only_exact_hole_intervals_and_whole_turns(self):
        head = dict(ratio=40, zeroed_at='first', circles=[15, 16, 17, 18, 19, 20, 21, 23, 27, 29, 31, 33])
        p = moves(head, 28, 0)
        self.assertEqual(p['step_turns'], 1)
        self.assertEqual(p['step_fraction'], '3/7')
        self.assertEqual(p['choices'], [dict(circle=21, first_spaces=0, step_spaces=9)])
        with self.assertRaisesRegex(ValueError, '整孔距'):
            moves(head, 52, 0)
        p = moves(dict(head, circles=[39]), 52, 0)
        self.assertEqual(p['choices'][0]['step_spaces'], 30)
        p = moves(dict(head, circles=[]), 5, 12)
        self.assertEqual(p['step_turns'], 8)
        self.assertEqual(p['choices'], [])

    def test_start_angle_and_repeat_must_work_on_one_available_circle(self):
        head = dict(ratio=40, zeroed_at='zero', circles=[15, 28])
        with self.assertRaisesRegex(ValueError, '同一孔圈'):
            moves(head, 28, 12)
        p = moves(dict(head, circles=[28, 15, 21]), 28, 12)
        self.assertEqual(p['first_turns'], 1)
        self.assertEqual(p['first_fraction'], '1/3')
        self.assertEqual(p['choices'], [dict(circle=21, first_spaces=7, step_spaces=9)])
        p = moves(dict(head, zeroed_at='first'), 28, 12)
        self.assertEqual(p['choices'][0]['circle'], 28)
        self.assertEqual(p['choices'][0]['first_spaces'], 0)

    def test_direct_plate_and_invalid_combinations(self):
        plate = dict(direct=24, zeroed_at='zero')
        self.assertEqual(moves(plate, 6, 15),
                         dict(method='direct', zeroed_at='zero', circle=24, first_spaces=1, step_spaces=4))
        for changes, count, start in [({}, 5, 0), ({}, 6, 6), (dict(ratio=40), 6, 0),
                                      (dict(direct=True), 6, 0), ({}, True, 0)]:
            with self.assertRaises(ValueError):
                moves(dict(plate, **changes), count, start)
        for circles in ([21, 21], [21.], [], [True], ['21'], '21'):
            with self.assertRaises(ValueError):
                moves(dict(ratio=40, circles=circles, zeroed_at='first'), 28, 0)

    def test_each_candidate_closes_exactly_after_one_revolution(self):
        for n, ratio in product(range(2, 57), [24, 40, 60, 90]):
            p = moves(dict(ratio=ratio, circles=[n, 2*n, 3*n], zeroed_at='first'), n, 0)
            if not p['choices']:
                self.assertEqual(p['step_turns']*n, ratio)
            for choice in p['choices']:
                turn = p['step_turns'] + Fraction(choice['step_spaces'], choice['circle'])
                self.assertEqual(turn*n, ratio)
                self.assertLess(choice['step_spaces'], choice['circle'])


class PatternTests(TestCase):
    def test_six_holes_show_the_chord_and_do_not_depend_on_input_order(self):
        members = ['p'+str(i) for i in range(6)]
        state = {'hub': dict(xy=[5, -7])}
        for i, name in enumerate(members):
            state[name] = dict(xy=[5+60*cos(i*pi/3), -7+60*sin(i*pi/3)])
        spec = stations(pattern(), members[::-1], state, 'hub', '+Z')
        self.assertEqual(spec['pitch_deg'], '60')
        for i, r in enumerate(spec['stations']):
            self.assertEqual(r['feature'], members[i])
            self.assertAlmostEqual(r['chord_to_next'], 60)
            self.assertAlmostEqual(r['error_deg'], 0)
        reverse = dict(pattern(), sense='cw')
        order = stations(reverse, members, state, 'hub', '+Z')
        self.assertEqual(order['stations'][1]['feature'], 'p5')
        reverse['order'] = members
        with self.assertRaisesRegex(ValueError, '孔序'):
            stations(reverse, members, state, 'hub', '+Z')

    def test_all_signed_axes_entry_faces_and_senses(self):
        # Use independently projected construction based on the requested paper-up axis.
        for entry, zero, sense in product(DIRECTIONS, DIRECTIONS, ['cw', 'ccw']):
            if entry[1] == zero[1]:
                continue
            basis = frames(dict(front=entry, up=zero))['F']
            state = {'axis': dict(xy=[0, 0])}
            names = []
            for j in range(6):
                a = radians(359+60*j) * (1 if sense == 'ccw' else -1)
                v = [60*(u*cos(a)-r*sin(a)) for u, r in zip(vector(basis[1]), vector(basis[0]))]
                v.pop('XYZ'.index(entry[1]))
                names.append('p'+str(j))
                state[names[-1]] = dict(xy=v)
            spec = dict(pattern(), zero=zero, start_deg=359, sense=sense, order=names)
            p = stations(spec, names[::-1], state, 'axis', entry)
            self.assertEqual(p['stations'][1]['nominal_deg'], '59')
            self.assertLess(max(abs(s['error_deg']) for s in p['stations']), 1e-8)

    def test_missing_datum_wrong_direction_and_missing_stations(self):
        for change in (dict(first='p1'), dict(zero='-Z'), dict(start_deg=10),
                       dict(count=5), dict(sense='right'), dict(max_error_deg=45),
                       dict(diameter=[30.01, 30.02]), dict(order=['p0', 'p1'])):
            d = grouped()
            d['operations'][-1]['groups'][0]['indexing'].update(change)
            self.assertEqual(review(d)['status'], 'hold', change)
        d = grouped()
        del d['operations'][-1]['groups'][0]['axis']
        self.assertIn('独立', review(d)['reason'])
        d = grouped()
        d['operations'][0]['steps'][0]['entry'] = 'side'
        self.assertIn('不平行', review(d)['reason'])
        d = grouped()
        del d['planes']
        self.assertIn('进刀方向', review(d)['reason'])
        d = grouped()
        d['operations'][-1]['steps'][2]['xy'] = [.0015, 15]
        self.assertIn('重合', review(d)['reason'])

    def test_small_error_crossing_zero_and_out_of_limit(self):
        d = grouped()
        group = d['operations'][-1]['groups'][0]
        group['indexing']['max_error_deg'] = .001
        d['operations'][-1]['steps'][0]['xy'] = [15, -.0001]
        result = review(d)['operations'][-1]['groups'][0]['indexing']
        self.assertLess(result['stations'][0]['error_deg'], 0)
        d['operations'][-1]['steps'][0]['xy'] = [15, -.0003]
        self.assertIn('角位置超限', review(d)['reason'])

    def test_stage_rechecks_actual_rims_and_datum_without_highlight(self):
        xy = [[15, 0], [0, 15], [-15, 0], [0, -15]]
        d = grouped()
        frozen = deepcopy(d)
        r = stage(d, 'bolt', model([]), model(xy), same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        self.assertEqual(d, frozen)
        self.assertNotIn('edge_plan', r)
        self.assertEqual(len(r['index_edges']), 5)
        self.assertEqual({e['entry'] for e in r['index_edges']}, {'+Z'})
        self.assertEqual([e['feature'] for e in r['index_edges']].count('h'), 1)
        self.assertEqual(r['groups'][0]['indexing']['stations'][0]['feature'], 'p0')
        d['operations'][-1]['groups'][0]['indexing']['max_error_deg'] = .0001
        xy[0][1] = .0001
        self.assertIn('角位置', stage(d, 'bolt', model([]), model(xy), same_frame=True)['reason'])

    def test_drawing_check_uses_physical_zero_not_first_sorted_point(self):
        d = grouped()
        xy = [[15, 0], [0, 15], [-15, 0], [0, -15]]
        report = model(xy)
        r = stage(d, 'bolt', model([]), report, same_frame=True)
        rotation = [0, 1, 0, -1, 0, 0, 0, 0, 1, .3, .4, 0, 2, 0, 0, 0]
        roles = {key: 'F' for key in r['groups'][0]['members']}
        found = {}

        def project(p):
            return [300-2000*p[1], 400+2000*p[0], 2000*p[2]]

        for edge in r['index_edges']:
            x, y, _ = edge['center']
            wall = next(f for f in report['faces']
                        if f['code'][0] == 4002 and f['props'][:2] == [x, y])
            shape = [0, 'c', 300-2*y, 400+2*x, 9.75, 360, 20, None, None, edge['center']]
            capture(r['index_edges'], shape, [wall, report['faces'][1]], rotation, project, found)
        pattern_view, = on_paper(r, roles, {'F': rotation}, found)
        self.assertEqual(pattern_view['zero_deg'], 90)
        self.assertEqual([h['paper_deg'] for h in pattern_view['stations']], [90, 180, 270, 0])
        found['+Z', 'p0']['xy_mm'][0] += .1
        with self.assertRaisesRegex(ValueError, '纸面分度'):
            on_paper(r, roles, {'F': rotation}, found)
        del found['+Z', 'h']
        with self.assertRaisesRegex(ValueError, '分度轴心'):
            on_paper(r, roles, {'F': rotation}, found)
