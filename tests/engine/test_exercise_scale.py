import unittest

from dimension_evidence import check
from exercise_scale import diagnose
import review_plan


def sample(vals,axes,known=()):
    data=dict(id='local',kind='practice_scale',measure_print=True,error_mm=.03,round_mm=1,observations=[])
    for i,(x,a) in enumerate(zip(vals,axes)):
        d={'id':str(i+1),'paper_mm':x,'axis':a}
        if i<len(known) and known[i]:d['given_mm']=known[i]
        data['observations'].append(d)
    return data


def integer_grid(lengths=(18.8,14.1,6.58,10.34,39.48,31.96)):
    return dict(sample(lengths,'xyxyxy'),grid_mm=1,scale_band=[.76,1.16])


class ExerciseScale(unittest.TestCase):
    def test_multiple_anchors_and_uncertainty(self):
        q=sample([18.,45.,30.,15.,22.51,9.5,10],'xxyyxyy',[20,50,30,15])
        r=check(q)
        self.assertEqual(r['ambiguous'],['6'])
        self.assertIn('print_aspect_changed',r['issues'])
        self.assertEqual(r['readings']['5']['exercise_mm'],25)
        self.assertEqual(r['readings']['7']['exercise_mm'],10)
        self.assertNotIn('exercise_mm',r['readings']['6'])
        self.assertNotIn('expected',r)

    def test_distinct_known_lengths_required(self):
        r=check(sample([29,29,12,34,6],'xxyyx',[30,30,15,30]))
        self.assertEqual(r['issues'],['print_anchor_missing_x','print_anchor_conflict_y'])
        self.assertFalse(r['readings'])

    def test_unique_guess_always_for_review(self):
        q=integer_grid()
        r=check(q)
        self.assertEqual(len(r['readings']),6)
        self.assertEqual(r['readings']['4'],dict(candidate_mm=11))
        self.assertEqual(r['scope'],'exercise_only')
        self.assertEqual(r['issues'],['unverified_print_grid'])
        packet=review_plan.example()
        packet['evidence_checks']=[q]
        rep=review_plan.review(packet)
        self.assertFalse(rep['manufacturing_approved'])
        self.assertEqual(rep['ai_review']['tasks'][0]['evidence']['id'],'local')

    def test_conflicting_ambiguous_or_unresolved(self):
        for q,issue in ((integer_grid([8,16,24,4,48]),'ambiguous'),
                        (integer_grid([18.74,14.02,6.5,10.52,39.2]),'inconsistent'),
                        (integer_grid([25,25,25,40]),'too_few_spans'),
                        (dict(integer_grid(),error_mm=.45),'below_resolution'),
                        (dict(integer_grid(),scale_band=[.0001,1],error_mm=.00001),'too_broad')):
            r=check(q)
            self.assertIn('print_grid_'+issue,r['issues'])
            self.assertFalse(r['readings'])

    def test_diagnosis_is_separate(self):
        q=sample([25.5,34,8.5],'xyx')
        d={'1':30,'2':40,'3':10}
        self.assertEqual(diagnose(q,d)['result'],'possible_common_rescale')
        bad=diagnose(q,{**d,'1':20})
        self.assertEqual(bad['result'],'no_common_scale')
        self.assertIn('1',bad['recheck'])
        self.assertFalse(check(q)['readings'])
        with self.assertRaises(ValueError):check(dict(q,compare=d))

    def test_same_span_in_multiple_views_is_checked_before_rounding(self):
        q=sample([13,37,13,37,13.18,13.03,4.62,4.62],'xxyyxyxy',[13,37,13,37])
        result=check(dict(q,links=[['5','6'],['7','8']],uniform=True))
        # Both would round to 13, yet their uncertainty intervals are disjoint.
        self.assertEqual(result['recheck'],[['5','6']])
        self.assertNotIn('5',result['readings'])
        self.assertEqual(result['readings']['7']['exercise_mm'],5)
        self.assertEqual(result['horizontal_over_vertical'],[1.,1.])
        for links in [[['1']], [['1','1']], [['1','20']], [['1','2'],['2','3']], '1,2']:
            with self.assertRaises(ValueError):check(dict(q,links=links))

    def test_common_stretch_requires_consistent_relative_scales(self):
        q=sample([20.,16.,30.,24.],'xyxy')
        q.update(links=[['1','2'],['3','4']])
        r=check(q)
        self.assertIn('print_aspect_changed',r['issues'])
        lo,hi=r['horizontal_over_vertical']
        self.assertLess(lo,1.25)
        self.assertGreater(hi,1.25)
        self.assertFalse(r['readings'])
        self.assertEqual(check(dict(q,uniform=True))['recheck'],q['links'])
        q['observations'][2]['paper_mm']=33
        r=check(q)
        self.assertEqual(r['recheck'],q['links'])
        self.assertIn('print_ratio_conflict',r['issues'])
        self.assertNotIn('horizontal_over_vertical',r)

    def test_same_axis_conflict_with_or_without_anchors(self):
        q=sample([20.,21.,10.,30.],'xxyy')
        self.assertEqual(check(dict(q,links=[['1','2']]))['recheck'],[['1','2']])
        q=sample([12.,30.,18.,45.,24.,36.],'xxyyxy',[12,30,12,30])
        r=check(dict(q,links=[['5','6']]))
        self.assertEqual(r['readings']['5']['exercise_mm'],24)
        self.assertEqual(r['readings']['6']['exercise_mm'],24)
        self.assertFalse(check(dict(q,links=[['5','6']],uniform=True))['readings'])

    def test_no_other_inputs(self):
        q=integer_grid()
        for p in ({'measure_print':False},{'id':' '},{'formula':True},{'error_mm':-1},
                  {'observations':[dict(q['observations'][0],given_mm=73)]},
                  {'observations':[q['observations'][0]]*5}):
            with self.assertRaises(ValueError):check(dict(q,**p))
