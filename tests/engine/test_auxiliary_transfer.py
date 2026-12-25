"""Signed transfer of measured vertices, independent of option order."""
from copy import deepcopy
from math import dist
from unittest import TestCase

from dimension_evidence import check


def problem():
    footprint=[[0,0],[8,0],[8,6],[4,6],[4,2],[0,2]]
    def candidate(sign,dx):
        def p(x,y):return [dx+x+.6*y*sign,20-.75*x+.8*y*sign]
        ring=[p(*r) for r in footprint]
        return dict(outline=(ring[3:]+ring[:3])[::-1],marks={'pin':p(2,1)})
    return dict(id='ramp',kind='auxiliary_transfer',parent='F',source='U',
                trace=[[0,6],[8,0]],aligned_at=[8,4],outline=footprint,marks={'pin':[2,1]},
                principal=dict(views=dict(F=[30,32],R=[0,32],U=[30,-12])),
                options=dict(left=candidate(1,60),right=candidate(-1,-25)))


def inclined():
    return dict(id='s',kind='auxiliary_transfer',method='third',parent='F',source='U',
                parent_outline=[[0,0],[4,-2],[4,-5],[0,-3]],
                outline=[[0,0],[4,0],[4,4],[0,4]],
                marks={'pin':[1,3]},parent_marks={'pin':[1,-2.75]},
                passes=[dict(side=[4,-2]),dict(side=[0,1])])


class Secondary(TestCase):
    def test_both_folds_preserve_actual_lengths_and_separate_superposed_points(self):
        q=inclined()
        d=check(q)
        self.assertFalse(d['issues'])
        edge=d['intermediate']
        self.assertLess(edge['max_trace_error'],1.e-8)
        self.assertLess(dist(*edge['vertices'][:2]),1.e-8)
        shape=d['true_shape']['outline']
        self.assertAlmostEqual(dist(*shape[:2]),20**.5)
        self.assertAlmostEqual(dist(*shape[1:3]),5.)
        self.assertAlmostEqual(d['true_area'],464**.5)
        self.assertFalse(d['same_from_reverse'])
        q['options']=dict(p=d['true_shape'])
        q.pop('method')
        q['passes']=[dict(arrow=x['frame']['arrow_in_parent']) for x in (edge,d)]
        self.assertEqual(check(q)['candidate'],'p')
        q['passes'][1]['arrow']=[-t for t in q['passes'][1]['arrow']]
        other=check(q)
        self.assertNotIn('candidate',other)
        self.assertTrue(other['comparisons']['p']['reverse_matches'])

    def test_missing_or_unpaired_landmarks_and_skew_ring(self):
        q=inclined()
        bad=deepcopy(q)
        bad['marks']['pin'][0]+=1
        self.assertIn('paired_points_conflict',check(bad)['issues'])
        bad=deepcopy(q)
        bad['parent_outline'][1][1]+=.5
        self.assertIn('nonplanar',check(bad)['issues'])
        self.assertIn('off_plane_landmark',check(dict(q,parent_marks={'pin':[1,-1]}))['issues'])
        for edit in [dict(passes=[]),dict(passes=[dict(arrow=[0,1])]*2),
                     dict(parent_marks={}),dict(aligned_at=[2,0]),dict(method='reverse')]:
            with self.assertRaises(ValueError):check(dict(q,**edit))


class Transfer(TestCase):
    def test_first_third_reflection_preserves_lengths_not_landmarks(self):
        job=problem()
        before=deepcopy(job)
        out=check(job)
        self.assertEqual(job,before)
        self.assertEqual(out['issues'],[])
        self.assertEqual(out['method'],'first')
        self.assertEqual(out['candidate'],'right')
        self.assertTrue(out['comparisons']['left']['reverse_matches'])
        self.assertFalse(out['same_from_reverse'])
        self.assertAlmostEqual(out['true_area'],40.)
        self.assertAlmostEqual(dist(*out['true_shape']['outline'][:2]),10.)
        job['principal']=dict(views=dict(F=[20,0],U=[20,10],R=[38,0]))
        job['trace'].reverse()
        self.assertEqual(check(job)['candidate'],'left')
        job['method']='first'
        self.assertEqual(check(job)['issues'],['principal_conflict'])

    def test_side_source_unaligned_arrow_and_bad_span(self):
        q=problem()
        q.pop('principal')
        q.pop('aligned_at')
        q.update(arrow=[3,4],source='R',outline=[[y,6-.75*x] for x,y in q['outline']],
                 marks={'pin':[1,4.5]})
        self.assertEqual(check(q)['candidate'],'right')
        q['options']['right']['marks']['pin'][0]+=.15
        d=check(q)
        self.assertIn('no_matching_face',d['issues'])
        self.assertEqual(d['comparisons']['right']['offset_landmarks'],['pin'])
        q['trace'][0]=[.8,5.4]
        self.assertIn('trace_span_conflict',check(q)['issues'])
        with self.assertRaises(ValueError):check(dict(q,arrow=[0,-1]))

    def test_symmetric_boundary_does_not_imply_symmetric_drilling(self):
        q=problem()
        q.pop('options')
        q['outline']=q['outline'][:3]+[[0,6]]
        self.assertFalse(check(q)['same_from_reverse'])
        q.pop('marks')
        self.assertTrue(check(q)['same_from_reverse'])
        q.update(arrow=[-3,-4])
        self.assertIn('arrow_placement_conflict',check(q)['issues'])

    def test_refuse_crossed_uncalibrated_or_ambiguous_data(self):
        q=problem()
        for change in [dict(source='B'),dict(arrow=[0,0]),dict(aligned_at=[4,3]),
                       dict(trace=[[1,1],[1,6]]),dict(outline=[[0,0],[3,4],[0,4],[3,0]]),
                       dict(options=[]),dict(outline=[[0,0],[4,0],[2,0],[2,2]]),
                       dict(units='in'),dict(resolution=0)]:
            with self.subTest(change=change),self.assertRaises(ValueError):
                check(dict(q,**change))
        q['options']['another']=q['options']['right']
        self.assertIn('multiple_matching_faces',check(q)['issues'])
        q['options']['left'].pop('marks')
        self.assertIn('unpaired_landmarks',check(q)['issues'])
