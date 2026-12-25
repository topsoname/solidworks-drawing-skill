"""原位排版、视图还原和几何关联回归。测试数据独立于图号和 CAD 会话。"""
import math
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch, Mock
from importlib.util import spec_from_file_location, module_from_spec

import association_guard as guard
from auto_associate import Binder, arc_order
import turret_moves as moves
from turret_verify import _linear_axis
from turret_cosmetics import _sources
from turret_chains import plan as chains
from turret_sections import space_sections
from turret_proximity import section_guides


def job_module():
    file=Path(moves.__file__).resolve().parent/'review'/'turret_job.py'
    spec=spec_from_file_location('test_drawing_job',file)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class EndpointTests(unittest.TestCase):
    def test_reordered_center(self):
        wall,rim=object(),object()
        ann=Obj(GetAttachedEntities3=[rim,wall])
        modes={1:3,2:0}
        dm=Obj(GetArcEndCondition=modes.__getitem__,SetArcEndCondition=modes.__setitem__)
        guard.center_endpoints(ann,dm,[wall,rim],[False,True])
        self.assertEqual(modes,{1:1,2:0})
        self.assertFalse(guard.same_entities([wall,rim],[rim,rim]))
        with self.assertRaises(guard.AssociationError):
            guard.center_endpoints(ann,dm,[object(),rim],[False,True])

    def test_order_follows_geometry(self):
        a=['edge','wall'];b=['edge','rim']
        plan=dict(targets=[a,b],arc=[0,1])
        self.assertEqual(arc_order(plan,dict(targets=[b,a])),[1,0])
        with self.assertRaises(guard.AssociationError):
            arc_order(plan,dict(targets=[a,a]))
        with self.assertRaises(guard.AssociationError):
            arc_order(dict(targets=[a,a],arc=[1,3]),dict(targets=[a,a]))

    def test_sketch_id_is_local(self):
        owner=object()
        def segment(s,t):
            return Obj(GetSketch=s,GetID=(2,5),GetType=0,ConstructionGeometry=True,GetStartPoint2=t)
        self.assertTrue(guard.same_entity(segment(owner,1),segment(owner,2)))
        self.assertFalse(guard.same_entity(segment(owner,1),segment(object(),1)))

    def test_frame_tip_skips_collapsed_legs(self):
        lead=(.011,.099,0.,.012,.022,0.,.024,.022,0.,.024,.022,0.)
        a=Obj(GetLeaderCount=1,GetLeaderPointsAtIndex=lambda i:lead)
        self.assertEqual(guard.leader_segment(a),(12.,22.,24.,22.))
        a.GetLeaderCount=2
        with self.assertRaises(guard.AssociationError):guard.leader_segment(a)

    def test_dimension_does_not_depend_on_last_display_line(self):
        lines=[[(0,3),(30,3)],[(0,3),(0,11)],[(30,3),(30,8)]]
        for order in (lines,lines[::-1]):
            self.assertEqual(_linear_axis(None,30,(15,3),order),'h')
        self.assertEqual(_linear_axis(None,8,None,[[(0,0),(0,8)],[(1,1),(9,1)]]),'unknown')
        self.assertEqual(_linear_axis(None,8,(0,4),[[(0,0),(0,8)],[(1,1),(9,1)]]),'v')


class DragTests(unittest.TestCase):
    def setUp(self):
        self.v=Obj(EnableGraphicsUpdate=True)
        self.doc=Obj(ActiveView=self.v,IsOpenedReadOnly=False,ClearSelection2=Mock(),
                     ForceRebuild3=Mock(side_effect=AssertionError('逐项重建')))
        self.edge=object()
        self.dm=Obj(SystemValue=.012)
        self.di=Obj(Type2=6,CenterText=False,GetOverride=False,ArrowSide=1,GetDimension2=lambda i:self.dm)
        self.ann=Obj(GetName='A',GetType=4,GetPosition=(.1,.2,0.),GetSpecificAnnotation=self.di,
                     GetAttachedEntities3=[self.edge],IsDangling=False)
        self.view=Obj(GetName2='V',ScaleDecimal=.5,GetAnnotations=[self.ann])
        def move(x,y,z):
            self.assertFalse(self.v.EnableGraphicsUpdate)
            self.ann.GetPosition=(x,y,z)
        self.ann.SetPosition2=Mock(side_effect=move)
        self.plan=dict(view='front',name='A',xy=[123.,212.],side=0)
        self.row=dict(view='V',name='A',kind=4,position=[123.,212.],targets=[['edge','rim']],
                      dimension=dict(value=.012,type=6,side=0,tolerance=dict(type=0),fields=['M12']))

    def run_moves(self,*seq):
        with patch.object(moves,'_read',return_value=self.row):
            return moves.drag(self.doc,{'front':self.view},list(seq),lambda x:x)

    def test_single_mutation_and_convergence(self):
        changes=self.run_moves(self.plan)
        self.assertEqual(len(changes),1)
        self.assertTrue(self.v.EnableGraphicsUpdate)
        self.assertEqual(moves.verify_moves(dict(records=[self.row]),changes),1)
        self.assertEqual(self.run_moves(self.plan),[])
        self.ann.SetPosition2.assert_called_once()
        self.doc.ForceRebuild3.assert_not_called()
        self.assertIs(self.ann.GetAttachedEntities3[0],self.edge)
        for prop,value in [('position',[125,212]),('targets',[['edge','other']])]:
            with self.assertRaises(guard.AssociationError):
                moves.verify_moves(dict(records=[dict(self.row,**{prop:value})]),changes)
        for prop,value in [('side',1),('value',.013),('tolerance',dict(type=2)),('fields',['M14'])]:
            altered=deepcopy(self.row)
            altered['dimension'][prop]=value
            with self.assertRaises(guard.AssociationError):
                moves.verify_moves(dict(records=[altered]),changes)

    def test_bad_last_target_does_not_partly_write(self):
        with self.assertRaises(guard.AssociationError):
            self.run_moves(self.plan,dict(self.plan,name='missing'))
        self.ann.SetPosition2.assert_not_called()
        with self.assertRaises(guard.AssociationError):
            self.run_moves(self.plan,self.plan)
        self.ann.SetPosition2.assert_not_called()

    def test_actual_readback_even_if_move_claims_success(self):
        self.ann.SetPosition2=Mock(return_value=True)
        with self.assertRaises(guard.AssociationError):self.run_moves(self.plan)
        self.assertTrue(self.v.EnableGraphicsUpdate)
        self.v.EnableGraphicsUpdate=False
        with self.assertRaises(guard.AssociationError):self.run_moves(self.plan)
        self.assertFalse(self.v.EnableGraphicsUpdate)

    def test_changed_attachment_is_not_accepted(self):
        def relink(x,y,z):
            self.ann.GetPosition=(x,y,z)
            self.ann.GetAttachedEntities3=[object()]
        self.ann.SetPosition2.side_effect=relink
        with self.assertRaises(guard.AssociationError):self.run_moves(self.plan)
        self.assertTrue(self.v.EnableGraphicsUpdate)

    def test_existing_finish_is_moved(self):
        obj=Binder.__new__(Binder)
        obj.views={'v':{}}
        obj.annotations={('v','s'):Obj(GetType=7,GetLeaderCount=0)}
        row=dict(name='s',kind=7,view='v',pos=[13,16],targets=[['edge','face']],text=['3.2'],
                 angle=0.,tips=[],symbol=1,detached=False)
        obj.record=Mock(return_value=row)
        ref=dict(version=1,views=obj.views,records=[dict(row,angle=math.pi,pos=[16,16])])
        jobs,done=obj.prepare(ref)
        self.assertEqual(([j[0]for j in jobs],done),(['drag'],0))
        obj.record.return_value=ref['records'][0]
        self.assertEqual(obj.prepare(ref),([],1))

class ProjectionTests(unittest.TestCase):
    def test_restore_aliases_including_sections(self):
        job=job_module()
        names={'front':'主视图','cut':'剖面 A'}
        one,two=Obj(GetName2=names['front']),Obj(GetName2=names['cut'])
        result=job.reopen_views(names,[two,one])
        self.assertIs(result['front'],one)
        self.assertIs(result['cut'],two)
        for wrong in ([one],[one,one],[one,two,two],[one,Obj(GetName2='other')]):
            with self.assertRaises(RuntimeError):job.reopen_views(names,wrong)

    def test_frame_display_precedes_only_rebuild(self):
        job=job_module()
        events=[]
        job.call=lambda value:value() if callable(value) else value
        ann=Obj(GetType=5,GetLeaderCount=1,GetPosition=(.3,.2,0.),
                GetDisplayData=lambda:Obj(GetLineCount=3),
                GetLeaderPointsAtIndex=lambda i:events.append('arrow'))
        job.blank=lambda doc:[Obj(GetAnnotations=[ann,ann])]
        doc=Obj(ActiveView=Obj(EnableGraphicsUpdate=False),ClearSelection2=Mock(),ActivateView=Mock(),
                ViewZoomtofit2=Mock(),GraphicsRedraw2=Mock(),Extension=Obj(NeedsRebuild2=0),
                ForceRebuild3=lambda all:events.append('rebuild') or True)
        job.prepare_proof(doc)
        self.assertEqual(events,['arrow','arrow','rebuild'])
        self.assertTrue(doc.ActiveView.EnableGraphicsUpdate)

    def test_multiple_projections_one_actual_thread(self):
        data=Obj(views={k:{'type':7} for k in ('face','side')})
        def ann(vis,name='thread'):
            return Obj(GetName=name,Visible=vis,GetType=1,IsDangling=True,GetAttachedEntities3=[None])
        part=Obj(FeatureByName=lambda _:Obj(IsSuppressed=False,GetParents=[Obj(Name='wizard')]))
        seen=[('side',ann(3)),('face',ann(1))]
        with patch('turret_cosmetics.resolve',return_value=[{'feature':'wizard'}]) as resolve:
            self.assertEqual(_sources(seen,part,data,{}),{'thread':seen[1]})
            resolve.assert_called_once()
            for more in (('side',ann(1)),('side',ann(3,'second'))):
                with self.assertRaises(guard.AssociationError):_sources(seen+[more],part,data,{})
            with self.assertRaises(guard.AssociationError):_sources(seen[:1],part,data,{})

    def test_detail_does_not_exclude_entire_sheet(self):
        mat=[1,0,0,0,1,0,0,0,1,.1,.1,0,1]
        view=dict(mat=mat,scale=1.,type=7)
        detail=dict(type=3,mat=mat[:12]+[5],scale=5.,outline=[300,310,370,380])
        edges={0:[0,'c',125,132,8,360,0,[],[],[25,32,0]],
               1:[1,'c',145,132,8,360,0,[],[],[45,32,0]]}
        faces=[dict(j=0,code=(4001,0,[0,0,0,80,65,40]))]
        recognized=dict(mouths=[dict(edge=i,view='front') for i in edges],families=[],
                        centerlines=[dict(view='front',axis='h',members=[0,1])])
        result=chains({'front':edges,'detail':{}},{'front':{},'detail':{}},faces,
                      {'front':view,'detail':detail},recognized,bounds=(20,10,450,400))
        self.assertEqual([(x['view'],x['value'])for x in result],[('front',20.)])

    def test_short_depth_shares_arrow_tail_outside_the_section(self):
        for i in (0,1):
            def pair(x,y):
                return (x,y) if i==0 else (y,x)
            edges={j:[j,'l',*pair(60,z),*pair(110,z)] for j,z in enumerate([64,104])}
            data=Obj(G={'cut':edges},views={'cut':dict(scale=.5)})
            tasks=[dict(axis='hv'[i],kind='depth',xy=pair(60+x,102),value=val,arrow=side,
                        edges=[ix,ix+1])
                   for ix,(x,val,side) in enumerate([(6.5,26,0),(15.5,10,1)])]
            space_sections([dict(view='cut',origin=pair(60,84),tasks=tasks)],data,(20,10,160,160))
            a,b=[t['xy'] for t in tasks]
            self.assertEqual(a[1-i],b[1-i])
            self.assertGreaterEqual(abs(a[1-i]-84),27.)
            self.assertEqual((a[i],b[i]),(66.5,75.5))
            self.assertEqual([t['edges'] for t in tasks],[[0,1],[1,2]])

    def test_nested_depths_clear_a_wall_beside_the_outer_level(self):
        for i in (0,1):
            def pt(x,y):return (y,x) if i else (x,y)
            edges={j:[j,'l',*pt(55,z),*pt(152,z)] for j,z in enumerate((70,130))}
            data=Obj(G={'cut':edges},views={'cut':dict(scale=1.)})
            tasks=[dict(axis='hv'[i],kind='depth',xy=pt(55+d/2,118),value=d,
                        arrow=int(d<20),edges=[0,1]) for d in (64,8)]
            row=dict(view='cut',origin=pt(55,100),tasks=tasks)
            space_sections([row],data,(12,12,180,180))
            long,short=[abs(t['xy'][1-i]-100) for t in tasks]
            self.assertGreaterEqual(short,37.)
            self.assertEqual(long-short,8.)
            self.assertEqual([t['xy'][i] for t in tasks],[87.,59.])
            # A tight sheet must still retain available inner space.
            for t in tasks:t['xy']=pt(t['xy'][i],118)
            space_sections([row],data,pt(10,64)+pt(170,136))
            self.assertTrue(all(abs(t['xy'][1-i]-100)<30. for t in tasks))

    def test_rendered_section_label_keeps_the_whole_depth_group_clear(self):
        import turret_native as native
        # Empty note text may still display a B-B label above the section.
        show=Obj(GetType=6,Visible=1)
        hide=Obj(GetType=6,Visible=0)
        b=Obj(call=lambda x:x,ob={'cut':dict(visible=show,hidden=hide)})
        row=dict(t=6,s='',text=[['B-B',99.,144.,0.,3.5,0.]])
        with patch.object(native,'display',return_value=row) as display:
            fixed=native.view_note_boxes(b)
            display.assert_called_once_with(b,'cut',show)
        self.assertEqual(len(fixed),1)
        edges={j:[j,'l',55,z,152,z] for j,z in enumerate((70,130))}
        data=Obj(G={'cut':edges},views={'cut':dict(scale=1.)})
        tasks=[dict(axis='h',kind='depth',xy=(55+d/2,118),value=d,
                    arrow=int(d<20),edges=[0,1]) for d in (64,8)]
        section=dict(view='cut',origin=(55,100),tasks=tasks)
        space_sections([section],data,(12,12,180,180),blocked=fixed)
        long,short=[t['xy'][1] for t in tasks]
        self.assertLessEqual(short,63.)
        self.assertEqual(short-long,8.)

    def test_parallel_depths_placed_outward(self):
        edges={1:[1,'c',110,115,8,180,0,[0,0,0],[0,0,0]],
               2:[2,'c',110,126,8,180,0,[0,0,0],[0,0,0]]}
        data=Obj(G={'s':edges},views={'s':dict(scale=.5)})
        tasks=[dict(view='s',mouth=i,tasks=[dict(axis='h',kind='depth',xy=(125,e[3]+12),
                                               value=60,edges=[i,4])])for i,e in edges.items()]
        space_sections(tasks,data,(20,10,450,400))
        first,second=[s['tasks'][0]for s in tasks]
        self.assertLess(first['xy'][1],115)
        self.assertGreater(second['xy'][1],126)
        self.assertEqual(first['edges'],[1,4])
        self.assertEqual(second['value'],60)

    def test_projection_of_real_drill_entrance(self):
        view=dict(type=2,scale=.5,mat=[1,0,0,0,1,0,0,0,1,.1,.1,0,.5])
        edge=[0,'c',100,100,10,180,0,[100,102.5,0],[100,97.5,0],[0,0,0]]
        item=dict(view='s',edge=0,binding=['Section','P'],center=[100,100],
                  expected=dict(kind='pipe',entry=[0,0,0],axis=[1,0,0],mouth_diameter=10,diameter=8))
        row=dict(n='P',type=6,t=4,hole=True,text=[['Rc',121,102,0,3.5,0]],
                 value=8.,line=[[100,98,120,101],[120,101,140,101]])
        args={'s':[row]},{'s':view},{'s':{0:edge}},[item]
        self.assertIn(('s','P'),section_guides(*args))
        edge[-1][0]=1.
        self.assertFalse(section_guides(*args))


if __name__=='__main__':unittest.main()
