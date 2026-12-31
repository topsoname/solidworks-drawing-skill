"""Synthetic native readbacks. No CAD installation or templates are required."""
from math import radians
from unittest import TestCase

from drawing_delivery import DeliveryError
from sample_part import verify_readback


def dimension(kind, value, target, text=''):
    return dict(kind=4, visible=1, targets=[[target]], text=[[text, 3.5]],
                dimension=dict(type=kind, value=value))


class PracticeTests(TestCase):
    def test_gap_is_not_equal_spacing(self):
        records = [dimension(6, .008, 'edge', '5-<MOD-DIAM>8'), dimension(6, .098, 'sketch')]
        records.extend(dimension(3, radians(d), 'sketch') for d in (40,10,20))
        self.assertFalse(verify_readback('interrupted', dict(records=records))['uniform'])
        for text in ['6-<MOD-DIAM>8', '5-<MOD-DIAM>8 均布']:
            with self.assertRaises(DeliveryError):
                verify_readback('interrupted', dict(records=[dict(records[0],text=[[text]])]+records[1:]))

    def test_pitch_must_be_visible_and_bound_and_angle_must_survive(self):
        hole = dimension(6, .009, 'edge', '8-<MOD-DIAM>9 均布')
        pitch = dimension(6, .112, 'sketch')
        angle = dimension(3, radians(15), 'sketch')
        verify_readback('flange', dict(records=[hole,pitch,angle]))
        for rows in [[pitch], [pitch,pitch,angle], [dict(pitch,visible=0),angle],
                     [dict(pitch,targets=[['edge']]),angle], [pitch,dict(angle,visible=0)]]:
            with self.assertRaises(DeliveryError):
                verify_readback('flange', dict(records=[hole,*rows]))
