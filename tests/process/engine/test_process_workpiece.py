"""Conflicting source records must not silently set a roughing stage."""
from copy import deepcopy
from unittest import TestCase

from process_route import review
from process_sequence import sequence
from process_stage import stage


def sample():
    route = dict(units='mm', planes={'top': '+Z', 'base': '-Z'},
                 stock={'base': dict(kind='plane'), 'pad': dict(kind='plane'),
                        'top': dict(kind='plane', size=[19, 20], **{'from': 'base'}),
                        'old': dict(kind='hole', end='blind', entry='top',
                                    diameter=[9.7, 9.8], depth=[12, 12.5])},
                 operations=[dict(id='B', locate=['base'], clamp=['pad'], inspect_from=['top'],
                                  steps=[dict(method='drill', feature='new', entry='top',
                                              diameter=[8, 8.2], end='through')]),
                             dict(id='A', locate=['base'], clamp=['pad'], inspect_from=['top'],
                                  steps=[dict(method='tap', feature='old', entry='top',
                                              size='M11×1.25', end='partial', depth=[7, 8],
                                              tap_diameters=dict(material='材料甲', basis='样件',
                                                  mode='cut', tool='T1', thread_class='6H',
                                                  thread_size='M11×1.25', pilot_limits=[9.7, 9.85],
                                                  minor_basis='示例', minor_limits=[9.67, 9.88]))])])
    route['workpiece_records'] = {
        '设计图': dict(part='001', part_revision='B', material='材料甲'),
        '来料单': dict(part='001', material='材料甲', blank_form='板料',
                      initial_holes={'new': 'solid', 'old': 'present'}),
        '卡片': dict(blank_form='板料', initial_condition='正火',
                     initial_holes={'old': dict(entry='top', end='blind', depth=[12, 12.5],
                                                diameter=['9.700', 9.8])})}
    return route


class WorkpieceTests(TestCase):
    def test_inputs_are_preserved_single_sources_are_not_cross_checked(self):
        route = sample()
        prior = deepcopy(route)
        out = review(route)
        self.assertEqual(out['status'], 'review_only', out.get('reason'))
        self.assertEqual(prior, route)
        self.assertEqual(review(route), out)
        evidence = out.pop('workpiece')
        self.assertCountEqual(evidence['single_source'], ['part_revision', 'initial_condition'])
        self.assertCountEqual(evidence['compared'], ['part', 'material', 'blank_form'])
        self.assertEqual(evidence['unresolved_holes'], [])
        self.assertFalse(evidence['applied'] or evidence['released'])
        self.assertEqual(evidence['fields']['material'][-1],
                         dict(operation='A', step=1, value='材料甲'))
        del route['workpiece_records']
        self.assertEqual(review(route), out)

    def test_disagreements_are_not_resolved_by_a_majority(self):
        route = sample()
        route['workpiece_records']['卡片'].update(part='1', part_revision='b', blank_form='铸件',
                                               material='材料甲-2')
        plan = review(route)
        self.assertEqual(plan['status'], 'hold')
        self.assertEqual(plan['operations'], [])
        self.assertEqual(plan['pending'], ['B', 'A'])
        self.assertCountEqual(plan['workpiece']['conflicts'],
                              ['part', 'part_revision', 'blank_form', 'material'])
        for result in (stage(route, 'A', {}, {}, same_frame=True),
                       sequence(route, [], same_frame=True)):
            self.assertEqual(result['workpiece'], plan['workpiece'])
            self.assertEqual(result['reason'], plan['reason'])
            self.assertFalse(result['released'])

    def test_later_tool_data_cannot_redefine_workpiece_material(self):
        route = sample()
        route['operations'][1]['steps'][0]['tap_diameters']['material'] = '另一种工件牌号'
        r = review(route)
        self.assertEqual(r['workpiece']['conflicts'], ['material'])
        self.assertEqual(r['operations'], [])
        self.assertIn('材料牌号', r['reason'])

    def test_presumed_pilot_hole_and_unrecorded_location(self):
        route = sample()
        route['workpiece_records']['来料单']['initial_holes'] = {
            'new': 'present', 'old': 'solid', 'typo': 'solid', 'pad': 'present'}
        r = review(route)
        self.assertEqual(r['status'], 'hold')
        w = r['workpiece']
        self.assertEqual(w['unresolved_holes'], [1, 2, 3, 4])
        self.assertEqual([c['issues'] for c in w['holes']],
                         [['state'], ['state'], ['untracked'], ['untracked'], []])
        self.assertIn('typo', r['reason'])

    def test_full_limits_not_just_a_single_in_range_diameter(self):
        route = sample()
        spec = route['workpiece_records']['卡片']['initial_holes']['old']
        spec.update(diameter=[9.75, 9.75], depth=[12.01, 12.5], entry='base')
        w = review(route)['workpiece']
        self.assertEqual(w['unresolved_holes'], [3])
        self.assertCountEqual(w['holes'][2]['issues'], ['entry', 'diameter', 'depth'])
        route['workpiece_records']['卡片']['initial_holes']['old'] = {'end': 'through'}
        self.assertEqual(review(route)['workpiece']['holes'][2]['issues'], ['end'])

    def test_invalid_or_empty_claims(self):
        for obj in [{}, None, [], {'': {'part': 'A'}}, {'X': {}}, {'X': {'part': 1}},
                    {'X': {'revision': 'B'}}, {'X': {'material': ' '}},
                    {'X': {'initial_holes': {}}}, {'X': {'initial_holes': {'A': 'none'}}},
                    {'X': {'initial_holes': {'A': {'end': 'through', 'depth': [1, 2]}}}},
                    {'X': {'initial_holes': {'A': {'end': 'blind', 'diameter': [0, 1]}}}}]:
            with self.assertRaises(ValueError, msg=str(obj)):
                review(dict(sample(), workpiece_records=obj))
