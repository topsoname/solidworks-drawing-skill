import math
from unittest import TestCase
from projection_intervals import compare
from step_sight import export


def verify(segments,**fields):
    return compare([dict(id='edge',**fields)],segments)[0]


class Trace(TestCase):
    def test_partial_visibility_and_reversed_endpoints(self):
        shapes=[dict(visible=False,a=(0,1),b=(9,1)),
                dict(visible=True,a=(6,1),b=(3,1)),
                dict(visible=True,a=(9,1.1),b=(1,1.1)),
                dict(visible=True,a=(5,0),b=(5,2))]
        r=verify(shapes,a=[10,1],b=[0,1])
        self.assertEqual(r['actual'],'mixed')
        self.assertEqual([s['state'] for s in r['runs']],['missing','hidden','visible','hidden'])
        self.assertEqual([s['b'][0] for s in r['runs']],[9,6,3,0])
        self.assertEqual(verify(shapes,a=(5,1),b=(6,1))['status'],'agrees')
        self.assertEqual(verify(shapes,a=(3,1),b=(1,1),expect='hidden')['status'],'agrees')

    def test_strict_span(self):
        edges=[dict(visible=True,a=(0,0),b=(.6,0)),dict(visible=True,a=(.600001,0),b=(1,0))]
        self.assertEqual(verify(edges,a=(0,0),b=(1,0))['actual'],'visible')
        edges[1]['a']=(.60005,0)
        self.assertEqual(verify(edges,a=(0,0),b=(1,0))['actual'],'mixed')
        edges[1]['a']=(.6,.001)
        self.assertEqual(verify(edges,a=(.8,0),b=(1,0))['actual'],'missing')
        self.assertEqual(verify(edges,a=(0,1),b=(1,1),expect='absent')['status'],'agrees')

    def test_arcs_crossing_origin(self):
        rim=dict(center=(1,3),radius=7)
        shapes=[dict(**rim,visible=True,start_rad=math.radians(325),sweep_rad=math.radians(75)),
                dict(**rim,visible=False,start_rad=.12,sweep_rad=math.tau)]
        r=verify(shapes,**rim)
        self.assertEqual([s['state'] for s in r['runs']],['visible','hidden','visible'])
        self.assertAlmostEqual(r['runs'][0]['sweep_deg'],40.)
        self.assertAlmostEqual(r['runs'][-1]['start_deg'],325.)
        self.assertEqual(verify(shapes,**rim,start_deg=-30,sweep_deg=45)['actual'],'visible')
        self.assertEqual(verify(shapes,center=(1,2),radius=7)['actual'],'missing')
        self.assertEqual(verify(shapes,center=(1,3),radius=7.1)['actual'],'missing')
        r=compare([dict(id='x',center=(1,1),radius=7,expect='absent')],shapes,other_curves=1)
        self.assertEqual(r[0]['status'],'unresolved')

    def test_visible_curve_ends_over_a_longer_hidden_edge(self):
        # A trimmed curve seen edge-on projects to the vertical boundary.
        # Computing the arc endpoint can leave one ulp of background exposed.
        back=dict(visible=False, a=(31,0), b=(31,60))
        p,q=(31,17.),(31,29.)
        front=dict(visible=True, a=q, b=(31,math.nextafter(17.,18.)))
        for a,b in ((p,q),(q,p)):
            r=verify([front,back],a=a,b=b)
            self.assertEqual(r['actual'],'visible')
            self.assertEqual(len(r['runs']),1)
        seam=dict(front,b=(31,17.0000001))
        self.assertEqual(verify([seam,back],a=p,b=q)['actual'],'mixed')

    def test_no_fictitious_hidden_speck_at_circle_join(self):
        props=dict(center=(0.,0.),radius=8.)
        up=dict(**props,visible=True,start_rad=0.,sweep_rad=math.pi)
        down=dict(**props,visible=True,start_rad=math.nextafter(math.pi,4.),sweep_rad=math.pi)
        back=dict(**props,visible=False,start_rad=0.,sweep_rad=math.tau)
        self.assertEqual(verify([up,down,back],**props)['actual'],'visible')
        down['start_rad']+=1.e-8
        self.assertEqual(verify([up,down,back],**props)['actual'],'mixed')

    def test_incomplete_or_invalid(self):
        for row in [dict(a=(1,0),b=(1,0)),dict(a=(False,0),b=(2,1)),dict(a=(math.inf,0),b=(1,1)),
                    dict(center=(0,0),radius=0),dict(center=(1,0),radius=1,sweep_deg=-1),
                    dict(expect='maybe',a=(0,0),b=(1,0)),dict(a=(0,0),b=(1,0),expected='visible')]:
            with self.subTest(row=row),self.assertRaises(ValueError):verify([],**row)


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt, gp_Ax2, gp_Dir
    from step_sight import review
except ImportError:
    pass
else:
    class MeasuredProjection(TestCase):
        def test_internal_trace_of_tangential_overlap_is_not_a_rib(self):
            from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
            from OCP.TopAbs import TopAbs_INTERNAL,TopAbs_EDGE
            from OCP.TopExp import TopExp_Explorer
            from step_sight import _project
            base=BRepPrimAPI_MakeBox(gp_Pnt(-15,-10,0),gp_Pnt(15,10,6)).Shape()
            axis=gp_Ax2(gp_Pnt(0,0,2),gp_Dir(0,0,1))
            tube=BRepPrimAPI_MakeCylinder(axis,10.,14.).Shape()
            join=BRepAlgoAPI_Fuse(base,tube)
            join.SimplifyResult()
            part=join.Shape()
            def count():
                it=TopExp_Explorer(part,TopAbs_EDGE)
                n=0
                while it.More():
                    n+=it.Current().Orientation()==TopAbs_INTERNAL
                    it.Next()
                return n
            before=count()
            for view in ('F','B'):
                edges,_=_project(part,view)
                self.assertEqual(verify(edges,a=[0,2],b=[0,6])['actual'],'missing')
                self.assertEqual(verify(edges,a=[10,6],b=[10,16])['actual'],'visible')
                self.assertEqual(verify(edges,a=[-15,6],b=[15,6])['actual'],'visible')
            self.assertEqual(count(),before)
            hole=BRepPrimAPI_MakeCylinder(axis,4.,20.).Shape()
            cut=BRepAlgoAPI_Cut(part,hole).Shape()
            edges,_=_project(cut,'F')
            self.assertEqual(verify(edges,a=[4,2],b=[4,6])['actual'],'hidden')

        def test_tangent_wall_and_radius_are_not_a_ledge(self):
            # Clip a real cylinder to a quadrant, tangent to the front wall.
            from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Fuse
            from step_sight import _project
            def box(a,b):
                return BRepPrimAPI_MakeBox(gp_Pnt(*a),gp_Pnt(*b)).Shape()
            base=box((0,0,0),(15,13,7))
            axis=gp_Ax2(gp_Pnt(6,13,7),gp_Dir(1,0,0))
            tube=BRepPrimAPI_MakeCylinder(axis,13.,9.).Shape()
            quarter=BRepAlgoAPI_Common(tube,box((6,0,7),(15,13,20))).Shape()
            join=BRepAlgoAPI_Fuse(base,quarter)
            join.SimplifyResult()
            body=join.Shape()
            req=[dict(id='shoulder',a=[0,7],b=[6,7]),
                 dict(id='smooth',a=[6,7],b=[15,7],expect='absent'),
                 dict(id='outside',a=[15,0],b=[15,20])]
            # Cover full-view and section readers. Regularity must be local.
            result=review(body,{'F':dict(checks=req,scan=False)})
            self.assertEqual(result['F']['issues'],0)
            edges,_=_project(body,'F')
            self.assertEqual([r['actual'] for r in compare(req,edges)],['visible','missing','visible'])
            edges,_=_project(body,'R')
            self.assertEqual(verify(edges,center=(13,7),radius=13,
                                    start_deg=90,sweep_deg=90)['actual'],'visible')

        def test_slot_rear_wall_and_separate_layers(self):
            src=BRepPrimAPI_MakeBox(22.,14.,9.).Shape()
            tool=BRepPrimAPI_MakeBox(gp_Pnt(-1,-1,3),gp_Pnt(15,15,6)).Shape()
            part=BRepAlgoAPI_Cut(src,tool).Shape()
            plan={'U':dict(probes=[[6,8],[17,8],[30,7],[15,6]],checks=[
                dict(id='root',a=[15,0],b=[15,14],expect='hidden')]),
                  'D':dict(probes=[[6,-8]],scan=False)}
            out=review(part,plan)
            self.assertTrue(out['U']['split_detected'])
            self.assertGreater(out['U']['auto_separated'],0)
            self.assertEqual(out['U']['checks'][0]['actual'],'hidden')
            rays=out['U']['probes']
            self.assertEqual([q['state'] for q in rays],['separated','solid','clear','uncertain'])
            self.assertEqual(rays[0]['material'],[[9,6],[3,0]])
            self.assertEqual(out['D']['probes'][0]['material'],[[0,-3],[-6,-9]])
            self.assertEqual(out['D']['auto_count'],0)
            result=export(out,True)
            self.assertEqual(result['projection_review']['by_route'],{'projection':1})
            self.assertEqual(set(export(out,False)),{'views'})
            self.assertNotIn('root',str(export(out,False)))

        def test_stepped_hole_is_not_a_visible_circle_from_both_sides(self):
            part=BRepPrimAPI_MakeBox(40.,25.,15.).Shape()
            for r,z in [(3,-1),(6,11)]:
                tool=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(23,9,z),gp_Dir(0,0,1)),r,18).Shape()
                part=BRepAlgoAPI_Cut(part,tool).Shape()
            plan={v:dict(checks=[dict(id=str(r),center=(23,y),radius=r) for r in (3,6)])
                  for v,y in [('U',9),('D',-9)]}
            out=review(part,plan)
            self.assertEqual(out['U']['issues'],0)
            self.assertEqual(out['D']['issues'],1)
            self.assertEqual(out['D']['checks'][1]['actual'],'hidden')
            self.assertEqual(export(out,True)['projection_review']['tasks'][0]['view'],'D')

        def test_no_implied_view(self):
            solid=BRepPrimAPI_MakeBox(2.,2.,2.).Shape()
            for plan in ({},{'foo':{}},{'L':dict(scan=1)},{'U':{'check':[]}}):
                with self.assertRaises(ValueError):review(solid,plan)
