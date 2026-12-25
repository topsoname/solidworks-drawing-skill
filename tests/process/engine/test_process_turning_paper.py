from copy import deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase

from process_projection import vector
from process_slot_layout import _overlap
from process_turning_paper import _legal_x, paper_plan, review_paper, verify_paper
from process_turning_projection import _line
from rough_profile_cases import solid, twin, stair, blind, groove, sleeve


def form():
    return dict(paper='A4',frame=[10,10,280,190],field=[10,65,280,190],
                fixed=[[120,10,280,60]],line_mm=.4)


def sample(make=blind):
    ref={'front':'+Z','up':'+Y'}
    if make in (blind,sleeve):
        ref.update(parent_from='-X')
    return dict(profile=make(),stage='rough_turning',units='mm',
                station_rule=dict(mode='common',datum='-X'),reference=ref,
                style=dict(height=3.5,advance=2.,first=10.,step=7.,arrow=4.,tail=5.),
                templates=[form()],notes_mm=[49,21])


def observations(plan):
    obs=[]
    for row in plan['views']:
        name=row['kind']
        a,b={'main':(7,0),'end':(7,1),'section':(2,2)}[name]
        rotation=[vector(d)[i] for i in range(3) for d in row['basis']]
        x,y=row['origin_mm']
        transform=rotation+[x*.001,y*.001,.1,plan['scale'],0,0,0]
        obs.append(dict(matrix=transform,name=name,type=a,alignment=b,visible=True,
                        parent='end' if b==2 else None,scale=plan['scale']))
    return deepcopy(dict(paper=plan['paper'],title=plan['title'],sheet=plan['ratio'],
                         views=obs,notes=plan['notes']['anchor'],
                         caption=plan['caption']['anchor'] if plan['caption'] else None))


class Paper(TestCase):
    def test_new_projected_curves_are_evaluated_before_measurement(self):
        from process_turning_projection import _load_outlines
        called=[]
        def edge(kind,surface):
            class Face:
                @property
                def GetSurface(self):
                    called.append(surface)
                    return NS(Identity=surface)
            return NS(GetStartPoint=NS(ArrayData=[0.,0.,0.]),
                      GetEndPoint=NS(ArrayData=[.08,0.,0.]),
                      GetCurve=NS(Identity=kind),GetFace=Face())
        actual=[None,edge(3002,4005),edge(3001,4002),edge(3002,4005)]
        view=NS(GetVisibleComponents=('part',),GetVisibleEntities2=lambda c,t:actual)
        _load_outlines(view,lambda x:x)
        self.assertEqual(called,[4005,4002,4005])
        actual.pop(2)
        with self.assertRaises(ValueError):_load_outlines(view,lambda x:x)
        view.GetVisibleComponents=('a','b')
        with self.assertRaises(ValueError):_load_outlines(view,lambda x:x)

    def test_end_and_section_only_for_internal_features(self):
        for model in (twin,stair,groove,blind,sleeve):
            with self.subTest(profile=model):
                request=sample(model)
                before=deepcopy(request)
                answer=paper_plan(request)
                self.assertTrue(answer['complete'])
                self.assertFalse(answer['released'] or answer['approved'])
                self.assertEqual(answer['status'],'plan_only')
                self.assertEqual(request,before)
                expected=['end','section'] if model in (blind,sleeve) else ['main']
                for plan in answer['plans']:
                    self.assertEqual([v['kind']for v in plan['views']],expected)
                    self.assertTrue(verify_paper(plan,**observations(plan))['complete'])
                    self.assertTrue(plan['controls'])
                    self.assertEqual(sum(p['role']=='overall'for p in plan['controls']),1)
                    self.assertNotIn('targets',str(plan))
                    if len(expected)==2:
                        first,second=plan['views']
                        self.assertEqual(first['axis_point'][1],second['axis_point'][1])
                        self.assertLess(first['box'][2],second['box'][0])
                        self.assertEqual(second['alignment'],'horizontal_center')

    def test_avoid_a_dominant_empty_column_only_at_the_same_scale(self):
        from process_turning_paper import _preference
        def layout(corner,space,cost,title='1:2'):
            return dict(paper='A4',title=title,notes=dict(corner=corner),
                        spacing=dict(horizontal=space),balance=cost)
        left=layout('left',[30,30,30],0)
        right=layout('right',[20,20,50],.03)
        self.assertEqual(_preference([right,left])['index'],1)
        self.assertEqual(_preference([layout('right',[25,25,40],.01),left])['index'],0)
        self.assertEqual(_preference([right,dict(left,title='1:5')])['index'],0)
        self.assertEqual(_preference([right,dict(left,paper='A3')])['index'],0)
        self.assertEqual(_preference([right])['index'],0)
        self.assertEqual(_preference([left])['index'],0)

    def test_scale_too_large_after_chains_is_rejected(self):
        req=sample(twin)
        answer=paper_plan(req)
        one,two=answer['comparison'][:2]
        self.assertEqual(one['title'],'2:1')
        self.assertGreater(one['natural_mm'][1],125)
        self.assertEqual(two['title'],'1:1')
        self.assertEqual(answer['plans'][0]['title'],'1:1')

    def test_prefer_right_keep_left_when_right_interferes(self):
        req=sample()
        self.assertEqual(paper_plan(req)['plans'][0]['notes']['corner'],'right')
        req['templates'][0]['fixed'].append([210.,55.,280.,161.])
        chosen=paper_plan(req)['plans'][0]
        self.assertEqual(chosen['notes']['corner'],'left')
        self.assertFalse(_overlap(chosen['body'],chosen['notes']['box']))

    def test_only_take_larger_template_if_needed(self):
        a4=form()
        a3=dict(paper='A3',field=[10,65,398,265],frame=[10,10,398,265],
                fixed=[[220.,10.,397.,64.]],line_mm=.4)
        req=sample()
        req['templates']=[a3,a4]
        self.assertEqual(paper_plan(req)['plans'][0]['paper'],'A4')
        # A thin relief cannot print on the smaller field at a permitted scale.
        req['profile']=solid([(0,0),(0,70),(70,70),(70,70.6),(180,70.6),(180,0)])
        req['reference'].pop('parent_from')
        trial=paper_plan(req)
        self.assertEqual(trial['plans'][0]['paper'],'A3')
        req['templates']=[a4]
        answer=paper_plan(req)
        self.assertEqual(answer['status'],'hold')
        self.assertEqual(answer['plans'],[])

    def test_all_obstacles_must_be_outside_moved_boxes(self):
        blocks=[[1.,-1.,3.,1.],[8.,-1.,11.,1.]]
        spans=_legal_x((-9,20),[[0.,0.,2.,2.]],0.,blocks)
        self.assertEqual(spans,[(-9,-1.),(3.,6.),(11.,20)])
        self.assertEqual(_legal_x((-9,20),[[0.,0.,2.,2.]],3.,blocks),[(-9,20)])

    def test_unusable_form_cannot_hide_as_an_ordinary_trial(self):
        for value in ('paper','units','stage','field','line','fixed','direction','parent','extra'):
            with self.subTest(value=value):
                req=sample()
                form4=req['templates'][0]
                if value=='paper':form4['paper']='A5'
                if value=='units':req['units']='inch'
                if value=='stage':req['stage']='finished'
                if value=='field':form4['field'][3]+=100.
                if value=='line':form4['line_mm']=False
                if value=='fixed':form4['fixed'][0][0]=-1.
                if value=='direction':req['reference']['front']='+X'
                if value=='parent':del req['reference']['parent_from']
                if value=='extra':req['obsolete']=True
                with self.assertRaises(ValueError):paper_plan(req)

    def test_nonzero_axis_origin_and_a_reversed_reference(self):
        req=sample()
        req['profile']=blind(axis=2,offset=(13,-5,94))
        req['station_rule']['datum']='-Z'
        req['reference']=dict(front='+X',up='+Y',parent_from='+Z')
        plan=paper_plan(req)['plans'][0]
        self.assertEqual(plan['views'][1]['basis'][0],'-Z')
        a,b=_line(plan)
        self.assertAlmostEqual(a[0],13.)
        self.assertAlmostEqual(b[0],13.)
        self.assertAlmostEqual((a[1]+b[1])/2,-5.)
        self.assertGreater(a[1]-b[1],46)
        self.assertAlmostEqual(plan['views'][1]['origin_mm'][0],plan['body'][0]+119*plan['scale'])
        self.assertTrue(verify_paper(plan,**observations(plan))['complete'])

    def test_one_fault_at_a_time(self):
        plan=paper_plan(sample())['plans'][0]
        for key in ('sheet','caption','paper','title','notes','view','wrong_scale','direction','align',
                    'base','type','hidden','different'):
            with self.subTest(key=key):
                data=observations(plan)
                end,section=data['views']
                if key=='sheet':data['sheet']=[7,1]
                if key=='caption':data['caption']=None
                if key=='paper':data['paper']='A0'
                if key=='title':data['title']='1:99'
                if key=='notes':data['notes'][0]+=.1
                if key=='view':section['matrix'][10]+=.0002
                if key=='wrong_scale':end['scale']*=.99
                if key=='direction':end['matrix'][0]+=1.
                if key=='align':section['alignment']=0
                if key=='base':section['parent']='other'
                if key=='type':section['type']=7
                if key=='hidden':end['visible']=False
                if key=='different':end['matrix'][12]*=.5
                v=verify_paper(plan,**data)
                self.assertFalse(v['complete'] or v['approved'] or v['released'],key)
                self.assertTrue(v['checkpoints'])

    def test_review_runs_the_plan_again_and_detects_a_changed_sheet(self):
        req=sample()
        result=review_paper(req)
        self.assertEqual(result['status'],'plan_only')
        index=1
        plan=result['plans'][index]
        req.update(index=index,observed=observations(plan))
        after=review_paper(req)
        self.assertEqual(after['status'],'review_only')
        self.assertTrue(after['complete'])
        self.assertFalse(after['released'] or after['approved'])
        self.assertEqual(after['plan'],plan)
        req['index']=0
        other=review_paper(req)
        self.assertEqual(other['status'],'hold')
        self.assertIn('technical_notes',[c['kind'] for c in other['checkpoints']])

    def test_reject_partial_or_ambiguous_inputs(self):
        req=sample()
        obs=observations(paper_plan(req)['plans'][0])
        bad=deepcopy(obs)
        bad['views'][0]['alignment']=True
        for changes in (dict(observed=obs),dict(index=0),dict(index=False,observed=obs),
                        dict(index=-1,observed=obs),dict(index=0,observed=None),
                        dict(index=0,observed=bad),dict(use_second_table=1),
                        dict(index=0,observed=dict(obs,views=[])),dict(proof='approved')):
            with self.subTest(keys=list(changes)):
                report=review_paper(dict(req,**changes))
                self.assertEqual(report['status'],'hold')
                self.assertFalse(report['approved'] or report['released'] or report['complete'])
                self.assertTrue(report['checkpoints'])
