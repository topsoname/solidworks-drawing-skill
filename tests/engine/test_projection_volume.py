from unittest import TestCase, skipUnless
from projection_volume import layers, distinguish
from step_sight import review, export
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse
    from OCP.gp import gp_Pnt
except ImportError:BRepPrimAPI_MakeBox=None


def block(a,b):
    return BRepPrimAPI_MakeBox(gp_Pnt(*a),gp_Pnt(*b)).Shape()


@skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class Regions(TestCase):
    def setUp(self):
        self.wall=block((-8,-6,20),(8,9,50))
        self.open=BRepAlgoAPI_Cut(self.wall,block((-3,-10,25),(5,12,44))).Shape()
        # A small rib reaches into the air window but misses the centre ray.
        self.rib=BRepAlgoAPI_Fuse(self.open,block((-4,5,31),(3,6,32))).Shape()
        self.check=dict(id='pocket',window=[-8,27,5,42],from_view='F',
                        spans=[[-8,-3,'solid'],[-3,5,'clear'],[5,8,'solid']])

    def test_thickness_gap_and_export_to_triage(self):
        plan=dict(L=dict(scan=False,layers=[self.check],probes=[[1,33]]))
        good=review(self.open,plan)
        self.assertEqual(good['L']['probes'][0]['state'],'separated')
        self.assertEqual(good['L']['issues'],0)
        self.assertEqual(export(good,False)['views']['L']['layers'],1)
        bad=review(self.rib,plan)
        self.assertEqual(bad['L']['probes'],good['L']['probes'])
        self.assertEqual(bad['L']['issues'],1)
        ribs=bad['L']['layers'][0]['cells']
        self.assertAlmostEqual(ribs[1]['conflict_mm3'],6.)
        self.assertEqual(ribs[1]['reason'],'unexpected_material')
        report=export(bad,True)
        self.assertIn('空隙',report['projection_review']['tasks'][0]['reason'])

    def test_change_view_signs_and_coordinate_order(self):
        r=dict(self.check,window=[-5,27,8,42],from_view='B',
               spans=[[-8,-5,'solid'],[-5,3,'clear'],[3,8,'solid']])
        a,=layers(self.open,'R',[r])
        self.assertEqual(a['status'],'agrees')
        self.assertEqual(a['cells'][1]['bounds'],[[-3,-5,27],[5,8,42]])
        b,=layers(self.open,'U',[dict(self.check,window=[-2,-3,4,3],from_view='L',
                                     spans=[[20,25,'solid'],[25,44,'clear'],[44,50,'solid']])])
        self.assertEqual(b['status'],'agrees')
        self.assertEqual(b['cells'][1]['bounds'],[[-2,-3,25],[4,3,44]])
        c,=layers(self.open,'B',[dict(self.check,window=[-4,27,2,39],from_view='D',
                                     spans=[[-9,6,'solid']])])
        self.assertEqual(c['cells'][0]['reason'],'missing_material')
        self.assertAlmostEqual(c['cells'][0]['conflict_mm3'],6*15*12.)

    def test_only_pick_a_unique_candidate(self):
        one=dict(L=dict(layers=[self.check]))
        candidates=dict(hit=self.open,rib=self.rib,solid=self.wall)
        self.assertEqual(distinguish(candidates,one)['selected'],'hit')
        self.assertIsNone(distinguish(dict(candidates,copy=self.open),one)['selected'])
        self.assertIsNone(distinguish(dict(rib=self.rib,solid=self.wall),one)['selected'])
        trace=dict(id='under',a=[-8,25],b=[5,25],expect='hidden')
        self.assertIsNone(distinguish(candidates,dict(L=dict(checks=[trace])))['selected'])
        with self.assertRaises(ValueError):distinguish(candidates,dict(L={}))

    def test_invalid_layers(self):
        for row in [dict(self.check,from_view='R'),dict(self.check,window=[0,0,1,0]),
                    dict(self.check,spans=[[0,2,'solid'],[1,4,'clear']]),
                    dict(self.check,spans=[]),dict(self.check,spans=[[0,2,'void']])]:
            with self.assertRaises(ValueError):layers(self.open,'L',[row])
