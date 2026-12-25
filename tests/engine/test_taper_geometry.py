from copy import deepcopy
from math import atan, degrees, hypot, pi, sqrt
import unittest

import review_plan
from taper_geometry import check, profile, suggestions, CONE


def sample(n=(1.,0.,0.), large=15., small=11., length=80., offset=15.):
    origin = [5.,-4.,13.]
    k=(large-small)/length
    # The stored surface reference need not be either finished rim.
    ref = [x+offset*y for x,y in zip(origin,n)]
    p=ref+[1000*x for x in n]+[large-offset*k,1000.*atan(k)]
    box=[]
    for sign,choose in ((-1,min),(1,max)):
        for a,b in zip(origin,n):
            h=sign*sqrt(1-b*b)
            box.append(choose(a+h*large,a+b*length+h*small))
    area=pi*(large+small)*hypot(length,large-small)
    return dict(j=4,code=[4003,area,box],rev=False,props=p)


class TaperCheck(unittest.TestCase):
    def test_flank_and_full(self):
        c=check(dict(kind='cone',length=130,diameters=[16,29],ratio='1∶10'))
        a=check(dict(kind='slope',length=130,heights=[16,29],ratio='1:10'))
        self.assertEqual(c['ratio'],a['ratio'])
        self.assertEqual(c['narrow_at'],'start')
        self.assertEqual(c['flank_rate'],.05)
        self.assertAlmostEqual(a['angle_deg'],degrees(atan(.1)))
        self.assertAlmostEqual(c['angle_deg'],2*degrees(atan(.05)))
        self.assertAlmostEqual(c['half_angle_deg'],degrees(atan(.05)))
        self.assertNotIn('half_angle_deg',a)

    def test_known_end_and_symbol(self):
        c=check(dict(kind='cone',length=80,diameters=[28,None],ratio='1:20',narrow_at='end'))
        self.assertEqual(c['diameters'],[28,24])
        a=check(dict(kind='slope',length=90,heights=[None,12],ratio='2/30',narrow_at='end'))
        self.assertEqual(a['heights'],[18,12])
        b=check(dict(kind='cone',length=8,radii=[5,None],angle_deg=90,narrow_at='start'))
        self.assertAlmostEqual(b['diameters'][1],26)
        with self.assertRaises(ValueError):
            check(dict(kind='slope',length=9,heights=[2,None],ratio='1:2'))
        with self.assertRaises(ValueError):
            check(dict(kind='slope',length=9,heights=[2,None],narrow_at='end',ratio='1:2'))

    def test_conflicts_use_original_evidence(self):
        row=dict(kind='cone',length=70,radii=[11,7],ratio='1:17.5',narrow_at='start')
        saved=deepcopy(row)
        out=check(row)
        self.assertEqual(len(out['issues']),2)
        self.assertEqual(out['diameters'],[22,14])
        self.assertEqual(row,saved)
        self.assertEqual(check(dict(row,ratio='4:35',standard=CONE,narrow_at='end'))['issues'],[])
        self.assertTrue(check(dict(row,ratio='4:35',standard='GB/T 15754-1995',narrow_at='end'))['issues'])
        self.assertTrue(check(dict(kind='slope',length=72,heights=[16,19],ratio='1:30'))['issues'])
        q=check(dict(kind='cone',length=130,diameters=[None,12],ratio='1:10',
                     narrow_at='end',angle_deg=20))
        self.assertTrue(q['issues'])
        self.assertNotIn('derived',q)
        self.assertNotIn('diameters',q)

    def test_display_rounding_does_not_authorize_a_tolerance(self):
        row=dict(kind='cone',length=24.,diameters=[45,44.5],ratio='1:50')
        self.assertTrue(check(row)['issues'])
        self.assertFalse(check(dict(row,size_step=.1,angle_deg=1.15,angle_step_deg=.01))['issues'])
        self.assertTrue(check(dict(row,size_step=.1,angle_deg=.57,angle_step_deg=.01))['issues'])
        self.assertTrue(check(dict(row,diameters=[45,45]))['issues'])
        a=check(dict(kind='slope',length=28,heights=[2,None],angle_deg=4.7,
                     angle_step_deg=.1,narrow_at='start'))
        self.assertTrue(a['issues'])
        self.assertNotIn('derived',a)

    def test_report_disagreement_without_choosing_a_dimension(self):
        # An offset half height cannot be replaced by the full part length.
        r=dict(kind='slope',id='flank',length=32,heights=[18,20],ratio='1:24')
        p=review_plan.review(dict(taper_checks=[r]))
        item=p['tapers'][0]
        self.assertTrue(item['issues'])
        self.assertEqual(item['ratio'],'1:16')
        self.assertEqual(item['given']['ratio'],'1:24')
        opts=item['alternatives']
        self.assertTrue(opts['review_only'])
        self.assertAlmostEqual(opts['end_from_start'],19+1/3)
        self.assertAlmostEqual(opts['start_from_end'],18+2/3)
        self.assertEqual(opts['length_from_ends'],48.)
        self.assertNotIn('derived',item)
        self.assertEqual(p['ai_review']['tasks'][0]['evidence'][0]['alternatives'],opts)
        for ow in [dict(narrow_at='end'),dict(size_step=.01),dict(angle_deg=12)]:
            self.assertNotIn('alternatives',check(dict(r,**ow)))
        opt=check(dict(kind='cone',radii=[6.,3.],length=20,ratio='1:2'))['alternatives']
        self.assertEqual(opt['unit'],'radii')
        self.assertEqual(opt['length_from_ends'],12.)
        self.assertEqual(opt['start_from_end'],8.)
        self.assertEqual(opt['end_from_start'],1.)
        with self.assertRaises(ValueError):review_plan.review(dict(taper_checks=[r,r]))

    def test_reject_ambiguous_inputs(self):
        row=dict(kind='cone',length=6.,diameters=[2,4])
        for p in (dict(kind='slope'),dict(radii=[1,2]),dict(angle_deg=180),
                  dict(length=False),dict(ratio='0:0'),dict(ratio='1e10:7'),
                  dict(diameters=[2,-3]),dict(diameters=[None,None]),
                  dict(length=float('nan')),dict(garbage=False)):
            with self.subTest(p=p),self.assertRaises(ValueError):
                check(dict(row,**p))

    def test_plan_without_thread_or_bore_and_combined(self):
        rows=[dict(id='a',kind='cone',length=6.,diameters=[4,10],ratio='1:1'),
              dict(id='b',kind='slope',length=6.,heights=[4,6],ratio='1:4')]
        for p in (dict(),review_plan.example()):
            out=review_plan.review(dict(p,taper_checks=rows))
            self.assertEqual(len(out['tapers']),2)
            self.assertEqual([i[:2] for i in out['issues'] if i[0]=='taper'],[['taper','b']])
            self.assertFalse(out['manufacturing_approved'])

    def test_supports_rotated_cropped_and_hollow(self):
        for n in [(1.,0.,0.),(0.,-1.,0.),(.6,0.,-.8),(-1/3,2/3,2/3)]:
            q=sample(n)
            rec=profile(q)
            self.assertEqual(rec['diameters'],[30.,22.])
            self.assertAlmostEqual(rec['rate'],.1)
            self.assertEqual(rec['large_center'],[5.,-4.,13.])
            self.assertEqual(rec['length'],80)
            self.assertEqual(profile(dict(q,rev=True))['side'],'inside')
            b=deepcopy(q)
            b['code'][1]*=.97
            self.assertIsNone(profile(b))
            q['code'][2][-1]-=.33
            self.assertIsNone(profile(q))

    def test_apex_and_incomplete_profiles(self):
        q=sample(large=12,small=0,length=12,offset=12)
        self.assertEqual(profile(q)['end'],'apex_or_unresolved')
        items=suggestions([q,dict(q,rev=True),{},sample(),dict(q,props=[])],lambda f:str(f['j']))
        self.assertEqual(len(items),2)
        self.assertEqual(items[0]['key'],'4')
        self.assertIsNone(profile(sample(large=12,small=12,length=12)))
        self.assertIsNone(profile(dict(q,rev=None)))
