"""独立的虚构几何与原生接口替身，无外部输入。"""
from math import cos, sin, tau
from types import SimpleNamespace as Obj
import unittest

from association_guard import AssociationError, midpoint_edge, retain_datums, saved_datums
from turret_account import _pipe_only
from turret_cosmetics import _sources
from turret_fixture import verify
from turret_hole_intent import uniform_on_ring
from turret_inlets import recover_entrances
from turret_scan import refresh_section_links
from turret_sw_centers import bridge_plan


class ProductionTests(unittest.TestCase):
    def test_hidden_cosmetic_requires_erased_parent_and_inventory(self):
        parent=Obj(Name='creator',GetTypeName2='HoleWzd',IsSuppressed=False,GetFaces=[])
        cosmetic=Obj(GetTypeName2='CosmeticThread',IsSuppressed=False,GetParents=[parent])
        part=Obj(FeatureByName=lambda name:cosmetic)
        ann=Obj(GetType=1,GetName='thread',Visible=3,IsDangling=True,GetAttachedEntities3=[])
        data=Obj(views={'side':dict(type=7),'cut':dict(type=3)})
        physical=dict(wizards=[dict(feature='creator',status='no_surviving_face')])
        def collect():
            return _sources([('side',ann),('cut',ann)],part,data,physical)
        self.assertEqual(collect(),{'thread':('side',None)})
        parent.GetFaces=[object()]
        with self.assertRaises(AssociationError):collect()
        parent.GetFaces=[]
        physical['wizards'][0]['status']='assigned'
        with self.assertRaises(AssociationError):collect()

    def test_dowel_spliced_into_even_tapped_ring(self):
        # 定位销插入同一圆周，打乱顺序，均布只针对螺钉孔。
        pts=[.37+i*tau/7 for i in range(7)]+[1.8,3.1]
        holes={i:dict(entry=[61,29*cos(a)-6,29*sin(a)+13]) for i,a in enumerate(pts)}
        circle=dict(center=[61,-6,13],diameter=58,normal=[1,0,0],members=list(reversed(holes)))
        ids=[2,6,4,0,1,3,5]
        self.assertTrue(uniform_on_ring(ids,holes,[circle]))
        self.assertFalse(uniform_on_ring(list(holes),holes,[circle]))
        self.assertFalse(uniform_on_ring(ids[1:],holes,[circle]))
        holes[3]['entry'][0]+=.07
        self.assertFalse(uniform_on_ring(ids,holes,[circle]))

    def test_replaced_pilot_must_end_on_same_axis_and_have_other_callout(self):
        pipe=dict(kind='pipe',entry=[0,0,0],origin=[0,0,0],axis=[1,0,0],normal=[-1,0,0],
                  face=8,nominal_thread_depth=6,diameter=5.4,mouth_diameter=7.1,
                  mouth_form='circle',wizard_indices=[5],spec='Rc1/16',segments=[])
        reverse=dict(face=23,kind='plain',origin=[47,0,0],axis=[-1,0,0],normal=[1,0,0],
                     diameter=6,bore_through=True,mouth_form='circle',
                     segments=[dict(endpoints=[[47,0,0],[6,0,0]],diameter=6)])
        recover_entrances([pipe,reverse],{}, {})
        self.assertEqual(pipe['opposing_bore'],23)
        row=dict(dimension=dict(type=6,hole=True,value=.0071,
                                fields=['Rc1/16','','','','Rc1/16','','','']))
        def check(other):
            return _pipe_only(row,[pipe],{8:pipe,23:reverse},other)
        related=[([23],dict(dimension=dict(hole=True,variables=[['hw-diam',1]])))]
        self.assertTrue(check(related))
        self.assertFalse(check([]))
        reverse['segments'][0]['endpoints'][1][1]=.05
        self.assertFalse(check(related))
        recover_entrances([pipe,reverse],{}, {})
        self.assertNotIn('opposing_bore',pipe)

    def test_position_datum_measures_opposite_generatrices(self):
        spec=dict(complete=True,order=['A1-A2','B','C'],diameter=20,
                  axis=dict(center=[8,0,0],direction=[1,0,0]),intervals=[[11,25]],
                  faces=dict(A1=[8],A2=[4],B=[2],C=[10]))
        def record(name,typ,text,refs):
            return dict(view='side',name=name,kind=typ,text=[[text,3.5]],targets=refs)
        marks=[record(k,2,k,[['edge',k]])for k in ('A1','A2','B')]
        marks.append(record('index',2,'C',[['dimension','diameter']]))
        marks.append(dict(record('diameter',4,'20 H7',
                          [['edge',['line',[11,y,0],[25,y,0]]]for y in (10,-10)]),
                          dimension=dict(value=.02)))
        marks.append(record('position',5,'<IGTOL-POSI>A1-A2 B C',[['dimension','group']]))
        def check():
            return verify(spec,dict(records=marks),spec['faces'],fit='H7',position_groups=1,
                          position_targets=[['side','group']])
        self.assertEqual(check()['mount_controls'],1)
        frame=dict(symbol='<IGTOL-POSI>',datums=['A1-A2','B','C'])
        marks[-1]['frames']=[frame,dict(symbol='<IGTOL-PERP>',datums=['A','',''])]
        self.assertEqual(check()['mount_controls'],1)
        for cells in (['A1','A2','B'],['A1-A2','C','B'],['A','1-A2B','C']):
            marks[-1]['frames'][0]=dict(frame,datums=cells)
            with self.assertRaises(ValueError):check()
        marks[-1]['frames']=[frame]
        marks[-1]['targets']=[['dimension','other']]
        with self.assertRaises(ValueError):check()
        marks[-1]['targets']=[['dimension','group']]
        marks[-2]['targets'][0][1][1][0]+=1
        with self.assertRaises(ValueError):check()

    def test_unbound_datum_repaired_once_no_wrong_peer(self):
        base=Obj(GetType=4,GetName='dia',GetSpecificAnnotation=Obj(GetOverride=False),
                 IsDangling=False)
        frame=Obj(GetType=5,GetName='frame',GetAttachedEntityCount3=1,
                  GetAttachedEntities3=[base],IsDangling=False)
        datum=Obj(GetType=2,GetName='datum',GetAttachedEntityCount3=1,GetPosition=(.12,.033,0),
                  GetAttachedEntities3=[base],IsDangling=False)
        view=Obj(GetAnnotations=[frame,base,datum])
        original=saved_datums(view,base)
        datum.GetAttachedEntities3=[]
        datum.GetAttachedEntityCount3=0
        def put(a,target):
            a.GetAttachedEntities3=[target]
            a.GetAttachedEntityCount3=1
            return True
        def update(v):
            return retain_datums(v,base,frame,original,attach=put)
        with self.assertRaises(AssociationError):update(Obj(GetAnnotations=[base,datum]))
        self.assertEqual(update(view),1)
        self.assertEqual(update(view),0)
        datum.GetAttachedEntities3=[object()]
        with self.assertRaises(AssociationError):update(view)

    def test_position_constraint_lost(self):
        edge=Obj(GetCurveParams3=object())
        rel=Obj(Suppressed=False,GetRelationType=12,GetDefinitionEntities2=[edge,object()])
        point=Obj(GetRelations=[rel])
        self.assertIs(midpoint_edge(point),edge)
        rel.Suppressed=True
        with self.assertRaises(AssociationError):midpoint_edge(point)

    def test_section_order_direction_and_depth(self):
        def section(ids):
            keys=dict(name='B-B',type=2,ref='current.SLDPRT',mat=[1,0,0])
            return Obj(views={'b':keys},E={'b':{i:'edge'+str(i) for i in ids}},
                       G={'b':{i:[i,'l',2,3,2,8,z,z,[2,3,z],[2,8,z]] for i,z in ids.items()}},
                       A={'b':{i:[-2,16]for i in ids}})
        prev=section({3:2,4:7,5:9})
        new=section({7:7,6:2,9:9,10:9})
        new.G['b'][7][8:]=new.G['b'][7][8:][::-1]
        self.assertEqual(refresh_section_links(prev,new),{'b':[5]})
        self.assertEqual(prev.E['b'],{3:'edge6',4:'edge7'})
        new.views['b']['ref']='unrelated.SLDPRT'
        with self.assertRaises(ValueError):refresh_section_links(prev,new)

    def test_bridge_uses_manufacturing_station_and_depth(self):
        plans=[dict(kind=2,ix=[i],members=[dict(p=[j,1.2],xyz=[j,1.2,51],z=20)])
               for i,j in enumerate([20.,29.,55.])]
        holes=[dict(edge=i,id=i,face=11,operation=[[0,1,2],'drill'],
                    point=p['members'][0]['p'],radius=1) for i,p in enumerate(plans)]
        self.assertEqual(bridge_plan(plans,holes),[(0,1),(1,2)])
        plans[2]['members'][0]['z']+=.1
        self.assertEqual(bridge_plan(plans,holes),[(0,1)])
        holes[0]['face']=9
        self.assertFalse(bridge_plan(plans,holes))
