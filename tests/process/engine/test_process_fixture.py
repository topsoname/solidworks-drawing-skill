"""Nominal locating geometry, with partial location and deliberately bad setups."""
from copy import deepcopy
from unittest import TestCase

from process_fixture import MOTIONS, restraint, round_diamond
from process_route import review
from .test_process_route import drill, route, op, REAM


def contact(on, xyz, n):
    return dict(on=on, at=list(xyz), normal=list(n))


BASE = [contact('base', pt, (0, 0, 1)) for pt in [(0, 0, 0), (20, 0, 0), (0, 20, 0)]]
SIDE = [contact('side', pt, (0, 1, 0)) for pt in [(0, 0, 0), (20, 0, 0)]]
STOP = [contact('end', (0, 0, 0), (1, 0, 0))]


class LocatingTests(TestCase):
    def test_closed_contacts_rank_six_not_nine(self):
        result = restraint(dict(contacts=BASE+SIDE+STOP, required=list(MOTIONS)),
                           ['base', 'side', 'end'])
        self.assertEqual(result['rank'], 6)
        self.assertEqual(result['dependent_contacts'], 0)

    def test_support_count_alone_is_insufficient(self):
        contacts = deepcopy(BASE+SIDE+STOP)
        contacts[2]['at'] = [15, 0, 0]
        with self.assertRaisesRegex(ValueError, 'Rx'):
            restraint(dict(contacts=contacts, required=list(MOTIONS)), ['base', 'side', 'end'])

    def test_partial_location_can_be_sufficient(self):
        result = restraint(dict(contacts=BASE+[BASE[0]], required=['Tz', 'Ry']), ['base'])
        self.assertEqual(result['rank'], 3)
        self.assertEqual(result['held'], ['Tz', 'Rx', 'Ry'])
        self.assertEqual(result['dependent_contacts'], 1)

    def test_single_offset_contact_does_not_hold_origin(self):
        with self.assertRaisesRegex(ValueError, 'Tz'):
            restraint(dict(contacts=[BASE[1]], required=['Tz']), ['base'])

    def test_clamps_not_counted_as_locators(self):
        spec = dict(contacts=BASE+SIDE+[contact('tab', (0, 0, 0), (1, 0, 0))],
                    required=list(MOTIONS))
        d = route(op('A', drill(), restraint=spec))
        self.assertEqual(review(d)['status'], 'hold')
        spec.update(contacts=BASE+SIDE, required=['Tz'])
        row = review(d)['operations'][0]
        self.assertEqual(row['fixture']['restraint']['rank'], 5)

    def test_relieved_direction_is_not_the_contact_direction(self):
        d = route(op('a', drill('p', [2, 3]), drill('q', [5, 7])),
                  op('b', drill('h', [2, 8]), pins=dict(round='p', diamond='q', relief=[-6, -8])))
        later = d['operations'][1]
        later['locate'] = ['base', 'p', 'q']
        row = review(d)['operations'][1]
        self.assertFalse(row['fixture']['pins']['clearance_checked'])
        later['pins']['relief'] = [4, -3]
        self.assertEqual(review(d)['status'], 'hold')
        later['pins']['relief'] = [0, 0]
        self.assertEqual(review(d)['status'], 'hold')

    def test_reaming_is_not_a_hole_position_correction(self):
        d = route(op('pilot', drill()), op('correct', dict(REAM, xy=[.02, 0])))
        self.assertIn('铰', review(d)['reason'])
        step = d['operations'][1]['steps'][0]
        step.update(method='bore', max_offset=.01)
        self.assertIn('移心', review(d)['reason'])
        step.update(max_offset=.025)
        row = review(d)['operations'][1]
        self.assertEqual(row['outgoing']['h']['xy'], ['0.02', '0'])
        self.assertFalse(row['changes'][0]['position_verified'])
