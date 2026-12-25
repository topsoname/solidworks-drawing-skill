from unittest import TestCase
from dimension_evidence import check


def pair(**given):
    return dict(id='mesh',kind='spur_pair',profile='standard_external_20_full_depth',
                given=given)


class SpurPairs(TestCase):
    def test_full_depth_and_exact_decimal_inverse(self):
        item=pair(module_mm=1.2,teeth=[20,40])
        r=check(item)
        self.assertEqual(r['center_mm'],36)
        self.assertEqual(r['pitch_mm'],[24,48])
        self.assertEqual(r['tip_mm'],[26.4,50.4])
        self.assertEqual(r['root_mm'],[21,45])
        self.assertEqual(r['driven_speed_per_driver'],-.5)
        self.assertEqual(r['issues'],[])
        for inputs in (pair(tip_mm=[26.4,50.4],center_mm=36),
                       pair(teeth=[None,40],tip_mm=[None,50.4],center_mm=36),
                       pair(pitch_mm=[24,48],root_mm=[21,None]),
                       pair(root_mm=[21,45],tip_mm=[None,50.4])):
            self.assertEqual(r,check(inputs))

    def test_do_not_solve_from_reference_or_round_the_count(self):
        item=pair(teeth=[20,32])
        self.assertEqual(check(dict(item,compare={'module_mm':1}))['issues'],['gear_incomplete'])
        self.assertEqual(check(dict(item,profile='helical'))['issues'],['gear_profile_unconfirmed'])
        bad=pair(module_mm=2,teeth=[20,None],center_mm=48.5)
        self.assertEqual(check(bad)['issues'],['gear_invalid_count'])
        r=check(pair(module_mm=1.2,teeth=[20,40],center_mm=36.01))
        self.assertEqual(r['issues'],['gear_conflict'])
        self.assertIn('center_mm',r['conflicting_inputs'])
        item=pair(module_mm=2,teeth=[20,30])
        r=check(dict(item,compare=dict(center_mm=50,teeth=[20,31],tip_mm=[40,64])))
        self.assertEqual(r['issues'],['gear_mismatch'])
        self.assertEqual({e['field']:e['expected'] for e in r['mismatches']},
                         {'teeth.2':30,'tip_mm.1':44})
        self.assertEqual(r['center_mm'],50)

    def test_unequal_gear_widths_split_occluded_tip_only(self):
        item=pair(teeth=[32,16],module_mm=2)
        item['axial_mm']=[[-2,8],[-4,11]]
        r=check(item)
        self.assertEqual(r['review_undercut'],[2])
        self.assertEqual(r['clearance_mm'],.5)
        self.assertEqual(r['section']['overlap_mm'],[-2,8])
        lines=r['section']['lines']
        self.assertEqual(sum(x['feature']=='root' for x in lines),4)
        self.assertEqual(sum(x['feature']=='pitch' for x in lines),3)
        middle=[x for x in lines if x['member']=='shared']
        self.assertEqual(len(middle),1)
        self.assertEqual(middle[0]['span_mm'],[-4,11])
        self.assertEqual(middle[0]['y_mm'],32)
        self.assertEqual([(x['style'],x['span_mm']) for x in lines if x['y_mm']==30],
                         [('thick',[-4,-2]),('hidden',[-2,8]),('thick',[8,11])])
        rev=check(dict(item,near=2))['section']['lines']
        self.assertEqual([x['y_mm'] for x in rev if x['style']=='hidden'],[34])

    def test_only_real_tooth_overlap_and_valid_nominals(self):
        item=pair(teeth=[21,38],module_mm=2)
        for start in (7,8):
            r=check(dict(item,axial_mm=[[0,7],[start,26]]))
            self.assertNotIn('section',r)
            self.assertIn('gear_faces_do_not_overlap',r['issues'])
        for args in [dict(teeth=[True,43]),dict(module_mm=0),
                     dict(tip_mm=[2,0]),dict(center_mm=float('inf'))]:
            with self.assertRaises(ValueError):check(pair(**args))
        for fields in [dict(axial_mm=[[2,0],[0,3]]),dict(near=True),
                       dict(near=3,axial_mm=[[0,1],[0,3]])]:
            with self.assertRaises(ValueError):check(dict(item,**fields))
