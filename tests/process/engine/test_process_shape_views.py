"""Printed views of an independent ramp and step with identical front and top ink."""
from copy import deepcopy
import json
from unittest import TestCase

from process_rough_layout import choose_sheet, review_layout, stage_views
from process_visibility import project
from .test_process_slot_floor_projection import oriented, channel
from .test_process_visibility import SETUP, faceted


def cheeks(step=False):
    """Two outside rails joined by one lower bridge at the change of height."""
    walls = []
    def add(k,*loop):
        walls.append((list(loop),k))

    add(-3,(0,0,0),(16,0,0),(16,15,0),(56,15,0),(56,0,0),(72,0,0),(72,45,0),(0,45,0))
    add(2,(0,45,0),(72,45,0),(72,45,42),(56,45,42),(56,45,28),
        (16,45,28),(16,45,42),(0,45,42))
    top = []
    front = []
    for outer,inner,s in [(72,56,1),(0,16,-1)]:
        def a(y,z):
            return (outer,y,z)
        def b(y,z):
            return (inner,y,z)
        add(-2,a(0,0),a(0,14),b(0,14),b(0,0))
        add(3,a(30,42),a(45,42),b(45,42),b(30,42))
        add(s,a(0,0),a(45,0),a(45,42),a(30,42),*([a(30,14)] if step else []),a(0,14))
        if step:
            add(3,a(0,14),a(30,14),b(30,14),b(15,14),b(0,14))
            add(-2,a(30,14),a(30,42),b(30,42),b(30,28),b(30,14))
            add(-s,b(0,0),b(15,0),b(15,14),b(0,14))
            add(-s,b(30,28),b(30,42),b(45,42),b(45,28))
            add(s,b(15,14),b(30,14),b(30,28),b(15,28))
            front.append(b(15,14))
            top.append(b(30,28))
        else:
            add(3,a(0,14),a(30,42),b(30,42),b(15,28),b(0,14))
            add(-s,b(0,0),b(15,0),b(15,28),b(0,14))
            add(-s,b(15,28),b(30,42),b(45,42),b(45,28))
    add(3,(16,15,28),(56,15,28),*top[:1],(56,45,28),(16,45,28),*top[1:])
    add(-2,(16,15,0),(56,15,0),*front[:1],(56,15,28),(16,15,28),*front[1:])
    return oriented({p:p for loop,_ in walls for p in loop},walls)


def groove(shoulder=None):
    # Extract just the top opening of the web. X is the through direction.
    side=[(0,0),(60,0),(60,60),(40,60)]
    if shoulder is not None:
        side.extend([(40,shoulder),(50,shoulder)])
    side.extend([(50,34),(10,34)])
    if shoulder is not None:
        side.extend([(10,shoulder),(20,shoulder)])
    side.extend([(20,60),(0,60)])
    back=[(0,y,z) for y,z in side]
    front=[(18,y,z) for y,z in side]
    loops=[back[::-1],front]
    for j in range(len(back)):
        loops.append([back[j-1],back[j],front[j],front[j-1]])
    return faceted({p:list(p) for p in back+front},loops)


def relief(inclined):
    """A front corner cut down to the bottom can look like a square notch."""
    points=dict(a=(0,0,0),b=(30,0,0),c=(60,0,0),d=(60,18,0),e=(60,54,0),f=(0,54,0),
                A=(0,0,30),B=(30,0,30),C=(30,18,30),D=(60,18,30),
                E=(60,54,60),F=(0,54,30),J=(22,54,60),K=(22,36,60),M=(60,36,60),
                L=(0,36,30),N=(60,36,30),p=(30,18,0))
    walls=[
        ('afFLA',-1),('abBA',-2),('ABCDNL',3),('LKMN',-2),('LFJK',3),
        ('KJEM',3),('feEJF',2)]
    if inclined:
        walls.extend([('abcef',-3),('ceEMND',1),('bBC',1),('bcDC',3)])
    else:
        walls.extend([('abpdef',-3),('deEMND',1),('bBCp',1),('pCDd',-2)])
    return oriented(points,walls)


def pair(a,b):
    a['model_digest']='b'*64
    return project(a,SETUP,b,same_frame=True)


def goal(proof):
    return dict(drawing_kind='rough',finished_views=2,setup_view=SETUP,
                source=proof['sources'][-1],shape_checks={'slope':proof})


def drawing(*auxiliary,front='F',hide=False):
    views=[dict(kind='main',projection=front,features=['length','width','thickness'],
                hidden_lines=not hide,box=[8,75,94,148])]
    for i,key in enumerate(auxiliary):
        views.append(dict(kind='projected',parent=0,aligned=True,projection=key,
                          features=[],hidden_lines=not hide,box=[101+45*i,75,141+45*i,148]))
    return dict(paper='A4',frame=[5,62,289,180],readable=True,views=views)


class ShapeViews(TestCase):
    required=['length','width','thickness']

    @classmethod
    def setUpClass(cls):
        cls.proof=pair(cheeks(True),cheeks())
        cls.channel=pair(channel(0),channel(14))

    def test_choose_either_side_but_not_both_or_a_pictorial(self):
        proof=self.proof
        self.assertEqual(set(proof['distinguishing_views']),{'L','R'})
        self.assertEqual(set(proof['only_source_changed']),{'F','U','B','D'})
        stage=goal(proof)
        plain=drawing()
        iso=dict(plain,isometric=[152,75,182,110])
        for option in (plain,iso,drawing('U'),drawing('D'),drawing('B')):
            with self.assertRaisesRegex(ValueError,'不能区分.*R、L'):
                choose_sheet([option],self.required,stage=stage)
        for side in ('L','R'):
            good=drawing(side)
            result=stage_views(good,self.required,stage)
            item,=result['shape_checks']['slope']
            self.assertEqual((item['view'],item['projection'],item['after_ink']),(1,side,'visible'))
            self.assertEqual(item['change']['change'],'added')
            self.assertEqual(result['working_views'],2)
            self.assertIs(choose_sheet([iso,plain,drawing('U'),good],self.required,stage=stage),good)
        with self.assertRaisesRegex(ValueError,'重复视图'):
            stage_views(drawing('L','R'),self.required,stage)

    def test_visible_to_hidden_still_changes_the_ink_with_dashes_off(self):
        from .test_process_visibility import example
        stage=goal(pair(example(),example(True)))
        plan=drawing('R',hide=True)
        result=stage_views(plan,self.required,stage)
        row,=result['shape_checks']['slope']
        self.assertEqual((row['before_ink'],row['after_ink']),('visible',None))
        self.assertEqual(row['change']['change'],'visibility')

    def test_labels_alone_never_supply_evidence(self):
        proof=deepcopy(self.proof)
        proof['distinguishing_views']=['F']
        proof['views']['F']['distinguishable']=True
        with self.assertRaisesRegex(ValueError,'不能区分.*R、L'):
            stage_views(drawing(),self.required,goal(proof))
        stage=goal(pair(cheeks(),cheeks()))
        with self.assertRaisesRegex(ValueError,'六向投影均未分清'):
            stage_views(drawing('L'),self.required,stage)

    def test_one_view_is_enough_if_it_already_shows_the_change(self):
        stage=goal(self.proof)
        single=drawing(front='R')
        chosen=choose_sheet([drawing('L'),single],self.required,stage=stage)
        self.assertIs(chosen,single)
        self.assertEqual(stage_views(chosen,self.required,stage)['working_views'],1)

    def test_hidden_floor_difference_needs_the_dashes_actually_shown(self):
        stage=goal(self.channel)
        with self.assertRaisesRegex(ValueError,'不能区分.*R（须显示虚线）'):
            stage_views(drawing('R',front='U',hide=True),self.required,stage)
        result=stage_views(drawing('R',front='U'),self.required,stage)
        item,=result['shape_checks']['slope']
        self.assertEqual(item['after_ink'],'hidden')
        self.assertEqual(item['before_ink'],None)

    def test_a_comparison_cannot_substitute_for_measurements_or_a_section(self):
        stage=goal(self.proof)
        good=drawing('R')
        with self.assertRaisesRegex(ValueError,'缺少本序'):
            stage_views(good,self.required+['rise'],stage)
        good['views'][1].update(kind='section',features=['bore'])
        with self.assertRaisesRegex(ValueError,'不能区分'):
            stage_views(good,self.required+['bore'],dict(stage,internal_features=['bore']))

    def test_one_extra_shoulder_cannot_be_inferred_when_hidden_edges_are_off(self):
        a=pair(groove(47),groove())
        q=a['views']
        self.assertFalse(q['U']['distinguishable'])
        row,=[r for r in q['F']['changes'] if r['change']!='source']
        self.assertEqual((row['change'],row['before']['style']),('removed','hidden'))
        self.assertEqual(row['line_mm'],[['0','47'],['18','47']])
        with self.assertRaisesRegex(ValueError,'不能区分'):
            stage_views(drawing(front='F',hide=True),self.required,goal(a))

    def test_readable_equivalent_choices_favor_the_actual_cut_face(self):
        # Keep one necessary end view. Prefer an actual sloping edge over
        # asking the reader to notice the absence of a buried shoulder.
        stage=goal(pair(groove(47),groove()))
        direct=drawing('L',front='U')
        indirect=drawing('F',front='U')
        for plan in (direct,indirect):
            plan['views'][0]['features']=['base']
            plan['views'][1]['features']=['height']
        for opts in ([indirect,direct],[direct,indirect]):
            chosen=choose_sheet(opts,['base','height'],stage=stage)
            self.assertIs(chosen,direct)
        lone=drawing(front='L')
        self.assertIs(choose_sheet([indirect,lone],self.required,stage=stage),lone)

    def test_bottom_runout_preserves_the_front_and_side_borders_in_plan(self):
        a=pair(relief(False),relief(True))
        self.assertEqual(set(a['only_source_changed']),{'F','B'})
        changes=[r for r in a['views']['U']['changes'] if r['change']!='source']
        self.assertEqual(len(changes),2)
        self.assertTrue(all(c['change']=='added' and c['after']['style']=='visible'
                            for c in changes))
        self.assertEqual([v['line_mm'] for v in changes],
                         [[['30','0'],['60','0']],[['60','0'],['60','18']]])
        plan=drawing('U',hide=True)
        q=stage_views(plan,self.required,goal(a))
        item,=q['shape_checks']['slope']
        self.assertEqual((item['view'],item['after_ink']),(1,'visible'))
        self.assertEqual(item['change']['line_mm'],changes[0]['line_mm'])
        with self.assertRaisesRegex(ValueError,'不能区分'):
            stage_views(drawing('L',hide=True),self.required,goal(a))

    def test_model_setup_and_operation_are_bound(self):
        stage=goal(self.proof)
        for bad in (dict(stage,drawing_kind='plate_blanking'),dict(stage,source={}),
                    dict(stage,source=dict(stage['source'],config='other')),
                    dict(stage,source=dict(stage['source'],model_digest='f'*64)),
                    dict(stage,setup_view=dict(front='+Y',up='+Z'))):
            with self.assertRaisesRegex(ValueError,'形状对照'):
                stage_views(drawing('L'),self.required,bad)
        for extra in (dict(hidden_lines=1),dict(projection='ISO')):
            p=drawing('L')
            p['views'][1].update(extra)
            with self.assertRaises(ValueError):
                stage_views(p,self.required,stage)

    def test_public_input_round_trip_and_source_identity(self):
        overall=dict(extents=dict(length=72,width=45,thickness=42),
                     measurements=dict(length=72,width=45,thickness=42),
                     bindings={k:k for k in self.required})
        raw=dict(units='mm',stage=goal(self.proof),overall=overall,required_features=self.required,
                 paper_options=[drawing('U'),drawing('L'),drawing('R','L')])
        for plan in raw['paper_options']:
            plan['views'][0]['features']=['length','thickness']
            plan['views'][1]['features']=['width']
        data=json.loads(json.dumps(raw))
        old=deepcopy(data)
        result=review_layout(data)
        self.assertEqual(result['selected'],1)
        self.assertEqual(data,old)
        self.assertFalse(result['released'] or result['approved'])
        self.assertEqual(result['view_review']['shape_checks']['slope'][0]['projection'],'L')
