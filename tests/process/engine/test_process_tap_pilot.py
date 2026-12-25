"""The next tap can constrain a pilot check without changing the drawing stage."""
from copy import deepcopy
from unittest import TestCase

from process_stage import stage
from process_tap_pilot import readback
from process_through import _record, join
from .test_process_compare import bore, plane
from .test_process_layers import blank_with_hole, blind
from .test_process_point import pointed
from .test_process_route import drill, op
from .test_process_stage import plan, plate
from .test_process_through import route as drilling


def next_tap(route, *, mode='cut', through=True):
    size = 'M11×1.25' if mode == 'cut' else 'M10×0.5'
    limits = dict(tool='t7', mode=mode, basis='test cut', material='test bar', thread_size=size,
                  thread_class='6H', pilot_limits=[9.65, 9.85], minor_basis='trial limits',
                  minor_limits=[9.65, 9.9] if mode == 'cut' else [9.48, 9.6])
    step = dict(feature='h', method='tap', entry='top', size=size, end='through', tap_diameters=limits)
    if not through:
        step.update(end='partial', depth=[3, 3.6])
    if mode == 'cut':
        tool = dict(tool='t7', basis='test geometry', application='either', thread_size=size,
                    lead_in=[1.5, 1.6], projection=[.1, .2], min_gap=.7)
        if through:
            tool.update(clear_below=[5, 6], min_full_exit=1)
        step['tap_travel'] = tool
    route['operations'][1:] = [op('thread', step)]
    return route


def check(route, after, target='thread'):
    before = deepcopy(route), deepcopy(after)
    result = stage(route, 'A', plate(), after, same_frame=True, for_tap=target)
    if before != (route, after):
        raise AssertionError('modified input')
    return result


class PilotViewTests(TestCase):
    def test_link_adds_evidence_only_when_requested(self):
        d, part = next_tap(plan()), blank_with_hole()
        ordinary = check(d, part, None)
        added = check(d, part)
        self.assertEqual(added['status'], 'review_only', added.get('reason'))
        self.assertEqual(added['control'], {'h': ['drill']})
        self.assertFalse(added['released'])
        self.assertNotIn('thread', added['changes'][0]['result'])
        self.assertNotIn('edge_plan', added)
        self.assertEqual(len(added.pop('through_edges')), 2)
        detail = added.pop('tap_pilots')
        self.assertEqual(added, ordinary)
        self.assertEqual(detail['status'], 'pilot_only')
        self.assertFalse(detail['released'])
        self.assertEqual(detail['for_stage'], 'thread')
        h = detail['holes']['h']
        self.assertEqual(h['entry_evidence'], 'record')
        self.assertEqual(h['mode'], 'cut')
        self.assertEqual(h['span_mm'], '10')
        self.assertEqual(h['diameter_mm'], '9.74')
        self.assertEqual((h['lower_margin'], h['upper_margin']), ('0.09', '0.11'))
        self.assertEqual(h['planned_tip_window'], ['12.82', '14.28'])
        self.assertEqual(h['model_tip_window'], ['12.8', '14.3'])
        self.assertNotIn('thread_size', h)
        self.assertNotIn('minor_limits', h)

    def test_forming_has_no_cutting_travel(self):
        r = check(next_tap(plan(), mode='form'), plate(bore(4.87)))
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        h = r['tap_pilots']['holes']['h']
        self.assertEqual(h['mode'], 'form')
        self.assertEqual(h['entry_evidence'], 'route_only')
        self.assertNotIn('model_tip_window', h)

    def test_existing_through_check_is_not_duplicated(self):
        d = next_tap(drilling())
        part = blank_with_hole()
        linked = check(d, part)
        self.assertEqual(linked['status'], 'review_only', linked.get('reason'))
        linked.pop('tap_pilots')
        self.assertEqual(linked, check(d, part, None))

    def test_later_error_does_not_make_a_good_drilling_operation_fail_by_default(self):
        for kind in ('missing', 'outside', 'skip', 'wrong', 'elsewhere'):
            d = next_tap(plan())
            steps = d['operations'][1]['steps']
            if kind == 'missing':
                del steps[0]['tap_diameters']
            elif kind == 'outside':
                steps[0]['tap_diameters']['pilot_limits'] = [9.74, 9.85]
            elif kind == 'skip':
                d['operations'].insert(1, op('prep', drill('w', [20, 0])))
            elif kind == 'wrong':
                steps.append(drill('w', [20, 0]))
            else:
                steps[0]['feature'] = 'other'
            part = blank_with_hole()
            with self.subTest(kind=kind):
                self.assertEqual(check(d, part, None)['status'], 'review_only')
                linked = check(d, part)
                self.assertEqual(linked['status'], 'hold')
                self.assertNotIn('tap_pilots', linked)
        self.assertEqual(check(next_tap(plan()), blank_with_hole(), 'unknown')['status'], 'hold')

    def test_wrong_pilot_location_diameter_or_work_face_stays_blocked(self):
        for part in (plate(bore(4.95)), plate(), blank_with_hole(True)):
            result = check(next_tap(plan()), part)
            self.assertEqual(result['status'], 'hold')
            self.assertNotIn('tap_pilots', result)
        part = blank_with_hole()
        part['holes'][0]['entry'][2] = 0
        self.assertEqual(check(next_tap(plan()), part)['status'], 'hold')

    def test_flat_or_conical_stop_means_full_cylinder_depth(self):
        for make in (blind, pointed, lambda: pointed(135, True)):
            d, part = make()
            result = check(next_tap(d, through=False), part)
            self.assertEqual(result['status'], 'review_only', result.get('reason'))
            h = result['tap_pilots']['holes']['h']
            self.assertEqual(h['span_mm'], '6')
            self.assertEqual(h['model_tip_window'], ['4.8', '5.2'])
            self.assertEqual(h['end'], 'floor' if make is blind else 'cone_start')
            self.assertEqual(h['stop'][2], 4 if h['entry'] == '+Z' else 6)
            key = 'seat_edges' if make is blind else 'point_edges'
            self.assertEqual(result[key][1]['center'], h['stop'])

    def test_real_cone_must_continue_the_visible_wall(self):
        d, part = pointed()
        result = check(next_tap(d, through=False), part)
        targets, model = result['point_edges'], {}
        outer = plane([0, 0, 1], [-32, -24, 10, 32, 24, 10], 2400)
        wall, cone = [next(f for f in part['faces'] if f.get('j') == j) for j in (41, 45)]
        for i, (z, face) in enumerate(((10, outer), (4, cone))):
            shape = [0, 'c', 20., 15., 9.74, 360., 0., None, None, [0., 0., z]]
            wrong = deepcopy(face)
            wrong['props'][2 if i == 0 else 5] *= -1
            _record(targets, [i, 41], [wrong, wall], shape, model)
            self.assertEqual(len(model), i)
            _record(targets, [i, 41], [face, wall], shape, model)
        visible = {('+Z', 'h'): model['h', False]}
        rows = join(targets, model, visible, 'F', 1)
        end = rows[0]['cone_faces']
        depth = dict(h=dict(faces=end, depth_mm=6, view='R'))
        def native(items, stops=depth):
            return readback(result['tap_pilots'], items, stops, dict(h='F'))
        self.assertEqual(native(rows)[0]['depth_mm'], 6)
        for changes in [dict(view='B'), dict(shared_cylinder=False), dict(cone_center=[0, 0, 3.9]),
                        dict(mouth_center=[1, 0, 10]), dict(diameter_mm=9.81), dict(entry='-Z'),
                        dict(cone_faces='unrelated')]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                native([dict(rows[0], **changes)])
        for records in ([], rows+rows):
            with self.assertRaises(ValueError):
                native(records)
        for changed in ({}, dict(h=dict(depth['h'], view='F')), dict(h=dict(depth['h'], depth_mm=9))):
            with self.assertRaises(ValueError):
                native(rows, changed)

    def test_mixed_tools_follow_the_actual_hole_not_the_order_of_the_faces(self):
        data = next_tap(plan())
        pilot = dict(drill('form', [16, 0]), diameter=[10.3, 10.4])
        data['operations'][0]['steps'].append(pilot)
        other = deepcopy(data['operations'][1]['steps'][0])
        del other['tap_travel']
        other.update(feature='form')
        other['tap_diameters'].update(mode='form', tool='t8', pilot_limits=[10.25, 10.45])
        data['operations'][1]['steps'].insert(0, other)
        a = check(data, plate(bore(5.18, 16.), bore(4.87)))
        b = check(data, plate(bore(4.87), bore(5.18, 16.)))
        self.assertEqual(a['tap_pilots'], b['tap_pilots'])
        self.assertEqual(a['tap_pilots']['holes']['form']['diameter_mm'], '10.36')
        self.assertEqual(a['tap_pilots']['holes']['h']['diameter_mm'], '9.74')
        self.assertEqual(len(a['through_edges']), 4)
        swap = check(data, plate(bore(4.87, 16.), bore(5.18)))
        self.assertEqual(swap['status'], 'hold')

    def test_old_hole_without_a_current_pilot_operation_is_not_advertised_as_work(self):
        d = next_tap(plan())
        pilot = d['operations'][0]['steps'][0]
        d['stock']['h'] = dict(kind='hole', **{k: v for k, v in pilot.items()
                                                if k not in ('feature', 'method')})
        d['operations'][0]['steps'] = [drill('p', [14, 0])]
        result = stage(d, 'A', plate(bore(4.87)), plate(bore(4.87), bore(4.87, 14)),
                       same_frame=True, for_tap='thread')
        self.assertEqual(result['status'], 'hold')
        self.assertIn('并非本序', result['reason'])
