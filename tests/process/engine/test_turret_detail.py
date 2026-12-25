"""从尺寸及显示图元还原实际阅读路径，不依赖某一个图号或 CAD 会话。"""
from copy import deepcopy
from math import pi
from types import SimpleNamespace
import unittest

import turret_short as narrow
from turret_clearance import canonical_leader, project_moves
from turret_compact import interval
from turret_continuous import joints, recover, stabilize
from turret_detail import arrange, candidates, project_edge_ids, verify_mount
from turret_readability import anchors


def segment(name,a,b,y,*,text=None,at=None,side=0,base=10.):
    x = (a+b)/2 if at is None else at
    label = text or str(int(b-a))
    row = dict(n=name,t=4,type=2,value=b-a,side=side,p=[x,y,0.],tol=0,hole=False,
               line=[[a,base,a,y+2],[b,base,b,y+2],[a,y,b,y]],
               text=[[label,x-1.0185*len(label),y,0.,3.5,0.]])
    if side==1:
        row['line'] += [[a-6.35,y,a,y],[b,y,b+6.35,y]]
    elif x<a or x>b:
        edge = b if x>b else a
        row['line'].append([edge,y,x+(2 if x>b else -2),y])
    return row


class PlacementTests(unittest.TestCase):
    def setUp(self):
        self.geo = {'a':{}}
        self.view = {'a':dict(scale=1.)}
        self.kw = dict(limits=(0.,0.,220.,225.))
        self.solve = lambda rows:narrow.plan(rows,self.geo,self.view,**self.kw)

    def test_single_dimension_left_outside(self):
        ann = {'a':[segment('h',75.,81.,80.,text='30',at=69.)]}
        old = deepcopy(ann)
        m, = self.solve(ann)
        self.assertEqual(m['side'],1)
        self.assertEqual(m['xy'],(78.,80.))
        redo = project_moves(ann,[m])
        self.assertEqual(self.solve(redo),[])
        self.assertEqual(old,ann)
        self.assertEqual(redo['a'][0]['value'],6.)

    def test_centered_but_heads_overlap(self):
        ann = {'a':[segment('d',45.,53.,74.,text='40')]}
        m, = self.solve(ann)
        self.assertEqual(m['side'],1)
        self.assertEqual(m['xy'],(49.,74.))

    def test_width_and_protected_text(self):
        tiny = segment('tiny',55.,57.,81.,text='12',at=45.,side=1)
        fit = segment('fit',80.,87.,81.,text='30',at=92.)
        fit['tol'] = 2
        self.assertEqual([],self.solve({'a':[tiny,fit]}))

    def test_common_dot_only_at_shared_station(self):
        ann = {'a':[segment('left',25.,28.,50.),segment('right',28.,33.,50.)]}
        moved = project_moves(ann,self.solve(ann))
        plans = narrow.dot_plan(moved,self.geo,self.view)
        self.assertEqual({p['name']:p['styles'] for p in plans},
                         {'left':[1,3],'right':[3,1]})
        self.assertEqual(joints(ann,self.view),joints(moved,self.view))
        self.assertEqual(self.solve(moved),[])

    def test_only_one_arrow_obstructed(self):
        ann = {'a':[segment('short',45.,51.,80.,side=1)]}
        geo = {'a':{8:[8,'l',54.,72.,54.,91.]}}
        p, = narrow.dot_plan(ann,geo,self.view)
        self.assertEqual(p['styles'],[1,3])
        self.assertFalse(narrow.dot_plan(ann,self.geo,self.view))

    def test_native_order_does_not_determine_arrow_side(self):
        empty = [0.]*6
        heads = [[.051,.08,*empty,1.],[.045,.08,*empty,3.]]
        dim = SimpleNamespace(GetDimension2=lambda i:SimpleNamespace(SystemValue=.006),
                              Type2=2,GetOverride=False,ArrowSide=1,IsHoleCallout=False)
        data = SimpleNamespace(GetArrowHeadCount=2,GetArrowHeadAtIndex=heads.__getitem__)
        ann = SimpleNamespace(GetType=4,GetSpecificAnnotation=dim,GetDisplayData=data,IsDangling=False)
        job = dict(ends=[[45.,80.],[51.,80.]],styles=[3,1],value=6.)
        before,want = narrow._match_heads(ann,job)
        self.assertEqual(before,want)
        heads[0][0] += .001
        with self.assertRaises(Exception):
            narrow._match_heads(ann,job)

    def test_neighbor_moves_after_removal(self):
        rows = {'a':[segment('first',20.,77.,60.),segment('second',77.,101.,69.),
                     segment('third',101.,122.,69.)]}
        expected = [('a','first','second'),('a','second','third')]
        moves = recover(rows,self.geo,self.view,expected,**self.kw)
        corrected = project_moves(rows,moves)
        self.assertEqual(set(expected),joints(corrected,self.view))
        self.assertEqual([],recover(corrected,self.geo,self.view,expected,**self.kw))
        self.assertEqual(rows['a'][0]['p'][1],60.)
        with self.assertRaises(ValueError):
            recover(rows,self.geo,self.view,[('a','first','third')],**self.kw)

    def test_native_return_uses_unchanged_neighbor(self):
        wanted = {'a':[segment('p',15.,59.,60.),segment('q',59.,90.,60.)]}
        rows = {'p':wanted['a'][0],'q':segment('q',59.,90.,69.)}
        objects = {n:SimpleNamespace(GetPosition=[x/1000 for x in r['p']],
                    GetSpecificAnnotation=SimpleNamespace(Type2=2),name=n) for n,r in rows.items()}
        calls = []
        def drag(steps):
            for m in steps:
                objects[m['name']].GetPosition=[u/1000 for u in m['xy']]
            return [dict(view='A',name=m['name'],xy=m['xy'],locked=dict(kind=4)) for m in steps]
        def read(_,k,a,full):
            calls.append(a.name)
            return deepcopy(rows[a.name])
        batch = SimpleNamespace(ob={'a':objects},api={'anno4':read},b=None,drag=drag)
        layout = dict(joints=[('a','p','q')],moves=[])
        actual,n = stabilize(batch,wanted,self.geo,self.view,layout,[],**self.kw)
        self.assertEqual((n,len(actual)),(1,1))
        self.assertEqual(objects['p'].GetPosition[:2][1],objects['q'].GetPosition[:2][1])
        self.assertEqual(len(calls),2)
        self.assertEqual(stabilize(batch,wanted,self.geo,self.view,layout,[],**self.kw),([],0))
        self.assertEqual(len(calls),2)

    def test_left_arrow_and_shoulder_read_in_reverse(self):
        ray = [21.,13.,15.,23.]
        bar = [15.,23.,4.,23.]
        self.assertEqual(canonical_leader(dict(type=6,line=[bar[2:]+bar[:2],ray[2:]+ray[:2]])),[ray,bar])
        self.assertEqual(canonical_leader(dict(type=5,line=[bar,bar])),[bar,bar])


def local_circle(i,x,y):
    return [i,'c',x,y,4.,360.,0.,[x+2,y,0.],[x+2,y,0.],[x,y,0.]]


class RegionalDetailTests(unittest.TestCase):
    def setUp(self):
        matrix = [1.,0.,0.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.]
        self.view = {'K':dict(mat=matrix,name='端面',scale=1.,type=7)}
        self.circles = {n:local_circle(n,x,y) for n,x,y in
                        ((12,50.,50.),(33,60.,60.),(37,69.,60.),(41,69.,69.))}
        self.geo = {'K':self.circles}
        self.ids = (33,37,41)
        self.labels = ['第一孔','第二孔','第三孔']
        self.done = [dict(view='K',edge=i,role='hole',binding=['端面',n],
            center=self.circles[i][2:4],members=[i+400]) for i,n in zip(self.ids,self.labels)]
        self.mouth = {'K':[dict(edge=i,point=self.circles[i][2:4],face=10,id=i+400) for i in self.ids]}
        self.refs = {'K':{'X':[12,33],'Y':[12,33],'H':[33,37],'V':[37,41]}}
        self.rows = []
        for i,n in zip(self.ids,self.labels):
            x,y=self.circles[i][2:4]
            self.rows.append(dict(t=4,n=n,type=6,p=[x+12,y+6],hole=True,line=[[x,y,x+12,y+6]],text=[]))
        for n,(i,j) in self.refs['K'].items():
            is_v = n in ('Y','V')
            a,b = self.circles[i][2+is_v],self.circles[j][2+is_v]
            row = segment(n,a,b,168. if n in ('H','V') else 178.,base=60.)
            if is_v:
                # 实测的朝左界线，文字角度为正九十度。
                row['line'] = [[y,x,v,u] for x,y,u,v in row['line']]
                row['p'][:2] = row['p'][:2][::-1]
                t = row['text'][0]
                t[1],t[2],t[-1] = t[2],t[1],pi/2
            self.rows.append(row)
        for i in range(10):
            at=75.+i*7
            self.rows.append(dict(t=6,n='相邻'+str(i),p=[at,at],
                     line=[[at,30.,at,94.],[30.,at,94.,at]],text=[]))
        self.ann = {'K':self.rows}
        self.kw = dict(limits=(0.,0.,440.,270.))

    def find(self,existing=()):
        links = anchors(self.ann,self.geo,self.view,self.refs,self.done)
        return candidates(self.ann,self.geo,self.view,self.refs,self.mouth,self.done,links,existing=existing)

    def test_plan_has_both_references_and_no_duplicates(self):
        self.done[-1]['members'].append(825)
        out, = self.find()
        self.assertEqual(set(out['locations']),set(self.refs['K']))
        self.assertEqual(out['origin'],12)
        self.assertEqual(list(out['callouts']),self.labels[:2])
        self.assertEqual(out['retain'],self.labels[-1:])
        self.assertFalse(self.find(existing=[out]))
        plan, = arrange([out],self.ann,self.geo,self.view,**self.kw,letters=('A','B'))
        self.assertEqual((plan['letter'],plan['action']),('C','局部放大'))
        self.assertTrue(plan['scale']>self.view['K']['scale'])
        other, = arrange([out],self.ann,self.geo,self.view,limits=(0.,0.,88.,88.))
        self.assertNotIn('position',other)

    def test_no_transfer_for_congestion_alone(self):
        self.assertTrue(self.find())
        self.mouth['K'][1]['face']=21
        self.assertFalse(self.find())
        self.mouth['K'][1]['face']=10
        self.refs['K']['X']=[37,33]
        self.assertFalse(self.find())

    def test_clear_locations_stay_in_main_view(self):
        self.rows[:]=[r for r in self.rows if r['t']==4]
        self.assertFalse(self.find())

    def test_reproject_rejects_clipping_depth_and_wrong_faces(self):
        mat = self.view['K']
        enlarged = deepcopy(mat)
        enlarged['scale'] = enlarged['mat'][12] = 2.
        enlarged['mat'][9] = .150
        projected = local_circle(77,270.,120.)
        projected[9] = [60.,60.,0.]
        projected[7] = projected[8] = [274.,120.,0.]
        def choose(faces=(9,10),r=10.):
            return project_edge_ids(self.circles,{77:projected},{33:[10,9]},{77:list(faces)},
                                    [33],(mat,enlarged),(60.,60.,r))
        self.assertEqual(choose(),{33:77})
        with self.assertRaises(Exception):
            choose(r=1.95)
        with self.assertRaises(Exception):
            choose((9,11))
        projected[6]=3.
        with self.assertRaises(Exception):
            choose()

    def test_proof_preserves_callout_and_its_actual_edge(self):
        data = dict(dimension=dict(value=.004,hole=True),text=[['4',3.5]],font=[3.5])
        target = ['edge',['circle',[60.,60.,0.],[0.,0.,1.],2.,2*pi]]
        row = deepcopy(dict(data,view='放大一',targets=[target]))
        def proof():
            return verify_mount(row,self.circles,[33],{'n':'放大一'},data)
        self.assertTrue(proof())
        row['dimension']['value']=.005
        with self.assertRaises(Exception):
            proof()
        row['dimension']['value']=.004
        row['targets'][0][1][1]=[60.,60.,11.]
        with self.assertRaises(Exception):
            proof()


if __name__=='__main__':
    unittest.main()
