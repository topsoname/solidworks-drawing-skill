"""Independent machining datums and alternate size paths on analytic turned blanks."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_rough_contour import trace
from process_rough_stations import review
from process_turning_controls import compare, scheme, turn_plan
from rough_profile_cases import blind, sleeve, solid, stair, twin
from test_process_independent_shoulders import coplanar
from test_process_rough_stations import add


def setup(datum='-X', mode='common'):
    return dict(mode=mode,datum=datum)


def job(blank,rule):
    return dict(stage='rough_turning',units='mm',
                profile=dict(blank,config='trial',model_digest='9'*64),station_rule=rule)


def observed(plan):
    return [dict(name='dim'+str(i),faces=q['faces'],ends=q['ends'],span=q['value_mm'],reference=False)
            for i,q in enumerate(plan['axial'])]


class TurningControls(TestCase):
    def test_three_axes_two_directions_and_step_or_baseline(self):
        for axis,(sgn,mode) in product(range(3),product('+-',('common','chain'))):
            with self.subTest(axis=axis,sgn=sgn,mode=mode):
                source = stair(axis=axis,offset=(8,-14,30))
                data = job(source,setup(sgn+'XYZ'[axis],mode))
                before=deepcopy(data)
                r=turn_plan(data)
                self.assertEqual(before,data)
                self.assertTrue(r['complete'])
                self.assertFalse(r['approved'] or r['released'])
                d=r['plan']
                self.assertEqual(d['maximum_mm'],dict(length=44.,diameter=60.))
                self.assertFalse(d['section'])
                expected={'-common':[18,29],'+common':[15,26],'-chain':[18,11],'+chain':[15,11]}
                self.assertEqual([v['value_mm'] for v in d['axial']],[44]+expected[sgn+mode])
                data['profile']['faces'].reverse()
                data['profile']['section_rings']['edges'].reverse()
                self.assertEqual(turn_plan(data),r)

    def test_split_uses_real_shoulders_without_closing_the_middle(self):
        for match in [dict(ends_mm=[14,28]),dict(diameter_mm=58)]:
            r=turn_plan(job(twin(),dict(mode='split_chain',bridge=match)))
            self.assertTrue(r['complete'])
            rows=r['plan']['axial']
            self.assertEqual([a['faces'] for a in rows],[[0,8],[0,3],[5,8]])
            self.assertEqual(rows[2]['origin'],8)
            # Straight run of the left cylinder stops at the root tangent.
            self.assertEqual(r['plan']['diameters'][0]['straight'],[0,12])
            self.assertEqual(rows[1]['value_mm'],14)
        for match in [dict(diameter_mm=40),dict(ends_mm=[0,12]),dict(diameter_mm=1)]:
            self.assertEqual(turn_plan(job(twin(),dict(mode='split_chain',bridge=match)))['status'],'hold')

    def test_opposed_setups_keep_their_own_baselines(self):
        # Two shoulders on either side of the indirect segment. The two trees
        # give identical nominal geometry, but control different distances.
        points=[(0,0),(0,14),(19,14),(19,17),(54,17),(54,25),
                (63,25),(63,19),(100,19),(100,16),(116,16),(116,0)]
        for axis in range(3):
            blank=solid(points,axis=axis,offset=(-11,12,45))
            plans=[]
            for mode,target in [('split_common',[116,19,54,16,53]),('split_chain',[116,19,35,16,37])]:
                result=turn_plan(job(blank,dict(mode=mode,bridge=dict(diameter_mm=50))))
                self.assertTrue(result['complete'])
                plan=result['plan']
                marks=plan['axial']
                self.assertEqual([m['value_mm'] for m in marks],target)
                self.assertEqual(plan['section'],False)
                self.assertFalse(any(m['value_mm']==9 for m in marks))
                plans.append(plan)
            self.assertEqual([m['origin'] for m in plans[0]['axial']],[0,0,0,10,10])
            self.assertFalse(compare(plans[0],observed(plans[1]))['complete'])
            self.assertFalse(compare(plans[1],observed(plans[0]))['complete'])

    def test_require_direct_width_without_subtracting_two_marks(self):
        raw=solid([(0,0),(0,11),(22,11),(22,16),(33,16),(33,14),(51,14),
                   (51,19),(75,19),(75,12),(92,12),(92,0)])
        request=dict(mode='split_chain',bridge={'diameter_mm':28},
                     direct_segments=[{'diameter_mm':38},{'ends_mm':[22,33]}])
        plan=turn_plan(job(raw,request))
        self.assertTrue(plan['complete'])
        trial=turn_plan(job(raw,dict(request,mode='split_common')))
        self.assertFalse(trial['complete'])
        self.assertIn('24 mm',trial['checkpoints'][0]['detail'])
        self.assertIn('11 mm',trial['checkpoints'][0]['detail'])
        self.assertTrue(turn_plan(job(raw,dict(request,mode='split_common',
                                direct_segments=[{'diameter_mm':22},{'diameter_mm':24}])))['complete'])
        for selectors in (None,{},[None],[{'ends_mm':[22,32]}],
                          [{'diameter_mm':28}],[{'diameter_mm':32},{'ends_mm':[22,33]}]):
            self.assertFalse(turn_plan(job(raw,dict(request,direct_segments=selectors)))['complete'])

    def test_direct_step_uses_shoulders_not_cylindrical_tangencies(self):
        r=dict(mode='split_chain',bridge=dict(diameter_mm=58))
        for item,ok in (({'ends_mm':[0,14]},True),({'ends_mm':[0,12]},False),
                        ({'diameter_mm':40},False)):
            self.assertEqual(turn_plan(job(twin(),dict(r,direct_segments=[item])))['complete'],ok)

    def test_floor_follows_the_selected_datum_and_depth_still_follows_the_opening(self):
        for make,depth,sign,through in ((blind,11,'-',False),(sleeve,8,'+',True)):
            for origin in ('-X','+X'):
                r=turn_plan(job(make(),setup(origin)))['plan']
                self.assertTrue(r['section'])
                self.assertEqual(r['through'],through)
                d,=[d for d in r['axial'] if 'entry' in d]
                self.assertEqual(d['origin'],r['datum_face'])
                self.assertEqual(d['group'],'bore'+origin)
                self.assertEqual(d['depth_mm'],depth)
                same=sign==origin[0]
                self.assertEqual(d['role'],'depth' if same else 'bore_station')
                self.assertEqual(d['value_mm'],depth if same else r['maximum_mm']['length']-depth)
                self.assertEqual(len(r['axial']),len(r['planes'])-1)

    def test_reversed_multi_recess_chain_has_one_datum_and_each_entry_is_known(self):
        raw=solid([(12,0),(12,6),(4,6),(4,8),(0,8),(0,18),(46,18),(46,12),(41,12),(41,0)])
        q=scheme(trace(raw),setup('+X'))
        self.assertEqual([(r['origin'],r['target'],r['value_mm']) for r in q['axial'][1:]],
                         [(6,2,42),(6,0,34),(6,8,5)])
        self.assertEqual([(r['entry'],r['depth_mm']) for r in q['axial'][1:]],
                         [(4,4),(4,12),(6,5)])

    def test_equal_values_and_same_coordinates_never_exchange_a_bore_and_step(self):
        model=coplanar()
        add(model,'depth',2,0)
        result=review(**model,station_rule=setup())
        self.assertTrue(result['complete'])
        controls=result['path']['checked']
        self.assertEqual([d['role'] for d in controls],['overall','shoulder','depth'])
        self.assertEqual(controls[1]['ends'],controls[2]['ends'])
        self.assertNotEqual(controls[1]['faces'],controls[2]['faces'])
        other=review(**model,station_rule=setup('+X'))
        self.assertFalse(other['complete'])
        self.assertEqual({x['kind'] for x in other['checkpoints']},{'missing_span','unexpected_span'})

    def test_equal_size_wrong_wall_and_added_reference(self):
        raw=solid([(0,0),(0,18),(17,18),(17,12),(26,12),(26,18),(43,18),(43,0)])
        a=scheme(trace(raw),setup())
        b=scheme(trace(raw),setup('+X'))
        self.assertEqual([r['value_mm'] for r in a['axial']],[r['value_mm'] for r in b['axial']])
        result=compare(a,observed(b))
        self.assertFalse(result['complete'])
        self.assertEqual(len(result['checkpoints']),4)
        data=observed(a)
        self.assertTrue(compare(a,data+[dict(data[1],reference=True)])['complete'])
        data[1].update(reference=True)
        self.assertFalse(compare(a,data)['complete'])

    def test_wrong_stage_mismatched_axis_and_incomplete_inspection(self):
        for patch in (dict(stage='design'),dict(units='m'),dict(station_rule=setup('+Y')),
                      dict(station_rule=setup(mode='guess')),dict(station_rule={})):
            result=turn_plan(dict(job(stair(),setup()),**patch))
            self.assertEqual(result['status'],'hold')
            self.assertNotIn('plan',result)
        r=job(stair(),setup())
        r['profile']['section_rings']['edges'].pop()
        self.assertEqual(turn_plan(r)['status'],'hold')
