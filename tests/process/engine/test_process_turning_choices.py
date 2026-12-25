"""Axial datum restarts compared to independently enumerated control paths."""
from copy import deepcopy
from fractions import Fraction as F
from itertools import product
from unittest import TestCase

from process_rough_contour import trace
from process_turning_choices import GRADE,alternatives,review_alternatives
from process_turning_controls import scheme,compare,turn_plan
from rough_profile_cases import solid,sleeve,twin
from test_process_turning_controls import job,observed
from test_process_turning_tips import grooves

RULE={'form':'ordinary_45'}


def specimen(part=None,**extra):
    raw=job(part or grooves(),{})
    raw.pop('station_rule')
    return dict(raw,basis=GRADE,bevel_rule=RULE,**extra)


def brute(split):
    # Independent enumeration in tenths. Each shoulder either follows its
    # neighbour or starts from the current end. Each branch has a known sign.
    stations=[0,65,145,195,235,275,325,365,425]
    lengths=[55,80,30,40,40,50,40,40]
    trims=[2,0,4,0,0,0,0,2]
    arms=(list(range(split+1)),list(range(8,split,-1)))
    targets=[i for arm in arms for i in arm[2:]]
    results=[]
    for mask in product((0,1),repeat=len(targets)):
        chosen={i for i,y in zip(targets,mask) if y}
        sums={0:{},8:{8:3}}
        for arm in arms:
            for a,b in zip(arm,arm[1:]):
                start=arm[0] if b in chosen else a
                delta=stations[b]-stations[start]
                tol=1 if abs(delta)<=60 else 2 if abs(delta)<=300 else 3
                sums[b]={**sums[start],b:tol if delta>0 else -tol}
        spread=[]
        indirect=0
        for i,x in enumerate(lengths):
            diff=[sums[i+1].get(k,0)-sums[i].get(k,0) for k in range(9)]
            if i in (1,4,6) and sum(d!=0 for d in diff)>1:
                indirect+=1
            spread.append(F(sum(map(abs,diff))+trims[i],x))
        results.append((indirect,max(spread),len(chosen)))
    return min(results)


class AxialChoice(TestCase):
    def test_an_explicit_choice_is_identical_in_scheme_paper_and_actual_projection(self):
        from process_turning_paper import paper_plan
        from process_turning_sheet import turn_layout
        from test_process_turning_paper import sample as sheet
        from test_process_turning_tips import work
        q=specimen(datum='+X')
        best=alternatives(q)['plans'][0]
        mode=dict(mode='auto',basis=GRADE,datum='+X',bevel_rule=RULE)
        request=work(offset=(0,0,0))
        request['station_rule']=mode
        centered=scheme(trace(request['profile']),mode)
        self.assertEqual(centered['selection'],best)
        for_v=turn_layout(dict(request=request,bevel_rule=RULE))
        self.assertTrue(for_v['complete'],for_v['checkpoints'])
        self.assertEqual(for_v['plan']['linear']['selection'],best)
        sheet_job=sheet(grooves)
        sheet_job['station_rule']=mode
        choice=paper_plan(sheet_job)
        self.assertTrue(choice['complete'],choice['checkpoints'])
        self.assertEqual(choice['selection'],best)
        request['station_rule']=dict(mode,minimums=[dict(face=best['lands'][0]['face'],minimum_mm=9)])
        rejected=turn_layout(dict(request=request,bevel_rule=RULE))
        self.assertFalse(rejected['complete'])
        self.assertIn('direct_low_mm',str(rejected['checkpoints']))

    def test_check_the_chosen_control_against_independent_drawing_terms_and_trims(self):
        from process_turning_choices import verify_choice
        from test_process_turning_lands import sample
        for fn in (grooves,twin):
            p,t=sample(fn)
            mode=dict(mode='auto',basis=GRADE,datum='-X',bevel_rule=RULE)
            plan=scheme(p,mode)
            t['axial']=[dict(name='d'+str(i),faces=r['faces'],ends=r['ends'],reference=False,
                             printed_mm=str(r['value_mm'])) for i,r in enumerate(plan['axial'])]
            visible=dict(linear=dict(observed=t),bevels=dict(observed=dict(measurements=t['chamfer'])),
                         radii=dict(verified=t['radius']))
            r=verify_choice(p,mode,plan['selection'],visible)
            self.assertTrue(r['complete'],r['checkpoints'])
            moved=deepcopy(plan['selection'])
            moved['lands'][0]['straight_mm'][1]='0'
            changed=verify_choice(p,mode,moved,visible)
            self.assertFalse(changed['complete'])
            self.assertEqual(changed['checkpoints'][0]['kind'],'axial_change')
            del moved['lands'][-1]
            with self.assertRaises(ValueError):
                verify_choice(p,mode,moved,visible)

    def test_held_choices_locate_the_competing_control(self):
        problem=dict(direct_segments=[dict(ends_mm=[27.5,32.5])],from_end_mm=[32.5])
        held=alternatives(specimen(datum='-X',**problem))
        self.assertEqual(held['checkpoints'][0]['reasons'][0]['kind'],'two_origins')
        held=alternatives(specimen(bridge=problem['direct_segments'][0],**problem))
        self.assertEqual(held['checkpoints'][0]['reasons'][0]['kind'],'closed_loop')
        held=alternatives(specimen(datum='+X',minimums=[dict(face=1,minimum_mm=5.2)]))
        reason,=held['checkpoints'][0]['reasons']
        self.assertEqual(reason['direct_low_mm'],'5.1')
        self.assertEqual(reason['required_mm'],'5.2')

    def test_best_station_route_matches_exhaustive_search_with_correlated_terms(self):
        stops=[0.,6.5,14.5,19.5,23.5,27.5,32.5,36.5,42.5]
        for split in range(8):
            x=specimen(bridge=dict(ends_mm=stops[split:split+2]))
            copy=deepcopy(x)
            result=alternatives(x)
            self.assertEqual(x,copy)
            self.assertFalse(result['approved'] or result['released'])
            self.assertEqual(result['status'],'plan_only')
            want=brute(split)
            item=result['plans'][0]
            self.assertEqual((item['indirect_grooves'],F(item['largest_fraction']),
                              item['restarts']),want)
            for candidate in result['plans']:
                plan=scheme(trace(x['profile']),candidate['station_rule'])
                self.assertEqual(len(plan['axial']),len(plan['planes'])-1)
                self.assertTrue(compare(plan,observed(plan))['complete'])
                self.assertEqual(len(candidate['lands']),8)

    def test_origin_retained_as_requested_and_independent_extreme_lengths(self):
        for axis,sign in product(range(3),'-+'):
            key=sign+'XYZ'[axis]
            raw=specimen(grooves(axis=axis,offset=(7,10,19)),datum=key)
            x=(7,10,19)[axis]
            out=alternatives(raw)
            best=out['plans'][0]
            self.assertEqual(best['station_rule']['datum'],key)
            self.assertEqual(best['station_rule']['from_end_mm'],[x+(32.5 if sign=='-' else 19.5)])
            self.assertEqual(best['lands'][-1]['straight_mm'],
                             ['3.1','4.9'] if sign=='-' else ['3.7','4.3'])
            self.assertEqual([t['direct'] for t in best['lands'] if t['slot']],[True]*3)
            old,=[q for q in out['plans'] if q['station_rule']['mode']=='chain']
            self.assertEqual(old['lands'][-1]['straight_mm'],
                             ['2.6','5.4'] if sign=='-' else ['3.7','4.3'])
            self.assertGreater(F(old['largest_fraction']),F(best['largest_fraction']))

    def test_specified_minimum_and_direct_span_can_exclude_the_first_candidate(self):
        q=specimen(datum='-X')
        option=alternatives(q)['plans'][0]
        middle=option['lands'][5]
        self.assertFalse(middle['direct'])
        for constraint in [dict(minimums=[dict(face=middle['face'],minimum_mm=4.6)]),
                           dict(direct_segments=[dict(ends_mm=middle['ends_mm'])])]:
            r=alternatives(dict(q,**constraint))
            self.assertTrue(r['complete'])
            self.assertNotEqual(r['plans'][0]['station_rule'],option['station_rule'])
            self.assertTrue(all(v['lands'][5]['direct'] for v in r['plans']))
        r=alternatives(dict(q,minimums=[dict(face=middle['face'],minimum_mm=4.95)]))
        self.assertFalse(r['complete'])
        self.assertEqual(r['checkpoints'][0]['kind'],'axial_constraints')
        self.assertEqual(r['plans'],[])

    def test_a_mandatory_end_measurement_and_groove_are_never_silently_removed(self):
        q=specimen(datum='-X',from_end_mm=[19.5,32.5])
        r=alternatives(q)
        self.assertTrue(r['complete'])
        self.assertTrue(all({19.5,32.5}<=set(v['station_rule']['from_end_mm'])for v in r['plans']))
        q['direct_segments']=[dict(ends_mm=[14.5,19.5])]
        self.assertFalse(alternatives(q)['complete'])
        self.assertFalse(alternatives(specimen(datum='-X',direct_segments=[dict(ends_mm=[36.5,42.5])]))['complete'])

    def test_real_planes_and_valid_size_basis_only(self):
        q=specimen(datum='-X')
        for x in [dict(bridge=dict(diameter_mm=18)),dict(datum='-Z'),dict(basis='m'),dict(bevel_rule={}),
                  dict(from_end_mm=[19.5,19.5]),dict(from_end_mm=[42.5]),dict(from_end_mm=[40.5]),
                  dict(minimums=[dict(face=999,minimum_mm=1)]),dict(stage='finished')]:
            self.assertFalse(review_alternatives(dict(q,**x))['complete'],x)
        q.pop('bevel_rule')
        self.assertFalse(review_alternatives(q)['complete'])
        for x in [[],[6.5],[42.5],[14.5,14.5],[float('nan')],[True],[5.5]]:
            trial=job(grooves(),dict(mode='mixed',from_end_mm=x,datum='-X'))
            self.assertFalse(turn_plan(trial)['complete'],x)

    def test_single_land_attachment_and_internal_steps_unchanged(self):
        one=solid([(0,0),(0,10),(30,10),(30,0)])
        for part in [one,sleeve(),twin()]:
            job0=specimen(part,datum='-X')
            result=alternatives(job0)
            self.assertTrue(result['complete'])
            old=scheme(trace(part),dict(datum='-X',mode='chain'))
            for choice in result['plans']:
                new=scheme(trace(part),choice['station_rule'])
                self.assertEqual([s for s in old['axial'] if s['role']=='depth'],
                                 [s for s in new['axial'] if s['role']=='depth'])
                self.assertTrue(new['axial'][0]['role']=='overall')
                self.assertEqual(new['diameters'],old['diameters'])
        self.assertTrue(alternatives(specimen(one,datum='+X',
                                direct_segments=[dict(diameter_mm=20)]))['complete'])
