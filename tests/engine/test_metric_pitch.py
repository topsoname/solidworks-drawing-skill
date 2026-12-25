import unittest
from metric_pitch import compare,screen,SERIES,review
from thread_specs import THREAD,callout,with_grade,thread_fields,depth_only,parts,identity
import review_plan as plan


class MetricReview(unittest.TestCase):
    def test_scope_pitch_and_retaining_source(self):
        self.assertEqual(screen('M12',standard=SERIES)['pitch'],1.75)
        for ref in [None,'ISO 261','GB/T 193-1981','special']:
            self.assertNotIn('pitch',screen('M12',standard=ref))
        self.assertEqual(screen('M12×2',standard=SERIES)['status'],'above_coarse')
        self.assertEqual(screen('M15',standard=SERIES)['status'],'missing')
        self.assertEqual(screen('M15x1.5',standard=SERIES)['status'],'listed_fine')
        self.assertEqual(screen('M13x0.5',standard=SERIES)['status'],'unverified')
        self.assertEqual(screen('M8x0.5',standard=SERIES)['status'],'unverified')
        self.assertEqual(screen('M3.5x0.600',standard=SERIES)['status'],'explicit_coarse')
        self.assertEqual(screen('M14x1.25',standard=SERIES)['status'],'specific_use')
        for bad in ['M6-6H-LH-S','M4-6H6g','M8-6g','M4x30','M8x0','M10×2(P1)']:
            out=screen(bad,'hole',SERIES)
            self.assertTrue(out['issues'],bad)
            self.assertEqual(out['source'],bad)
            self.assertNotIn('replacement',out)

    def test_thread_suffix_survives_native_text_changes(self):
        z='<HOLE-DEPTH>'
        txt='3-M16 × 1.50 - 6H - L - LH'+z+'9<MOD-DIAM>14.5'+z+'18'
        self.assertEqual(callout(txt),(3,'M16x1.5-L-LH','6H',9.))
        self.assertEqual(THREAD.match(txt)[3],'9')
        self.assertEqual(with_grade(callout(txt)[1],'6H'),'M16x1.5-6H-L-LH')
        self.assertEqual(depth_only(txt,3,'11'),txt.replace(z+'9',z+'11'))
        for s in ['M10-LH','M12-S','M10-6H-L','M10-6H-S-LH','M12-L-LH']:
            self.assertTrue(parts(s))
            self.assertEqual(THREAD.match(s)[2],s)
        for s in ['M12-LH-S','M12-LHH','M12-S-L','M6×Ph3P1']:
            self.assertIsNone(THREAD.match(s))
            self.assertIsNone(parts(s))
        a=dict(kind='thread',spec='M10-6H-S-LH')
        self.assertNotEqual(identity(a),identity(dict(a,spec='M10-6H-L-LH')))

    def test_start_count_and_real_pairs(self):
        m='M16xPh4P2-7H-L-LH'
        self.assertEqual(screen(m,'hole',SERIES)['starts'],2)
        self.assertTrue(screen('M16xPh5P2-7H','hole',SERIES)['issues'])
        pair=compare(m,'M16×2-6g-LH',SERIES)
        self.assertEqual(pair['issues'],['配对件线数不一致'])
        self.assertFalse(compare(m,'M16×Ph4P2-6g-L-LH',SERIES)['issues'])
        self.assertFalse(screen('M8-6H/5g6g','pair',SERIES)['issues'])
        self.assertTrue(screen('M8-6g/6H','pair',SERIES)['issues'])
        self.assertEqual(compare('M12','M12x2-LH',SERIES)['issues'][-2:],
                         ['配对件螺距不一致','配对件旋向不一致'])

    def test_wizard_uses_only_declared_standard(self):
        for size in ['M12x2','M15']:
            w=dict(FastenerSize=size)
            self.assertFalse(thread_fields(w)['thread_problem'])
            self.assertFalse(thread_fields(dict(w,Standard2=9))['thread_problem'])
            result=thread_fields(dict(w,Standard2=13))
            self.assertEqual(result['spec'],size)
            self.assertIn(SERIES,result['thread_problem'])
        for size in ['M8x0.5','M12','M15x1.5','M12x1-6H-S-LH']:
            self.assertFalse(thread_fields(dict(FastenerSize=size,Standard2=13))['thread_problem'])

    def test_pair_review_needs_no_dummy_physical_holes(self):
        pairs=[dict(id='a',hole='M8-6H',shaft='M8x1.25-6g'),
               dict(id='b',hole='M8-6H-LH',shaft='M8-6g-LH')]
        job=dict(thread_pairs=pairs,thread_standard=SERIES)
        self.assertFalse(plan.review(job)['issues'])
        pairs[0]['shaft']='M8-6g-LH'
        bad=plan.review(job)
        self.assertEqual(len(bad['issues']),1)
        self.assertEqual(bad['issues'][0][2],'a')
        self.assertFalse(bad['manufacturing_approved'])
        for d in [{'thread_checks':[{}]},{'thread_checks':[{'size':'foo'}]},
                  dict(job,resolution=.001,callouts=[{}])]:
            with self.assertRaises(ValueError):plan.review(d)
        single=dict(thread_checks=[dict(size='M12x2',standard=SERIES)])
        self.assertEqual(plan.review(single)['issues'][0][0],'metric_thread')
        self.assertEqual(plan.review(dict(thread_checks=[dict(size='Tr24x5-7g')]))['issues'][0][0],
                         'trapezoidal_thread')

    def test_inventory_repeated_members_not_repeated_warnings(self):
        job=plan.example()
        job['thread_standard']='GB/T 193—2003'
        for row in job['holes']+job['callouts']:row['thread']['size']='M5x1'
        self.assertEqual(len(list(review(job))),1)
        self.assertEqual(len(plan.review(job)['issues']),1)
