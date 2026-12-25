"""Synthetic reversing operation with a separate centre preparation."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def blank():
    return dict(method='stage_features',basis='synthetic sequence',at='one',
                features={'centre':dict(kind='center_hole', incoming='solid'),
                          'rim':dict(kind='journal', incoming='as_formed'),
                          'left':dict(kind='groove', incoming='solid'),
                          'right':dict(kind='groove', incoming='solid'),
                          'root':dict(kind='fillet', incoming='solid'),
                          'edge':dict(kind='chamfer', incoming='solid')},
                stages=[dict(id='prepare',changes={'centre':['solid','finished']}),
                        dict(id='one',locate={'centre':'finished'},inspect_from={'rim':'finished'},
                             steps=[dict(id='R',changes={'rim':'rough','root':'rough'}),
                                    dict(id='B',changes={'left':'finished'}),
                                    dict(id='F',changes={'rim':['rough','finished'],'edge':'finished'})]),
                        dict(id='two',locate={'centre':'finished'},clamp={'rim':'finished'},
                             steps=[dict(id='B',changes={'right':'finished'}),
                                    dict(id='C',inspect_from={'right':'finished'})])])


class Scope(TestCase):
    def test_when_the_same_operation_changes_the_diameter_twice(self):
        data=blank()
        original=deepcopy(data)
        result=recheck(data)
        self.assertEqual(result,recheck(data))
        self.assertEqual(original,data)
        self.assertEqual(result['status'],'review_only')
        self.assertFalse(any(result[k] for k in ('geometry_verified','approved','applied','released')))
        self.assertEqual(result['features']['rim']['changed_steps'],['R','F'])
        self.assertEqual(result['features']['rim']['after'],'finished')
        self.assertEqual(result['features']['rim']['retain_for'],
                         [dict(stage='two',step='B',roles=['clamp'])])
        self.assertEqual(result['features']['right']['next_step'],'B')
        self.assertEqual(result['selection']['solid'],['right'])
        self.assertEqual(result['selection']['carry'],['centre'])
        self.assertCountEqual(result['selection']['worked'],['rim','left','edge','root'])

    def test_pick_end_of_rough_turn_instead_of_setup_exit(self):
        data=blank()
        data['at']=dict(stage='one',through='R')
        r=recheck(data)
        self.assertEqual(r['features']['rim']['after'],'rough')
        self.assertEqual(r['features']['rim']['next_step'],'F')
        self.assertEqual(r['selection']['solid'],['left','right','edge'])
        self.assertEqual(r['selection']['worked'],['rim','root'])
        self.assertEqual(r['features']['centre']['roles'],['locate'])
        self.assertEqual(r['features']['rim']['roles'],[])

    def test_only_selected_cut_controls_are_new_in_that_step(self):
        data=blank()
        data['at']=dict(stage='one',start='B',through='B')
        r=recheck(data)
        self.assertEqual(r['selection']['carry'],['centre','rim','root'])
        self.assertEqual(r['selection']['worked'],['left'])
        self.assertEqual(r['features']['centre']['roles'],['locate'])
        self.assertEqual(r['features']['rim']['before'],'rough')
        self.assertEqual(r['features']['rim']['after'],'rough')
        data['at']=dict(stage='two',through='B')
        q=recheck(data)
        self.assertEqual(q['selection']['worked'],['right'])
        self.assertIn('left',q['selection']['carry'])
        self.assertEqual(q['features']['right']['retain_for'],
                         [dict(stage='two',step='C',roles=['inspect_from'])])

    def test_bad_transcription_or_contact_reports_the_exact_step(self):
        data=blank()
        data['records']=[dict(basis='wrong side',stage='one',step='F',when='before',
                              states={'left':'solid','right':'solid'}),
                         dict(basis='incoming',stage='one',when='before',states={'left':'solid'}),
                         dict(basis='exit',stage='one',when='after',states={'left':'finished'})]
        data['stages'][1]['steps'][2]['changes']['centre']='absent'
        r=recheck(data)
        self.assertEqual(r['status'],'hold')
        self.assertEqual([c['matches'] for c in r['records']],[False,True,True,True])
        self.assertCountEqual(r['selection']['unresolved'],['left','centre'])
        self.assertEqual(r['features']['left']['after'],'finished')
        self.assertEqual([(c['code'],c['stage'],c['step']) for c in r['issues']],
                         [('contact_cut','one','F'),('reference','two','B'),('record','one','F')])

    def test_cannot_turn_an_unknown_or_removed_region_into_stock(self):
        data=blank()
        data['features']['left']['incoming']='unknown'
        data['features']['right']['incoming']='absent'
        r=recheck(data)
        self.assertCountEqual(r['selection']['unresolved'],['left','right'])
        self.assertNotIn('left',r['selection']['worked'])
        self.assertEqual(r['features']['right']['at_route_end'],'unknown')

    def test_bad_boundaries_and_polluted_state(self):
        for which in ('steps','duplicate','outside','order','both','contact','kind','missing','empty','record'):
            with self.subTest(case=which),self.assertRaises(ValueError):
                data=blank()
                stage=data['stages'][1]
                if which=='steps':stage['steps']=[]
                if which=='duplicate':stage['steps'][-1]['id']='B'
                if which=='outside':data['at']=dict(stage='one',through='C')
                if which=='order':data['at']=dict(stage='one',start='F',through='R')
                if which=='both':stage.update(changes={'rim':['as_formed','rough']})
                if which=='contact':stage['steps'][1].update(clamp={'centre':'finished'})
                if which=='kind':data['features']['left']['kind']='any'
                if which=='missing':data['at']=dict(stage='two')
                if which=='empty':stage['steps'][0].pop('changes')
                if which=='record':data['records']=[dict(basis='wrong stage',stage='two',step='F',
                                                        when='before',states={'left':'solid'})]
                recheck(data)
