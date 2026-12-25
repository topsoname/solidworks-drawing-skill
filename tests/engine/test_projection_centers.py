"""Synthetic objects only. No examples need a model or a drawing file."""
from unittest import TestCase
from projection_centers import plan


class Intervals(TestCase):
    def setUp(self):
        self.inv=dict(box=(10,-2,0,52,2,40),planes=[1],features=[])

    def test_masking_both_margins_and_trimming_one_end(self):
        at=lambda a,b,shown:dict(a=(0,a),b=(0,b),visible=shown)
        edges=[at(0,10,True),at(23,18,False)]
        def trace(**opts):
            return plan(self.inv,'L',edges,dict(scale=.5,**opts))['traces'][0]['strokes']
        self.assertEqual(trace(),[[[0,10],[0,18]],[[0,23],[0,46]]])
        self.assertEqual(trace(hidden=False),[[[0,10],[0,46]]])
        self.assertFalse(plan(self.inv,'R',[at(0,40,True)],{})['traces'])
        self.assertFalse(plan(self.inv,'F',[],{})['traces'])

    def test_compares_only_the_specified_spans(self):
        t=lambda q:plan(self.inv,'U',[],dict(known=q))
        missing=t([])
        self.assertEqual(missing['add'],[[[7,0],[55,0]]])
        self.assertEqual(t(missing['add'])['status'],'agrees')
        self.assertEqual(t([[[54,0],[5,0]]])['status'],'agrees')
        self.assertEqual(t([[[0,0],[55,0]]])['recheck'],[[[0,0],[5,0]]])
        self.assertEqual(t([[[7,0],[12,0]],[[14,0],[55,0]]])['add'],[[[12,0],[14,0]]])

    def test_axis_waits_for_two_generators_when_hidden_suppressed(self):
        item=dict(kind='cylinder',axis=0,box=(8,-3,-3,33,3,3),center=(0,0,0),radius=3)
        inv=dict(self.inv,features=[item],planes=[])
        def trace(*levels):
            return plan(inv,'F',[dict(a=(8,y),b=(33,y),visible=True) for y in levels],
                        dict(hidden=False))['traces']
        self.assertEqual(trace(3),[])
        self.assertEqual(trace(3,-3)[0]['strokes'],[[[5,0],[36,0]]])

    def test_long_strokes_at_the_true_centre_and_rim(self):
        from center_pattern import pattern
        lines=[dict(strokes=[[[-16,0],[16,0]],[[0,-16],[0,16]]])]
        shape=dict(visible=True,center=(0,0),radius=13.)
        for d,spans in enumerate(pattern(lines,1,[shape])):
            self.assertEqual(len(spans)%2,1)
            self.assertGreaterEqual(len(spans),3)
            self.assertEqual([spans[0][0][d],spans[-1][-1][d]],[-16.,16.])
            for point in (-13.,0.,13.):
                self.assertTrue(any(a[d]<point-.3 and b[d]>point+.3 for a,b in spans[::2]))
        self.assertEqual(pattern(lines,.25)[0],[lines[0]['strokes'][0]])

    def test_fixed_camera_and_input(self):
        for opts in ({'scale':0},{'scale':True},{'symmetry':1},{'known':None},
                     {'known':[[[1,2],[4,3]]]},{'extra':3}):
            with self.assertRaises(ValueError):plan(self.inv,'F',[],opts)
        self.assertEqual(plan(self.inv,'L',[],{},other=1)['status'],'review')


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox as Box, BRepPrimAPI_MakeSphere as Sphere
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut as Cut
    from OCP.gp import gp_Pnt as P
    from step_sight import review,export
except ImportError:
    pass
else:
    class Solids(TestCase):
        def test_side_and_plan_share_only_proved_reflection(self):
            from unittest.mock import patch
            from projection_centers import inventory
            body=Box(P(1,-5,0),P(21,5,10)).Shape()
            notch=Box(P(14,-3,6),P(24,3,19)).Shape()
            part=Cut(body,notch).Shape()
            with patch('projection_centers.inventory',wraps=inventory) as inv:
                r=review(part,dict(U=dict(scan=False,centers=dict(known=[])),L=dict(centers={}),
                                   F=dict(centers={})))
                self.assertEqual(inv.call_count,1)
            self.assertEqual(r['U']['centers']['polygon_reflections'],[1])
            self.assertEqual(r['U']['centers']['add'],[[[-2,0],[24,0]]])
            self.assertEqual(r['L']['centers']['traces'][0]['strokes'],[[[0,-3],[0,13]]])
            self.assertEqual(r['F']['centers']['traces'],[])
            result=export(r,True)
            self.assertTrue(result['projection_review'])
            self.assertEqual(result['views']['U']['issues'],1)
            other=Cut(part,Box(P(2,1,1),P(3,2,2)).Shape()).Shape()
            self.assertEqual(inventory(other)['planes'],[])

        def test_matching_quarter_reliefs_extend_one_axis_without_inventing_a_bore(self):
            from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
            from OCP.gp import gp_Ax2,gp_Dir
            from projection_centers import inventory,plan
            def tool(x,length,r):
                return BRepPrimAPI_MakeCylinder(
                    gp_Ax2(P(x,0,28),gp_Dir(1,0,0)),r,length).Shape()
            def blank(r):
                part=Box(P(-24,0,0),P(24,29,28)).Shape()
                return Cut(Cut(part,tool(-27,17,11)).Shape(),tool(10,17,r)).Shape()
            obj=blank(11)
            data=inventory(obj)
            self.assertFalse(data['features'])
            self.assertFalse(data['planes'])
            self.assertEqual(data['round_planes'],[0])
            stroke,=plan(data,'U',[],{})['traces'][0]['strokes']
            self.assertEqual([p[0] for p in stroke],[0,0])
            self.assertAlmostEqual(stroke[0][1],-3)
            self.assertAlmostEqual(stroke[1][1],32)
            self.assertFalse(plan(data,'U',[],dict(symmetry=False))['traces'])
            self.assertFalse(plan(data,'L',[],{})['traces'])
            # Neither a change of radius nor a concealed offset pocket may
            # be overruled merely because the three outer spans still match.
            self.assertFalse(inventory(blank(10.95))['round_planes'])
            core=Box(P(16,6,7),P(22,13,12)).Shape()
            self.assertFalse(inventory(Cut(obj,core).Shape())['round_planes'])

        def test_two_channels_and_closed_bore_share_a_verified_reflection(self):
            from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
            from OCP.gp import gp_Ax2,gp_Dir
            from projection_centers import inventory,plan
            def tool(y,length,z,r):
                a=gp_Ax2(P(2,y,z),gp_Dir(0,1,0))
                return BRepPrimAPI_MakeCylinder(a,r,length).Shape()
            part=Box(P(-16,0,0),P(20,51,50)).Shape()
            for cutter in (tool(-1,16,50,5),tool(15,39,50,10),tool(-3,58,14,6)):
                part=Cut(part,cutter).Shape()
            data=inventory(part)
            self.assertEqual(data['round_planes'],[0])
            result=plan(data,'F',[],{})
            lines=[r['strokes'] for r in result['traces'] if 'plane' in r['sources']]
            self.assertEqual(lines,[[[[2,-3],[2,53]]]])

        def test_clipped_sphere_preserves_both_center_directions(self):
            cap=Cut(Sphere(P(14,8,2),13).Shape(),Box(P(-6,-12,7),P(35,32,24)).Shape()).Shape()
            t=review(cap,dict(U=dict(centers={},scan=False)))['U']['centers']
            self.assertEqual(len(t['traces']),2)
            for row in t['traces']:
                self.assertEqual(row['sources'],['sphere'])
            for a,b in zip(t['traces'][1]['strokes'][0],[[14,-8],[14,24]]):
                for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=5)
