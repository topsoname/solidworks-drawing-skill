"""Contact geometry of stepped blade micrometers at OD grooves."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_access import access


def groove():
    return dict(method='groove_probe', units='mm', width=[1.2, 1.3], diameter=[10, 10.2],
                left=dict(diameter=[16, 16.2], root_radius=[.1, .25]),
                right=dict(diameter=[14, 14.2], root_radius=[.1, .25]),
                center_shift=[-.05, .02], side_gap=.05, radial_gap=.4,
                probe=dict(range=[0, 25], bands=[dict(reach=2.5, max_thickness=.5),
                                                dict(reach=3.5, max_thickness=1)]))


class GrooveProbe(TestCase):
    def test_range_and_per_side_band_access(self):
        doc = groove()
        before = deepcopy(doc)
        result = access(doc)
        self.assertEqual(before, doc)
        self.assertEqual(result['status'], 'review_only')
        self.assertTrue(result['feasible'])
        self.assertFalse(result['released'])
        self.assertFalse(result['approved'])
        self.assertEqual(result['flat_width'], ['0.7', '1.1'])
        self.assertEqual(result['left']['depth'], ['2.9', '3.1'])
        self.assertEqual(result['right']['depth'], ['1.9', '2.1'])
        self.assertEqual(result['left']['reach_margin'], '0.4')
        self.assertEqual([r['gap_lower'] for r in result['left']['bands']], ['0.05', '0.05'])
        self.assertEqual([r['gap_lower'] for r in result['right']['bands']], ['0.08'])
        doc['probe']['bands'][1]['max_thickness'] = '1.000000000000000001'
        report = access(doc)
        self.assertIn('左侧第 2 段', report['reason'])
        self.assertNotIn('右侧', report['reason'])
        self.assertFalse(report['feasible'])

    def test_first_root_contact_even_when_tip_fits_between_walls(self):
        doc = groove()
        doc['left']['root_radius'][1] = .3
        doc['side_gap'] = 0
        out = access(doc)
        self.assertEqual(out['left']['bands'][0]['gap_lower'], '0')
        self.assertIn('左侧第 1 段', out['reason'])
        doc['left']['root_radius'][1] = .299
        self.assertEqual(access(doc)['status'], 'review_only')
        doc['right']['root_radius'][1] = .901
        self.assertIn('直段', access(doc)['reason'])

    def test_an_intermediate_band_can_hit_the_fillet(self):
        doc = groove()
        doc.update(center_shift=[0, 0], width=[2, 2])
        doc['left']['root_radius'] = [.625, .625]
        # r=.625, z=.25. Intrusion is .625-.5=.125, leaving .05.
        doc['probe']['bands'] = [dict(reach=.25, max_thickness=.5),
                                 dict(reach=1, max_thickness=1.65),
                                 dict(reach=4, max_thickness=1.8)]
        out = access(doc)
        self.assertEqual(out['left']['bands'][1]['gap_lower'], '0.05')
        self.assertEqual(out['status'], 'review_only')
        doc['probe']['bands'][0]['reach'] = '.249999999999999999'
        self.assertIn('左侧第 2 段', access(doc)['reason'])

    def test_irrational_gap_uses_exact_threshold(self):
        doc = groove()
        doc.update(center_shift=[0, 0], width=[2, 2])
        doc['left']['root_radius'] = [.5, .5]
        doc['probe']['bands'] = [dict(reach=.25, max_thickness=.5),
                                 dict(reach=4, max_thickness=1.6)]
        # gap = sqrt(3)/4 - .3
        doc['side_gap'] = '.133012701892219323'
        self.assertTrue(access(doc)['feasible'])
        doc['side_gap'] = '.133012701892219324'
        self.assertIn('左侧第 2 段', access(doc)['reason'])

    def test_step_at_shoulder_is_not_free_space(self):
        doc = groove()
        doc['probe']['bands'][0]['reach'] = 3.1
        doc['probe']['bands'][1]['max_thickness'] = 3
        self.assertIn('左侧第 2 段', access(doc)['reason'])
        doc['probe']['bands'][0]['reach'] = '3.100000000000000001'
        self.assertIn('左侧第 2 段', access(doc)['reason'])
        doc['radial_gap'] = '.000000000000000001'
        self.assertTrue(access(doc)['feasible'])
        doc['probe']['bands'] = [dict(reach=3.1, max_thickness=.5)]
        doc['radial_gap'] = 0
        self.assertIn('伸出不足', access(doc)['reason'])
        doc['probe']['range'] = [10, 10.19]
        self.assertIn('量程', access(doc)['reason'])

    def test_shifting_right_and_mirroring(self):
        doc = groove()
        doc['center_shift'] = [.01, .055]
        first = access(doc)
        self.assertIn('右侧第 1 段', first['reason'])
        flipped = access(dict(doc, left=doc['right'], right=doc['left'],
                              center_shift=[-.055, -.01]))
        self.assertEqual(first['right'], flipped['left'])
        self.assertEqual(first['left'], flipped['right'])

    def test_against_discrete_collision_oracle(self):
        # All quantities here are exact in sixteenths of a millimetre.
        # Check every corner and each radial slice where the blade meets a wall.
        for width, radius, step, thicker in product((20, 25, 31), (1, 4, 8), (2, 4, 8, 17), (10, 17, 22)):
            doc = groove()
            for side in ('left', 'right'):
                doc[side] = dict(diameter=[12, 12], root_radius=[0, radius/16])
            doc.update(width=[width/16, (width+1)/16], diameter=[10, 10],
                       center_shift=[-1/16, 2/16], side_gap=1/16, radial_gap=1/16)
            doc['probe']['bands'] = [dict(reach=step/16, max_thickness=5/16),
                                     dict(reach=2, max_thickness=thicker/16)]
            report = access(doc)
            passing = True
            for w, r, delta in product((width, width+1), (0, radius), (-1, 2)):
                for z in range(17):
                    free = Fraction(w-(5 if z < step else thicker), 2)-abs(delta)-1
                    if free < 0 or (z < r and free < r and (r-free)**2+(r-z)**2 > r*r):
                        passing = False
                        break
                if not passing:
                    break
            self.assertEqual(report['feasible'], passing, doc)

    def test_unknown_or_ill_formed_conditions_fail_closed(self):
        for key in groove():
            doc = groove()
            del doc[key]
            with self.assertRaises(ValueError):
                access(doc)
        for changes in [dict(units='in'), dict(width=[0, 1]), dict(diameter=[14, 15]),
                        dict(side_gap=-.1), dict(radial_gap=False), dict(center_shift=[-1, -2]),
                        dict(offset=0), dict(left=dict(diameter=[11, 12], root_radius=[0, .5])),
                        dict(right=dict(diameter=[13, 14], root_radius=[-.1, .2]))]:
            with self.assertRaises(ValueError):
                access(dict(groove(), **changes))
        for prof in ([], [{}], [dict(reach=0, max_thickness=.2)], [dict(reach=2, max_thickness=0)],
                     [dict(reach=1, max_thickness=1), dict(reach=1, max_thickness=1)],
                     [dict(reach=1, max_thickness=2), dict(reach=3, max_thickness=1)]):
            with self.assertRaises(ValueError):
                access(dict(groove(), probe=dict(range=[0, 20], bands=prof)))
