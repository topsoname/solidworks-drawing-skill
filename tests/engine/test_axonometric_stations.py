"""Independent synthetic station pairs. Pixel signs use +down on the page."""
import json
import math
from unittest import TestCase
from dimension_evidence import check
import review_plan


def point(x,y,*labels):
    return dict(xy=[x,y],at=list(labels))


def sample():
    return dict(id='ramp',kind='axonometric_stations',axes=dict(X=[4,-3],Y=[-4,-3],Z=[0,-1]),
                points=dict(A=point(80,30,'end','far','rim'),
                            B=point(160,60,'lip','near','rim'),
                            C=point(80,61,'end','far','high'),
                            D=point(160,104,'lip','near','low')),
                checks=[dict(a='D',b='C',axis='Z',expect='equal')],error_px=.8)


class StationReadings(TestCase):
    def test_read_slope_through_two_unequal_depths(self):
        item=sample()
        first=check(item)
        self.assertEqual(first['issues'],['order_conflict'])
        self.assertEqual(first['recheck_points'],['C','D'])
        row,=first['results']
        self.assertEqual(row['order'],'positive')
        a,b=row['range_px']
        self.assertLess(a,13)
        self.assertGreater(a,6)
        self.assertGreater(b,13)
        item['checks'][0]['expect']='positive'
        self.assertEqual(check(item)['results'][0]['range_px'],[a,b])
        self.assertFalse(check(item)['issues'])
        self.assertNotIn('ai_review',review_plan.review(dict(evidence_checks=[item])))

    def test_translation_axis_length_roll_and_mirror_preserve_the_bounds(self):
        item=sample()
        original=check(item)['results'][0]['range_px']
        for row in item['points'].values():
            x,y=row['xy']
            row['xy']=[y-42,x+98]
        item['axes']={k:[i*b,i*a] for i,(k,(a,b)) in enumerate(item['axes'].items(),1)}
        self.assertEqual(check(item)['results'][0]['range_px'],original)
        item['axes']['Z']=[2,0]
        a,b=check(item)['results'][0]['range_px']
        self.assertEqual((a,b),(-original[1],-original[0]))

    def test_detached_corner_and_pixel_band_cannot_prove_alignment(self):
        item=sample()
        item['points']['D']['xy'][1]=91
        row=check(item)
        self.assertEqual(row['issues'],['read_closer'])
        lo,hi=row['results'][0]['range_px']
        self.assertLess(lo,0)
        self.assertGreater(hi,0)
        item['points']['D']['at']=['new-x','new-y','low']
        self.assertEqual(check(item)['issues'],['unknown_depth'])

    def test_shared_axis_interprets_all_three_coordinate_signs(self):
        axes=dict(X=[4,-3],Y=[-4,-3],Z=[0,-1])
        for i,k in enumerate('XYZ'):
            others=list('abc')
            others[i]='new'
            u,v=axes[k]
            item=sample()
            item.update(points=dict(A=point(10,15,*'abc'),B=point(10-u*20,15-v*20,*others)),
                        checks=[dict(a='A',b='B',axis=k)])
            r,=check(item)['results']
            self.assertEqual(r['order'],'negative')
            a,b=r['range_px']
            self.assertLess(a,-20*math.hypot(u,v))
            self.assertGreater(b,-20*math.hypot(u,v))

    def test_reversed_station_cycle_is_routed_to_local_review(self):
        item=sample()
        item['points']['E']=point(101,30,'end','far','rim')
        row=check(item)
        self.assertEqual(row['issues'],['incompatible_stations'])
        self.assertFalse(row['results'])
        self.assertIn('E',row['recheck_points'])
        rep=review_plan.review(dict(evidence_checks=[item]))
        self.assertFalse(rep['manufacturing_approved'])
        self.assertEqual(rep['ai_review']['by_route'],{'projection':1})
        self.assertIn('E',rep['ai_review']['tasks'][0]['evidence']['recheck_points'])
        json.dumps(rep,allow_nan=False)

    def test_no_repeated_assumption_or_bad_frame(self):
        for values in [dict(error_px=True),dict(error_px=-1),dict(error_px=float('nan')),
                       dict(axes=dict(X=[1,0],Y=[-2,0],Z=[0,1])),
                       dict(checks=[dict(a='A',b='B',axis='Z')]),
                       dict(checks=[dict(a='A',b='B',axis='YZ')]),dict(points={}),
                       dict(compare=0),dict(checks=sample()['checks']*2)]:
            with self.subTest(values=values),self.assertRaises(ValueError):
                check(dict(sample(),**values))
