"""Visible silhouette lookups can miss arcs and return straight neighbours."""
from math import dist
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import patch
import process_radius_native as module


def trial(values,shown=(),*,view='front',back=None):
    m=NS()
    sm=NS()
    sm.CreateSelectData=NS()
    v=NS(GetName2='front',GetVisibleComponents=['body'])
    state=dict(queries=0,direct=0,selected=None)

    class Edge:
        def __init__(self,face):
            self.GetCurve=NS(Identity=3002 if face else 3001)
            self.face=face
        def Select2(self,append,dt):
            if append or dt.View is not v:
                raise RuntimeError('wrong view')
            state['direct']+=1
            state['selected']=self if back is None else Edge(back)
            return True

    def ray(*args):
        idx=state['queries']
        state['queries']+=1
        if idx>=len(values):
            return False
        state['selected']=Edge(values[idx])
        return True

    m.ClearSelection2=lambda _:state.update(selected=None)
    sm.GetSelectedObjectCount2=lambda _:int(bool(state['selected']))
    sm.GetSelectedObjectType3=lambda *_:46
    sm.GetSelectedObjectsDrawingView2=lambda *_:NS(GetName2=view)
    sm.GetSelectedObject6=lambda *_:state['selected']
    m.SelectionManager=sm
    m.Extension=NS(SelectByRay=ray)
    v.GetVisibleEntities2=lambda *_:[Edge(x) for x in shown]
    b=NS(m=m,api={'call':lambda x:x})
    p=dict(face=7,side=1,arc=dict(center=[70.,90.],quadrant=[-1,1],radius=2.))
    def handler(*args):
        face=args[-1].face
        return dict(face=abs(face)),dict(side=1 if face>0 else -1)
    with patch.object(module,'_target',handler):
        module._outline(b,v,{},None,None,p)
    return state


class Pick(TestCase):
    def test_all_rays_are_on_the_specified_quadrant(self):
        for dx,dy in ((1,-1),(1,1),(-1,-1),(-1,1)):
            arc=dict(center=[18,34],quadrant=[dx,dy],radius=.7)
            points=list(module._locations(arc))
            self.assertGreater(len(points),1)
            for p in points:
                self.assertAlmostEqual(dist(p,arc['center']),.7)
                self.assertGreater((p[0]-18)*dx,0.)
                self.assertGreater((p[1]-34)*dy,0.)

    def test_straight_wrong_support_and_opposite_trace(self):
        s=trial([0,4,-7,7])
        self.assertEqual(s['queries'],4)
        self.assertEqual(s['selected'].face,7)

    def test_direct_fallback_must_be_unique_and_proven_a_second_time(self):
        self.assertEqual(trial([],[-7,0,7,6])['direct'],1)
        for rows in ([],[-7,0],[7,7]):
            with self.assertRaises(module._Miss):trial([],rows)
        with self.assertRaises(module._Miss):trial([],[7],back=0)
        with self.assertRaises(module._Miss):trial([7],[7],view='other')

    def test_all_zoom_attempts_fail_then_one_display_translation_works(self):
        moves=[]
        trial=[]
        def check():
            trial.append(len(moves))
            if len(moves)!=1:raise module._Miss()
        module._probe(lambda scale:None,check,moves.append)
        self.assertEqual(moves,[(0.,.4)])
        self.assertEqual(trial,[0,0,0,0,1])

    def test_check_the_entire_group_before_creation(self):
        steps=[]
        def check():
            steps.append('group')
            if len(steps)<4:
                raise module._Miss()
        module._probe(lambda v:steps.append('draw'),check)
        self.assertEqual(steps,['group','draw','group','draw','group'])
        with self.assertRaisesRegex(ValueError,'wrong model'):
            module._probe(lambda v:self.fail(),lambda:(_ for _ in ()).throw(ValueError('wrong model')))


class RepresentativeChoice(TestCase):
    def fixture(self):
        self.members=[6,14,8,20]
        self.data=dict(groups=[dict(faces=self.members)],options={
            f:[dict(face=f,side=i)for i in (-1,1)] for f in self.members})
        def placement(face):
            return dict(face=face,side=1,members=self.members,position=[face,40])
        self.plan=dict(placements=[placement(14)],complete=True)
        self.select=placement
        self.visited=[]
        self.arranged=[]

    def test_retry_only_unique_real_options_and_one_group(self):
        self.fixture()
        def pick(state,p):
            self.visited.append(p['face'])
            if p['face'] in (14,8):
                state['_probe_state']['arcs']={(6,1):['a','duplicate'],(8,1):['b'],
                                               (20,1):['c'],(22,1):['other feature']}
                raise module._Miss()
        def arrange(allowed):
            subset=module._choices(self.data,{},allowed)
            self.assertEqual(subset['groups'][0]['faces'],self.members)
            possible=[q['face']for f in self.members for q in subset['options'][f]]
            self.arranged.append(possible)
            return dict(complete=True,placements=[self.select(possible[0])])
        plan,needed,work,state=module._test_plan(self.plan,{},self.data,pick,arrange)
        self.assertEqual(self.visited,[14,8,20])
        self.assertEqual(self.arranged,[[8,20],[20]])
        self.assertEqual(needed,work)
        self.assertEqual(work[(20,1)]['members'],self.members)
        self.assertEqual(self.plan['placements'][0]['face'],14)
        self.assertEqual(len(self.data['options'][14]),2)
        self.assertNotIn('_probe_state',self.data)

    def test_neither_duplicate_nor_an_unrelated_root_can_be_selected(self):
        self.fixture()
        def miss(state,p):
            state['_probe_state']['arcs']={(6,1):['a','b'],(40,1):['c']}
            raise module._Miss()
        with self.assertRaises(module._Miss):
            module._test_plan(self.plan,{},self.data,miss,lambda *args:self.fail())
        with self.assertRaisesRegex(ValueError,'wrong part'):
            module._test_plan(self.plan,{},self.data,
                        lambda *_:(_ for _ in ()).throw(ValueError('wrong part')),lambda *_:self.fail())

    def test_keep_active_representative_including_its_side(self):
        self.fixture()
        selected=module._choices(self.data,{(6,-1):object()},{})
        self.assertEqual([q for choices in selected['options'].values()for q in choices],
                         [dict(face=6,side=-1)])
        for bad in ([(16,1)],[(14,1),(6,-1)]):
            with self.assertRaises(ValueError):
                module._choices(self.data,dict.fromkeys(bad),{})

    def test_infeasible_layout_after_a_miss_cannot_create_incomplete_group(self):
        self.fixture()
        def miss(state,p):
            state['_probe_state']['arcs']={(6,1):['a']}
            raise module._Miss()
        with self.assertRaises(module._Miss):
            module._test_plan(self.plan,{},self.data,miss,lambda _:dict(complete=False))
