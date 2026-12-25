"""Close shoulder chains and a turned land interrupted by narrow recesses."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_turning_axis import axis_plan,verify_axis
from process_turning_face_axis import _order
from process_turning_layout import proposed
from process_turning_tips import conflicts,heads,strokes
from rough_profile_cases import solid
from test_process_chamfer_outline import face,support
from test_process_turning_layout import job


def grooves(**kwargs):
    return solid([(0,0),(0,13.5),(5.5,13.5),(6.5,12.5),(6.5,9),
                  (14.5,9),(14.5,12.5),(15.5,13.5),(18.5,13.5),(19.5,12.5),
                  (19.5,10),(23.5,10),(23.5,8),(27.5,8),(27.5,10),
                  (32.5,10),(32.5,8),(36.5,8),(36.5,10),(40.5,10),(42.5,8),(42.5,0)],
                 **kwargs)


def work(**kw):
    data=job(grooves,ratio=1.,**kw)
    data['station_rule']['mode']='chain'
    data['paper']['style']['tail']=6.35
    data['paper']['frame']=[-100,-100,320,320]
    return data


def chain(*widths, tail=4.45):
    x=0.
    out=[]
    for span in widths:
        out.append(heads([[x,10.],[x+span,10.]],1,[4.08]*2,[tail]*2))
        x+=span
    return out


class Tips(TestCase):
    def test_opposing_bases_can_overlap_even_when_their_tails_fit_separately(self):
        self.assertEqual(conflicts(chain(10,8,10)),{0:'facing_bases',1:'facing_bases'})
        self.assertEqual(conflicts(chain(10,9,10)),{})
        self.assertEqual(conflicts(chain(10,9)),{})
        self.assertEqual(conflicts(chain(7,5,tail=6.35)),{0:'outer_stroke'})
        self.assertEqual(conflicts(chain(7,5,tail=4.45)),{})
        self.assertEqual(conflicts(chain(4,7)),{0:'outer_stroke'})
        self.assertEqual(conflicts(chain(4)),{})

    def test_tail_of_a_dot_can_still_be_present_and_belongs_to_its_own_dimension(self):
        positions=[[5,10],[7,10]]
        marks=[[0.]*8+[kind] for kind in (1,3)]
        lines=[[5,10,0,-1,10,0],[7,10,0,5,10,0],[7,10,0,12,10,0],
               [5,10,0,5,20,0],[7.2,10,0,25,10,0],[7,10.1,0,80,10.1,0]]
        self.assertEqual(strokes(positions,0,marks,lines),[6,5])
        bad=chain(5,7)
        bad[1]['points'][0][1]+=.01
        with self.assertRaises(ValueError): conflicts(bad)

    def test_many_close_lengths_use_a_shared_dot_with_both_outer_ends_free(self):
        for axis,reverse,vertical in product(range(3),(False,True),(False,True)):
            data=work(axis=axis,vertical=vertical,reverse=reverse)
            plan=proposed(data)
            items=[p for p in plan['dimensions'] if p['role']=='shoulder']
            self.assertEqual(len(items),7)
            self.assertEqual([p['heads'] for p in items],[[1,3]]+[[3,3]]*5+[[3,1]])
            for a,b in zip(items,items[1:]):
                self.assertEqual(a['tips'][1],b['tips'][0])

    def test_template_study_knows_the_real_ends_of_the_axis(self):
        from test_process_turning_paper import sample,paper_plan
        data=sample(grooves)
        data['station_rule']['mode']='chain'
        study=paper_plan(data)
        trial,=[q for q in study['comparison'] if q['title']=='2:1']
        self.assertEqual(trial['reason'],'axis')
        self.assertTrue(study['complete'])
        actual=axis_plan(work())
        for option in study['plans']:
            self.assertEqual(option['paper'],'A4')
            self.assertEqual(option['scale'],1.)
            self.assertEqual(option['axis']['faces'],[q['face'] for q in actual['segments']])
            self.assertEqual(option['axis']['extension_mm'],actual['extension_mm'])
            self.assertEqual(option['axis']['overhang_mm'],[4.55,2.55])

    def test_choose_a_stable_support_before_extending_in_both_directions(self):
        for reverse,vertical in product((False,True),repeat=2):
            data=work(reverse=reverse,vertical=vertical)
            plan=axis_plan(data)
            ordered=_order(plan)
            self.assertEqual(plan['extension_mm'],4.55)
            self.assertEqual(len(ordered),4)
            self.assertEqual(ordered[0]['straight'],[11.5,19.5])
            for p,q in zip(plan['segments'],plan['segments'][1:]):
                self.assertLess(q['ends'][0]-p['ends'][1],2*plan['extension_mm']-.003)
            observed=support(data)
            with self.assertRaises(ValueError): verify_axis(data,observed)
            observed['auxiliary'][0]['targets']=[face(data['profile'],ordered[0]['face'])]
            answer=verify_axis(data,observed)
            self.assertEqual(sorted(answer['overhang_mm']),[2.55,4.55])
            extra=deepcopy(observed)
            extra['auxiliary']*=2
            with self.assertRaises(ValueError): verify_axis(data,extra)
