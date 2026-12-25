"""Recompute the shaft and hub from separate origins, prior to annotation."""
import unittest
from copy import deepcopy

from association_guard import AssociationError
from dimension_evidence import check
from keyways import _spec,_requests
from keyway_standard import STANDARD,review_items
from test_keyways import piece


def seat(key=(12,8),d=40,side='shaft',joint='tight',**kw):
    return check(dict(id='K',kind='keyway_standard',standard=STANDARD,
                      key=list(key),diameter=d,side=side,joint=joint,**kw))


class TestKeywayLimits(unittest.TestCase):
    def test_separate_shaft_stations(self):
        left=seat(shown=dict(span=33,width_limits=[-.061,-.018]))
        right=seat((8,7),30,shown=dict(span=26,width_limits=[-.051,-.015]))
        self.assertEqual((left['span'],left['issues']),(35,['check_span']))
        self.assertEqual((right['depth'],right['issues']),(4,[]))
        self.assertEqual(seat((8,7),26,joint='normal')['width_limits'],[-.036,0.])

    def test_same_diameter_does_not_select_the_key(self):
        for b,h,s,t in [(20,12,48.5,60.9),(16,10,50,60.3)]:
            a=seat((b,h),56,'shaft','normal')
            r=seat((b,h),56,'hub','normal')
            self.assertEqual((a['span'],r['span']),(s,t))
            self.assertEqual((a['span_limits'],r['span_limits']),([-.2,0],[0,.2]))
            self.assertEqual((a['fit'],r['fit']),('N9','JS9'))
        self.assertEqual(r['width_limits'],[-.0215,.0215])

    def test_steps_and_bands(self):
        for b,h,d,r in [(2,2,.1,.16),(4,4,.1,.16),(6,6,.1,.25),(8,7,.2,.25),
                        (10,8,.2,.4),(18,11,.2,.4),(20,12,.2,.6),(32,18,.2,.6),
                        (36,20,.3,1),(56,32,.3,1.6),(80,40,.3,2.5),(100,50,.3,2.5)]:
            a=seat((b,h),b*4,'shaft','loose')
            self.assertEqual(a['radius_range'][1],r)
            self.assertEqual(a['span_limits'],[-d,0])
            self.assertEqual(a['fit'],'H9')
        self.assertEqual(seat((100,50),400,'hub','loose')['width_limits'],[.12,.26])
        self.assertEqual(seat((3,3),11,joint='normal')['width_limits'],[-.029,-.004])

    def test_review_without_guessing(self):
        for sec in [[],[12],[12,7],[8,True],[0,10]]:
            self.assertTrue(seat(sec)['issues'])
        self.assertNotIn('fit',seat(joint=None))
        self.assertTrue(seat(d=8)['issues'])
        self.assertTrue(seat(shown=dict(radius=.1,span_limits=[0,.2]))['issues'])
        self.assertTrue(check(dict(kind='keyway_standard',id='M',standard='GB/T 1095-1979'))['issues'])

    def test_real_seat_expands_only_when_requested(self):
        for hub in (True,False):
            scan,a=piece(hub)
            self.assertNotIn('approved_dimensions',_requests([a],scan)[0])
            a.update(key_standard=dict(key=[6,6],standard=STANDARD,joint='normal'),
                     width_spec=dict(precision=1))
            original=deepcopy(a)
            h=_requests([a],scan)[0]
            expanded=h['approved_dimensions']
            self.assertEqual(a,original)
            spec,w=_spec(expanded,'width',6,h['kind'])
            self.assertEqual((spec['precision'],w['fit']),(1,'JS9' if hub else 'N9'))
            _,s=_spec(expanded,'span',h['span'],h['kind'])
            self.assertEqual(s['limits'],[0,.1] if hub else [-.1,0])
            self.assertEqual(len(list(review_items([a],[dict(h,floor=a['floor'],carrier=a['carrier'])]))),0)
            for bad in (dict(a,key_standard=dict(a['key_standard'],key=[5,5])),
                        dict(a,width_spec=dict(fit='H9')),dict(a,span_spec=dict(tol=0)),
                        dict(a,key_standard=dict(a['key_standard'],diameter=20))):
                with self.assertRaises(AssociationError):_requests([bad],scan)
                self.assertTrue(list(review_items([bad],[dict(h,floor=a['floor'],carrier=a['carrier'])])))
