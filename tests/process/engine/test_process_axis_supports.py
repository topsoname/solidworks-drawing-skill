"""A real pair of opposed flanks on either side of a filleted interruption."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_turning_axis import axis_plan,verify_axis,_axis_pairs,_preferred,_Miss
from process_turning_native import _shape
from test_process_collar_rows import plan,A
from test_process_turning_axis import certificate


def swapped(request,side=0):
    proof=certificate(request)
    layout=axis_plan(request)
    left,right=layout['segments'][1:4:2]
    rows={r['name']:r for r in proof['auxiliary']}
    bridge=rows['axis2']
    # Use real endpoints and the named flanks of the adjacent cylinders,
    # independently of the planner that will read them.
    bridge['targets']=[rows['axis1']['targets'][side],rows['axis3']['targets'][1-side]]
    u,v=[(p+q)/2 for p,q in zip(left['ends'],right['ends'])]
    size=layout['extension_mm']
    k=layout['axis']
    for p,x in zip(bridge['native_center']['axis'],(v+size,u-size)):
        p[k]=x
    return proof,bridge


class AxisSupports(TestCase):
    def test_physical_contacts_and_true_length_on_every_projection(self):
        for axis,reverse,vertical,side in product(range(3),(False,True),(False,True),(0,1)):
            req=plan([A]*3,axis=axis,reverse=reverse,vertical=vertical)
            saved=deepcopy(req)
            proof,bridge=swapped(req,side)
            answer=verify_axis(req,proof)
            self.assertEqual(req,saved)
            self.assertEqual(answer['overhang_mm'],[2.,2.])
            labels=[p for p in answer['bindings'] if 'linked_faces' in p]
            only,=labels
            ops=answer['plan']['segments']
            self.assertEqual(only['linked_faces'],[ops[1]['face'],ops[3]['face']])
            self.assertEqual(only['covered'],ops[2]['face'])
            self.assertNotIn('face',only)
            self.assertAlmostEqual(only['display'][1]-only['display'][0],13.)
            self.assertTrue(verify_axis(req,certificate(req))['complete'])

    def test_solid_wall_near_the_target_or_coincident_ends_are_insufficient(self):
        req=plan([A]*3)
        for defect in ('cut_short','slope','off_axis','arc','box','same_side','shift','elsewhere'):
            proof,entry=swapped(req)
            targets=entry['targets']
            ends=entry['native_center']['axis']
            if defect=='cut_short':ends[0][0]-=.4
            if defect=='slope':ends[0][1]+=.1
            if defect=='off_axis':
                for p in ends:p[1]+=.5
            if defect=='arc':
                targets[0]=deepcopy(targets[0])
                targets[0][1]=3002
            if defect=='box':
                targets[1]=deepcopy(targets[1])
                targets[1][5][3][0]+=.25
            if defect=='same_side':
                targets[1]=next(p['targets'][0]for p in proof['auxiliary']if p['name']=='axis3')
            if defect=='shift':
                for p in ends:p[0]+=.4
            if defect=='elsewhere':
                targets[1]=next(p['targets'][1]for p in proof['auxiliary']if p['name']=='axis5')
            with self.subTest(defect=defect),self.assertRaises(ValueError):
                verify_axis(req,proof)

    def test_no_bridge_across_unequal_crests_or_a_wide_space(self):
        for req in [plan([A,(9,2,2,9),A]),plan([A]*3,spacing=22)]:
            layout=axis_plan(req)
            choices=_axis_pairs(layout,_shape(req))
            self.assertTrue(all(len(v)==1 for v in choices.values()))
            with self.assertRaises(ValueError):verify_axis(req,swapped(req)[0])

    def test_keep_direct_witness_before_fallback_and_report_real_failures(self):
        req=plan([A]*3)
        layout=axis_plan(req)
        target=layout['segments'][2]
        opts=_axis_pairs(layout,_shape(req))[target['face']]
        self.assertEqual(len(opts),3)
        for index in range(3):
            trace=[]
            def test(candidate,items):
                trace.append(candidate)
                if candidate is not opts[index]:raise _Miss('fillet instead of a straight line')
            self.assertIs(_preferred(opts,test,None),opts[index])
            self.assertEqual(trace,opts[:index+1])
        def wrong(candidate,items):
            raise ValueError('wrong view')
        with self.assertRaisesRegex(ValueError,'wrong view'):
            _preferred(opts,wrong,[])
        def missing(candidate,items):
            if items is None:raise _Miss('adjacent arc')
        with self.assertRaises(_Miss):_preferred(opts,missing,None)
        self.assertIs(_preferred(opts,missing,[]),target)

    def test_resolve_outlines_once_when_ordinary_view_has_not_loaded_yet(self):
        from process_turning_axis import _preflight
        attempts=[]
        def probe(shown):
            attempts.append('try')
            if 'load' not in attempts:
                raise _Miss('fresh view')
        answer=_preflight(self.fail,probe,False,pan=self.fail,
                          resolve=lambda:attempts.append('load'))
        self.assertEqual(answer,[1.])
        self.assertEqual(attempts,['try','load','try'])
        self.assertEqual(_preflight(self.fail,probe,False,resolve=self.fail),[1.])
        attempts.clear()
        with self.assertRaises(_Miss):
            _preflight(self.fail,probe,True,resolve=self.fail)

    def test_reloaded_but_still_unavailable_uses_existing_fallbacks(self):
        from process_turning_axis import _preflight
        events=[]
        def sample(items):
            if not events or events[-1]!=.824:
                raise _Miss()
        self.assertEqual(_preflight(events.append,sample,False,
                         resolve=lambda:events.append('load')),[1.,.824])
        self.assertEqual(events,['load',.824])
        def wrong(_):raise ValueError('other view')
        with self.assertRaisesRegex(ValueError,'other view'):
            _preflight(self.fail,wrong,False,resolve=self.fail)
