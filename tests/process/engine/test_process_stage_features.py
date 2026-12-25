"""Trace stock, the requested drawing stage and downstream contacts without using CAD."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def plan():
    return dict(method='stage_features', basis='fixture plan', at='R',
                features={'hub': dict(kind='opening', incoming='as_formed'),
                          'side': dict(kind='opening', incoming='solid'),
                          'pads': dict(kind='pad', incoming='as_formed'),
                          'base': dict(kind='face', incoming='as_formed')},
                stages=[dict(id='R', changes={'hub': ['as_formed', 'rough'],
                                              'base': ['present', 'finished']},
                             clamp={'pads': 'present'}, inspect_from={'hub': 'rough'}),
                        dict(id='B', locate={'base': 'finished'}),
                        dict(id='A', locate={'hub': 'rough'}, clamp={'pads': 'as_formed'},
                             changes={'side': ['solid', 'rough']}),
                        dict(id='F', changes={'hub': ['rough', 'finished'],
                                              'side': ['rough', 'finished']},
                             inspect_from={'hub': 'finished'})],
                records=[dict(basis='incoming', stage='R', when='before',
                              states={'side': 'solid', 'hub': 'present'}),
                         dict(basis='rough drawing', stage='R', when='after',
                              states={'base': 'finished', 'side': 'solid', 'hub': 'rough'})])


def codes(report):
    return [row['code'] for row in report['issues']]


class StageFeatureTests(TestCase):
    def test_two_final_holes_start_differently(self):
        data = plan()
        saved = deepcopy(data)
        result = recheck(data)
        self.assertEqual(result, recheck(data))
        self.assertEqual(data, saved)
        self.assertEqual(result['status'], 'review_only')
        self.assertFalse(result['geometry_verified'] or result['released'] or result['applied'])
        q = result['features']
        self.assertEqual(q['side']['after'], 'solid')
        self.assertEqual(q['side']['next_change'], 'A')
        self.assertEqual(q['side']['next_state'], 'rough')
        self.assertEqual(q['hub']['after'], 'rough')
        self.assertEqual(q['hub']['at_route_end'], 'finished')
        self.assertEqual(q['hub']['retain_for'], [dict(stage='A', roles=['locate'])])
        self.assertEqual(q['pads']['retain_for'], [dict(stage='A', roles=['clamp'])])
        self.assertEqual(q['pads']['at_route_end'], 'as_formed')
        self.assertIsNone(q['pads']['next_change'])

    def test_contact_must_exist_before_cut(self):
        data = plan()
        data['stages'][0]['locate'] = {'hub': 'rough'}
        r = recheck(data)
        self.assertEqual(r['unresolved'], ['hub'])
        self.assertCountEqual(codes(r), ['reference', 'contact_cut'])
        self.assertEqual(r['issues'][0]['actual'], 'as_formed')
        self.assertFalse(r['features']['side']['unresolved'])

    def test_inspection_uses_post_cut_state(self):
        data = plan()
        data['stages'][0]['inspect_from']['hub'] = 'as_formed'
        r = recheck(data)
        self.assertEqual(codes(r), ['reference'])
        self.assertEqual(r['issues'][0]['actual'], 'rough')

    def test_fixture_cannot_use_removed_pad(self):
        data = plan()
        data['stages'][1]['changes'] = {'pads': ['as_formed', 'absent']}
        r = recheck(data)
        self.assertEqual(codes(r), ['reference'])
        self.assertEqual(r['issues'][0]['stage'], 'A')
        self.assertEqual(r['features']['pads']['next_state'], 'absent')
        self.assertEqual(r['features']['pads']['retain_for'], [])

    def test_release_and_remove_after_last_use(self):
        data = plan()
        data['stages'].append(dict(id='new setup', locate={'hub': 'finished'},
                                   changes={'pads': ['as_formed', 'absent']}))
        r = recheck(data)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['features']['pads']['next_change'], 'new setup')
        self.assertEqual(r['features']['pads']['at_route_end'], 'absent')
        self.assertEqual(r['features']['hub']['retain_for'], [dict(stage='A', roles=['locate'])])
        q = recheck(dict(data, at='F'))
        self.assertEqual(q['features']['hub']['retain_for'][0]['stage'], 'new setup')

    def test_no_regeneration_after_cut_off(self):
        for first in ('absent', 'as_formed', 'present'):
            data = plan()
            data['stages'][1]['changes'] = {'pads': ['present', 'absent']}
            data['stages'][-1]['changes']['pads'] = [first, 'rough']
            r = recheck(data)
            self.assertIn('transition', codes(r))
            self.assertEqual(r['features']['pads']['at_route_end'], 'unknown')

    def test_coarse_support_can_be_made_from_stock_only_before_use(self):
        data = plan()
        data['features']['pads']['incoming'] = 'solid'
        data['stages'].insert(0, dict(id='prepare', changes={'pads': ['solid', 'rough']}))
        data['stages'][3]['clamp']['pads'] = 'rough'
        self.assertEqual(recheck(data)['status'], 'review_only')
        data['stages'][0]['changes']['pads'] = ['solid', 'absent']
        self.assertEqual(recheck(data)['status'], 'hold')

    def test_cutting_a_contact_in_the_same_setup_is_not_auto_approved(self):
        data = plan()
        data['stages'][2]['changes']['pads'] = ['present', 'absent']
        r = recheck(data)
        self.assertEqual(codes(r), ['contact_cut'])
        self.assertEqual(r['issues'][0]['role'], 'clamp')

    def test_false_record_has_source_and_does_not_rewrite_plan(self):
        data = plan()
        data['records'].append(dict(basis='other card', stage='R', when='after',
                                    states={'side': 'finished', 'base': 'present'}))
        r = recheck(data)
        self.assertEqual(codes(r), ['record'])
        self.assertEqual(r['issues'][0]['basis'], 'other card')
        self.assertEqual(r['features']['side']['after'], 'solid')
        self.assertTrue(r['records'][-1]['matches'])

    def test_unknown_is_not_solid_and_presence_is_not_roughing(self):
        data = plan()
        data['features']['side']['incoming'] = 'unknown'
        data['features']['hub']['incoming'] = 'present'
        r = recheck(data)
        self.assertIn('incoming_unknown', codes(r))
        self.assertCountEqual(r['unresolved'], ['side', 'hub'])
        self.assertEqual(r['features']['side']['at_route_end'], 'unknown')
        self.assertFalse(r['features']['base']['unresolved'])

    def test_invalid_or_unmatched_data(self):
        for change in [dict(basis=' '), dict(at='not found'), dict(stages=[]),
                       dict(stages=[{'id': 'R'}, {'id': 'R'}]),
                       dict(stages=[dict(id='R', clamp={'absent': 'rough'})]),
                       dict(stages=[dict(id='R', locate={'base': 'solid'})]),
                       dict(stages=[dict(id='R', changes={'hub': ['rough']})]),
                       dict(stages=[dict(id='R', changes={'hub': ['present', 'solid']})]),
                       dict(stages=[dict(id='R', changes={})]),
                       dict(records=[]), dict(features={}),
                       dict(records=[dict(stage='A', when='last', basis='drawing', states={'hub': 'rough'})])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                recheck({**plan(), **change})
