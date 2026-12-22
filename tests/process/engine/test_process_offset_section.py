from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def hole(x, y, d, depth):
    return dict(shape='circle', center_mm=[x, y], diameter_mm=d, depth_mm=depth)


def reading(x, key, depth):
    return dict(x_mm=x, feature=key, depth_mm=depth)


def sample(*checks):
    return dict(method='offset_section', units='mm', thickness_mm=24,
                legs=[dict(x_mm=[-10, 12], y_mm=0), dict(x_mm=[12, 40], y_mm=-8)],
                features=dict(near=hole(24, 0, 6, 10), far=hole(24, -8, 8, 10),
                              seat=hole(1, 0, 14, 6), stem=hole(2, 0, 4, 'through')),
                readings=list(checks) or [reading(24, 'far', 10)])


class OffsetSectionTests(TestCase):
    def test_matching_depth_is_not_matching_association(self):
        d = sample(reading(24, 'near', 10), reading(24, 'far', 10))
        original = deepcopy(d)
        r = recheck(d)
        self.assertEqual(original, d)
        self.assertEqual(r, recheck(d))
        self.assertEqual(r['unresolved'], [1])
        a, b = r['readings']
        self.assertEqual((a['issues'], a['y_mm'], a['leg']), (['not_cut'], '-8', 2))
        self.assertEqual(b['remaining_mm'], '14')
        self.assertFalse(r['released'] or r['approved'] or r['applied'])

    def test_blind_floor_removed_by_through_bore(self):
        p = sample(reading(2, 'seat', 6), reading(2, 'stem', 'through'), reading(-2, 'seat', 6))
        r = recheck(p)
        a, b, c = r['readings']
        self.assertEqual(a['issues'], ['masked', 'depth'])
        self.assertTrue(b['through'])
        self.assertEqual(b['inside'], ['seat', 'stem'])
        self.assertEqual(c['remaining_mm'], '18')
        self.assertEqual(r['unresolved'], [1])

    def test_edges_and_switches_are_not_single_sections(self):
        p = sample(reading(12, 'far', 10), reading(20, 'far', 10), reading(0, 'seat', 6),
                   reading(-10, 'seat', 6), reading(40, 'far', 10))
        self.assertEqual([x['issues'][0] for x in recheck(p)['readings']],
                         ['trace_endpoint', 'profile_edge', 'profile_edge',
                          'trace_endpoint', 'trace_endpoint'])
        p = sample(reading(19, 'far', 10))
        x = recheck(p)['readings'][0]
        self.assertEqual(x['controlling'], [])
        self.assertEqual(x['remaining_mm'], '24')
        self.assertEqual(x['issues'], ['not_cut', 'depth'])

    def test_equal_depth_and_slot_end_boundaries(self):
        p = sample(reading(24, 'far', 10), reading(30, 'slot', 10), reading(31, 'slot', 10))
        p['features']['slot'] = dict(shape='slot', first_mm=[21, -8], last_mm=[29, -8],
                                     width_mm=4, depth_mm=10)
        first, middle, last = recheck(p)['readings']
        self.assertEqual(first['issues'], ['shared_depth'])
        self.assertEqual(first['controlling'], ['far', 'slot'])
        self.assertEqual(middle['issues'], [])
        self.assertEqual(last['issues'], ['profile_edge'])

    def test_oblique_rectangle_does_not_use_its_enclosing_box(self):
        p = sample(*[reading(x, 'box', 6) for x in (0, 1, '1.25', '1.2501')])
        p['features'] = dict(box=dict(shape='box', direction=[3, 4], center_mm=[0, 0],
                                      length_mm=10, width_mm=2, depth_mm=6))
        self.assertEqual(recheck(p)['unresolved'], [3, 4])
        p['features']['box']['direction'] = [-60, -80]
        self.assertEqual(recheck(p)['unresolved'], [3, 4])

    def test_arc_end_cap_and_two_possible_sweeps(self):
        p = sample(*[reading(x, 'arc', 5) for x in (5, -5, 0, 2)])
        arc = dict(shape='arc_slot', center_mm=[0, 1], radius_mm=5,
                   start_ray=[3, 0], end_ray=[0, 4], width_mm=4, depth_mm=5)
        p['features'] = dict(arc=arc)
        self.assertEqual(recheck(p)['unresolved'], [2, 3, 4])
        arc['center_mm'][1] = 2
        self.assertEqual(recheck(p)['readings'][0]['issues'], ['profile_edge'])
        arc['start_ray'], arc['end_ray'] = arc['end_ray'], arc['start_ray']
        self.assertEqual(recheck(p)['unresolved'], [3, 4])
        arc.update(start_ray=[0, 1], end_ray=[0, -1], center_mm=[0, 0])
        self.assertEqual(recheck(p)['unresolved'], [1, 3, 4])

    def test_left_and_right_depths_from_shared_top(self):
        p = sample(reading(-2, 'seat', 6), reading(24, 'far', 10))
        r = recheck(p)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual([v['depth_mm'] for v in r['readings']], ['6', '10'])
        p['readings'][1]['depth_mm'] = 4
        self.assertEqual(recheck(p)['readings'][1]['issues'], ['depth'])

    def test_bad_depth_trace_and_hidden_input(self):
        for args in (dict(features={}), dict(legs=[]), dict(units='cm'),
                     dict(readings=[]), dict(readings=[reading(41, 'near', 10)]),
                     dict(readings=[reading(1, 'unknown', 10)]), dict(extra=0)):
            with self.assertRaises(ValueError):
                recheck(dict(sample(), **args))
        for change in (dict(x_mm=[11, 36]), dict(x_mm=[13, 22]), dict(y_mm=0)):
            p = sample()
            p['legs'][1].update(change)
            with self.assertRaises(ValueError):
                recheck(p)
        for change in (dict(shape='round'), dict(depth_mm=24), dict(depth_mm=0),
                       dict(depth_mm=True), dict(diameter_mm=-2), dict(center_mm=[1])):
            p = sample()
            p['features']['near'].update(change)
            with self.assertRaises(ValueError):
                recheck(p)
