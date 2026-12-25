import math
import unittest
from copy import deepcopy
from thread_profile import check, PROFILE, DIMENSIONS
from metric_pitch import SERIES
from thread_specs import thread_fields
import review_plan


class Profiles(unittest.TestCase):
    def test_asymmetric_flanks_require_independent_standard(self):
        from thread_profile import SAW_GB,SAW_INCH
        from standard_editions import resolve
        for i in range(1,5):
            self.assertEqual(resolve('GB/T 13576.%s-1992'%i)['status'],'superseded')
            self.assertEqual(resolve('GB/T 13576.%s-2008'%i)['status'],'current_in_snapshot')
        for spec in [None,'GB/T 13576.1-1992','GB/T 13576.4-2008','ASME B1.9','GB/T 192-2025']:
            result=check(dict(kind='buttress',standard=spec,pitch=4))
            self.assertNotIn('values',result)
            self.assertTrue(result['issues'])
        a=check(dict(kind='buttress',standard=SAW_GB,pitch=6,
                     compare=dict(small_flank_deg=3,large_flank_deg=30,angle_deg=33)))
        self.assertFalse(a['issues'])
        self.assertNotIn('basic_engagement',a['values'])
        self.assertAlmostEqual(a['values']['sharp_height'],6/(math.tan(math.pi/60)+math.tan(math.pi/6)))
        b=check(dict(kind='buttress',standard=SAW_INCH,tpi=8,compare=dict(angle_deg=52,basic_engagement=1.905)))
        self.assertFalse(b['issues'])
        self.assertAlmostEqual(b['values']['P'],3.175)
        c=check(dict(kind='buttress',standard=SAW_INCH,tpi=8,
                     compare=dict(small_flank_deg=0,large_flank_deg=45,angle_deg=45)))
        self.assertEqual(len(c['issues']),2)
        self.assertTrue(check(dict(kind='buttress',standard=SAW_INCH,tpi=8,pitch=3.18))['issues'])
        with self.assertRaises(ValueError):check(dict(kind='buttress',standard=SAW_GB,tpi=12))
        with self.assertRaises(ValueError):check(dict(kind='whitworth',pitch=5,tpi=12))

    def test_design_and_basic_diameters_are_different(self):
        def row(member):
            return check(dict(kind='design', size='M8', member=member, standard=DIMENSIONS))
        self.assertEqual(row('shaft')['diameters_mm'],dict(d=8,d2=7.188,d3=6.466))
        self.assertEqual(row('hole')['diameters_mm'],dict(D=8,D2=7.188,D1=6.647))
        base=check(dict(kind='basic',size='M8',member='shaft',
                        standard=PROFILE,series_standard=SERIES))
        self.assertAlmostEqual(base['values']['d1'], 6.6468353,6)
        self.assertNotIn('R_full',row('hole')['values'])
        self.assertIn('R_full',row('shaft')['values'])
        self.assertNotIn('d1',row('shaft')['values'])
        self.assertTrue(check(dict(kind='design', size='M8', member='shaft', standard=DIMENSIONS,
                                   compare={'d1':6.647}))['issues'])

    def test_cross_check_missing_or_conflicting_evidence(self):
        for v in [dict(size='M8',pitch=1,standard=DIMENSIONS),dict(size='M5'),
                  dict(size='M5',standard='GB/T 196-2003'),dict(standard=PROFILE, size='M8'),
                  dict(size='M8',standard='old GB/T 196-2025'),dict(size='G1/4',standard=DIMENSIONS),
                  dict(size='M8-6g',standard=DIMENSIONS),dict(size='M25',standard=DIMENSIONS)]:
            row=check(dict(kind='design',member='hole',**v))
            self.assertTrue(row['issues'])
            self.assertNotIn('values',row)

    def test_pitch_is_not_lead_or_axial_flat_width(self):
        row=check(dict(kind='design',member='shaft',size='M12×Ph3P1.5',standard=DIMENSIONS))
        self.assertEqual(row['values']['P'],1.5)
        self.assertAlmostEqual(row['values']['h3'],.920152,6)
        row=check(dict(kind='basic', member='hole',pitch=40,compare=dict(
            major_truncation=5, minor_truncation=10, major_flat=5,minor_flat=10)))
        self.assertEqual(len(row['issues']),2)
        self.assertTrue(all('平宽' in t for t in row['issues']))

    def test_keep_use_warning_while_checking_known_dimensions(self):
        out=check(dict(kind='design',member='hole',size='M14×1.25',standard=DIMENSIONS,
                       compare=dict(D1=12.647,D2=13.188)))
        self.assertEqual(len(out['issues']),1)
        self.assertIn('特定用途',out['issues'][0])
        self.assertEqual(out['diameters_mm']['D1'],12.647)
        out=check(dict(kind='design',member='hole',size='M7',standard=DIMENSIONS,
                       compare=dict(D1=5.517,D2=6.35)))
        self.assertEqual(out['diameters_mm']['D1'],5.917)
        self.assertEqual(len(out['issues']),1)

    def test_whitworth_tangency(self):
        row=check(dict(kind='whitworth',pitch=40,display_step=1,compare=dict(H=38,height=26)))
        self.assertEqual(row['issues'],[])
        self.assertAlmostEqual(row['values']['R']/40,.137329,6)
        self.assertAlmostEqual(row['values']['height']/40,.640327,6)
        self.assertAlmostEqual(row['values']['R']*(1/math.sin(math.radians(27.5))-1),
                               row['values']['major_truncation'],7)

    def test_nominal_and_pilot_are_distinct(self):
        row=dict(FastenerSize='M10',ThreadDiameter=10.,Standard2=13,TapDrillDiameter=8.5)
        before=deepcopy(row)
        self.assertIsNone(thread_fields(row)['thread_problem'])
        self.assertEqual(row,before)
        for value in (10.,14.,-1.,math.nan,math.inf):
            self.assertTrue(thread_fields(dict(row,TapDrillDiameter=value))['thread_problem'])
        self.assertTrue(check(dict(kind='design',member='hole',size='M10',standard=DIMENSIONS,
                                   compare=dict(pilot=8.5)))['issues'])

    def test_mixed_review_and_no_implicit_activation(self):
        args=dict(profile_checks=[dict(kind='design',member='shaft',size='M10',standard=DIMENSIONS,
                                       compare=dict(d2=9.026,d3=8.16))])
        out=review_plan.review(args)
        self.assertFalse(out['issues'])
        self.assertEqual(out['standards'][0]['reference'], DIMENSIONS)
        self.assertFalse(out['manufacturing_approved'])
        args['profile_checks'][0]['compare']['d3']=8.376
        self.assertEqual(review_plan.review(args)['issues'][0][0],'thread_profile')
        self.assertNotIn('profiles',review_plan.review(review_plan.example()))
        for v in (0,-1,'1',True,None,math.nan,math.inf):
            with self.assertRaises(ValueError):
                check(dict(kind='whitworth',pitch=v))
