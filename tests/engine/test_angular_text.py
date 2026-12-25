from math import dist, pi, radians, tau
from types import SimpleNamespace as Obj
import unittest

import angular_text as at
from association_guard import AssociationError
from turret_polar import point, pose, sector


class AngleTests(unittest.TestCase):
    def test_native_local_only(self):
        dm=Obj(SystemValue=.8)
        di=Obj(Type2=3,GetOverride=False,GetUseDocBrokenLeader=True,
               GetDimension2=lambda j:dm,GetBrokenLeader2=-1)
        log=[]
        def change(doc,style):
            log.append((doc,style))
            di.GetUseDocBrokenLeader=doc
            di.GetBrokenLeader2=style
            return 0
        di.SetBrokenLeader2=change
        doc=Obj(Extension=Obj(GetUserPreferenceInteger=lambda n,t:1))
        self.assertFalse(at.fixed_text(di,doc))
        self.assertFalse(at.set_angle(di,at.TEMPLATE))
        self.assertTrue(at.set_angle(di))
        self.assertTrue(at.fixed_text(di,doc))
        self.assertFalse(at.set_angle(di))
        self.assertEqual(log,[(False,2)])
        self.assertEqual(dm.SystemValue,.8)
        di.Type2=2
        with self.assertRaises(AssociationError):
            at.set_angle(di)
        with self.assertRaises(AssociationError):
            at.select_standard('unconfirmed')

    def test_reject_false_success_altered_measurement_and_tilted_numbers(self):
        dm=Obj(SystemValue=.8)
        di=Obj(Type2=3,GetOverride=False,GetUseDocBrokenLeader=True,GetBrokenLeader2=-1,
               GetDimension2=lambda j:dm,SetBrokenLeader2=lambda doc,style:0)
        with self.assertRaises(AssociationError):
            at.set_angle(di)
        def bad(doc,style):
            di.GetUseDocBrokenLeader=False
            di.GetBrokenLeader2=style
            dm.SystemValue=.75
        di.SetBrokenLeader2=bad
        with self.assertRaises(AssociationError):
            at.set_angle(di)
        rec=dict(dimension=dict(type=3),text=[['30°',3.5],['+0.2°',3.5]],
                 placement=[[(1,2),0.],[(4,4),tau]])
        at.verify_text(rec)
        for x in (None,pi,.2,float('nan')):
            rec['placement'][1][1]=x
            with self.assertRaises(AssociationError):
                at.verify_text(rec)
            at.verify_text(rec,at.TEMPLATE)
        rec['placement'].pop()
        with self.assertRaises(AssociationError):
            at.verify_text(rec)

    def test_split_around_horizontal_text_wraps_without_guessing(self):
        c=(16.,22.)
        p=lambda a:point(c,39,radians(a))
        def arc(a,b):
            return [0.]*4+[x*.001 for u in (p(a),p(b),c) for x in (*u,0.)]
        tip=lambda a:[v*.001 for v in p(a)]+[0.]*4+[.003]
        pieces=[arc(340,354),arc(4,17)]
        heads=[tip(17),tip(340)]
        angle=radians(37)
        z=sector(pieces,angle,p(0),heads)
        self.assertAlmostEqual(z['start'],radians(-20))
        self.assertAlmostEqual(z['span'],angle)
        self.assertAlmostEqual(z['r'],39.)
        self.assertAlmostEqual(z['arrow'],6.)
        self.assertIsNone(sector(pieces,angle,p(0)))
        self.assertIsNone(sector(pieces,angle,p(0),[tip(17),tip(341)]))
        self.assertIsNone(sector(pieces,angle+.1,p(0),heads))
        self.assertIsNone(sector(pieces[:1],angle,p(0),heads))
        pieces[1][10]+=.001
        self.assertIsNone(sector(pieces,angle,p(0),heads))

    def test_scoped_template_choice_and_single_part_exception(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from unittest.mock import patch
        import shop_rules as shop
        answer=dict(machining_link=False,**{k:'approved' for k in shop.FIELDS})
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            a,b=root/'a.sldprt',root/'b.sldprt'
            a.write_bytes(b'unrelated example A')
            b.write_bytes(b'unrelated example B')
            with patch.multiple(shop,ROOT=root,BOOK=root/'local.json'):
                shop.save('fixture',a,dict(config='X',rules=dict(answer,angle_standard=at.TEMPLATE),
                          answer=dict(answer,angle_standard=at.GB)),approved=True)
                prior=shop.status('fixture',a,'X')
                self.assertEqual(prior['case']['answer']['angle_standard'],at.GB)
                self.assertEqual(prior['rules']['angle_standard'],at.TEMPLATE)
                shop.save('fixture',b,dict(config='X',answer=answer,
                          rule_key=prior['rule_key']),derived=True)
                profile={}
                shop.attach(profile,Obj(config='X',faces=[]),shop.status('fixture',b,'X')['case'])
                self.assertEqual(profile['angle_standard'],at.TEMPLATE)
                self.assertNotIn('angle_standard',answer)

    def test_moving_on_arc_preserves_horizontal_glyph_positions(self):
        z=dict(c=(0.,0.),r=35.,start=.4,span=.6)
        a=point(z['c'],35.,.76)
        row=dict(p=a,fixed_angle_text=True,
                 text=[['34.4°',a[0]-5.,a[1]-2.,0.,3.5,0.]])
        xy,chars=pose(z,row,42.,-.22)
        self.assertLess(dist(chars[0][1:3],(xy[0]-5.,xy[1]-2.)),1.e-8)
        self.assertEqual(chars[0][-1],0.)
        row.update(fixed_angle_text=False)
        self.assertAlmostEqual(pose(z,row,42.,-.22)[1][0][-1],-.28)
