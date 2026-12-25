"""Shop references take precedence over extra geometric observations."""
from copy import deepcopy
from unittest import TestCase

from process_rough_layout import choose_sheet, stage_views
from process_visibility import project
from .test_process_shape_views import drawing, goal, pair
from .test_process_visibility import SETUP, faceted

def prism(side, length=48):
    front=[(length,y,z) for y,z in side]
    rear=[(0,y,z) for y,z in side]
    loops=[rear[::-1],front]
    loops.extend(([rear[j-1],rear[j],front[j],front[j-1]]) for j in range(len(side)))
    return faceted({p:list(p) for p in front+rear},loops)

def crest(step):
    wall=[(0,0),(60,0),(60,48),(34,48)]
    if step:
        wall+=[(34,16)]
    return prism(wall+[(0,16)])

def rail(split):
    side=([(0,20),(10,20),(10,0),(20,0),(20,20),(40,20),(40,0),(50,0),(50,20),(60,20)]
          if split else [(0,20),(20,20),(10,0),(50,0),(40,20),(60,20)])
    # Upper face with a level part, then a ramp, then a high flat.
    def end(x,z):
        return [(x,y,h)for y,h in side+[(60,z),(0,z)]]
    a=end(0,41);b=end(75,65)
    loops=[a[::-1],b]
    loops.extend([a[i],a[i+1],b[i+1],b[i]] for i in range(len(side)-1))
    tops=[a[-2:],end(32,41)[-2:],end(52,65)[-2:],b[-2:]]
    for left,right in zip(tops,tops[1:]):
        loops.append([*left,*right[::-1]])
    loops.extend([[a[-3],*[p[0]for p in tops],b[-3]],
                  [a[0],b[0],*[p[1]for p in reversed(tops)]]])
    return faceted({p:list(p)for loop in loops for p in loop},loops)


def single(report):
    return dict(drawing_kind='rough', source=report['sources'][0], setup_view=SETUP,
                reference_order=['main'], profile_projection=report)


class ShopReferenceTests(TestCase):
    required=['length','width','thickness']

    @classmethod
    def setUpClass(cls):
        cls.one=project(rail(False),SETUP)
        cls.face=next(k for k,s in cls.one['face_projection']['faces'].items()
                      if s['kind']=='inclined' and 'L' in s['edge_on'])
        cls.pair=pair(rail(True),rail(False))
        cls.ramp=pair(crest(True),crest(False))

    def test_local_slope_and_step_can_have_the_same_front_and_plan(self):
        self.assertEqual(set(self.ramp['distinguishing_views']),{'L','R'})
        self.assertEqual(set(self.pair['distinguishing_views']),{'L','R','D'})
        bottom=[r for r in self.pair['views']['D']['changes'] if r['change']!='source']
        self.assertTrue(bottom and all(r['change']=='visibility' for r in bottom))

    def test_no_profile_score_and_no_extra_view_even_when_the_side_is_clearer(self):
        stage=single(self.one)
        stage.update(profile_faces={'flank':self.face})
        first=drawing(front='F')
        side=drawing(front='L')
        plans=[first,side]
        original=deepcopy(plans)
        self.assertIs(choose_sheet(plans,self.required,stage=stage),first)
        report=stage_views(first,self.required,stage)['profile_review']
        item,=report['checkpoints']
        self.assertEqual(set(item['directions']),{'L','R'})
        self.assertEqual(item['feature'],'flank')
        self.assertFalse(report['applied'])
        self.assertEqual(original,plans)
        stage.update(reference_order=['main','projected'])
        with self.assertRaisesRegex(ValueError,'重复视图'):
            stage_views(drawing('L'),self.required,stage)

    def test_one_real_body_gives_both_sides_with_actual_model_edges(self):
        stage=single(self.one)
        for key in ('L','R'):
            r=stage_views(drawing(front=key),self.required,stage)['profile_review']
            self.assertFalse(r['checkpoints'])
            flanks=[f['shown'][0] for f in r['faces'].values() if f['shown']]
            self.assertEqual(len(flanks),2)
            for f in flanks:
                self.assertEqual(f['projection'],key)
                self.assertEqual(f['view'],0)
                self.assertEqual(len(f['spans']),1)
                self.assertEqual(f['line_mm'],f['spans'][0]['line_mm'])
                self.assertEqual({p[0] for p in f['spans'][0]['edge_mm']},
                                 {'0'} if key=='L' else {'75'})

    def test_incomplete_hidden_or_foreign_ink_cannot_supply_the_missing_half(self):
        stage=single(self.one)
        row=stage_views(drawing(front='L'),self.required,stage)['profile_review']
        proof,=row['faces'][self.face]['shown']
        for style,foreign,complete in [('visible',False,True),('hidden',False,False),
                                        ('visible',True,False)]:
            copy=deepcopy(stage)
            ink=copy['profile_projection']['views']['L']['strokes']
            owner,=[r for r in ink if r['edge_mm']==proof['spans'][0]['edge_mm']]
            a,b=owner['line_mm']
            mid=[str((int(x)+int(y))//2) for x,y in zip(a,b)]
            owner['line_mm']=[a,mid]
            edge=owner['edge_mm'] if not foreign else [['88','40','20'],['88','50','0']]
            ink.append(dict(style=style,line_mm=[mid,b],edge_mm=edge))
            result=stage_views(drawing(front='L'),self.required,copy)['profile_review']
            self.assertEqual('L' in result['faces'][self.face]['directions'],complete)

    def test_comparison_conflict_is_only_a_checkpoint_with_a_shop_reference(self):
        stage=dict(goal(self.ramp),reference_order=['main'])
        first=drawing(front='F')
        side=drawing(front='L')
        self.assertIs(choose_sheet([first,side],self.required,stage=stage),first)
        result=stage_views(first,self.required,stage)
        check,=result['shape_checkpoints']
        self.assertEqual(set(check['directions']),{'L','R'})
        self.assertEqual(check['feature'],'slope')
        self.assertFalse(check['applied'])
        self.assertEqual((result['working_views'],result['pictorial']),(1,'fit_after_2d'))
        with self.assertRaisesRegex(ValueError,'不能区分'):
            stage_views(first,self.required,goal(self.ramp))

    def test_compatible_reference_beats_a_smaller_reversed_exception_in_either_order(self):
        stage=dict(goal(self.ramp),reference_order=['main'],reference_projections=['F'])
        right=dict(drawing(front='F'),paper='A3')
        other=drawing(front='L')
        with self.assertRaisesRegex(ValueError,'同类工艺参考图'):
            stage_views(other,self.required,stage)
        other.update(reference_reason='needs a separate manufacturing review')
        for plans in ([other,right],[right,other]):
            self.assertIs(choose_sheet(plans,self.required,stage=stage),right)
        self.assertEqual(stage_views(other,self.required,stage)['reference_exception'],
                         other['reference_reason'])

    def test_simplification_matches_the_corresponding_direction_not_just_the_kind(self):
        stage=dict(drawing_kind='rough',reference_order=['main','projected','projected'],
                   reference_projections=['F','U','L'])
        partial=drawing('L')
        partial['views'][1]['features']=['height']
        keys=self.required+['height']
        self.assertEqual(stage_views(partial,keys,stage)['working_views'],2)
        for wrong in ('R','B'):
            partial['views'][1]['projection']=wrong
            with self.assertRaisesRegex(ValueError,'同类工艺参考图'):
                stage_views(partial,keys,stage)

    def test_missing_projection_is_identified_without_guessing_a_view(self):
        plan=drawing()
        plan['views'][0].pop('projection')
        stage=single(self.one)
        info=stage_views(plan,self.required,stage)['profile_review']
        self.assertEqual(info['unknown_views'],[0])
        self.assertFalse(any(r['shown'] for r in info['faces'].values()))
        for bad in (dict(stage,source={}),dict(stage,drawing_kind='plate_blanking'),
                    dict(stage,setup_view=dict(front='+X',up='+Z')),
                    dict(stage,profile_projection=self.pair),
                    dict(stage,profile_faces={'edge':'not-an-actual-face'})):
            with self.assertRaises(ValueError):
                stage_views(plan,self.required,bad)
