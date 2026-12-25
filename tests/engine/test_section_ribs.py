from math import dist,pi
from unittest import TestCase,skipUnless
from section_planes import sections
from isometric_study import render
try:
    from OCP.gp import gp_Pnt,gp_Vec,gp_Dir,gp_Ax2
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakePrism,BRepPrimAPI_MakeCylinder
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse,BRepAlgoAPI_Cut
except ImportError:BRepPrimAPI_MakeBox=None


def yoke():
    def box(x0,y0,z0,x1,y1,z1):
        return BRepPrimAPI_MakeBox(gp_Pnt(x0,y0,z0),gp_Pnt(x1,y1,z1)).Shape()
    def roller(r):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(50,-12,0),gp_Dir(0,1,0)),r,24.).Shape()
    s=box(0,-12,-8,6,12,8)
    for other in (box(6,-9,-2,50,9,2),box(6,-1.5,-6,50,1.5,6),roller(8.)):
        op=BRepAlgoAPI_Fuse(s,other)
        op.SimplifyResult()
        s=op.Shape()
    return BRepAlgoAPI_Cut(s,roller(3.)).Shape()


@skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class BearingJoint(TestCase):
    def setUp(self):
        self.body=yoke()
        self.web=dict(id='longitudinal',axis='Z',xy=[24.,-5.])
        self.spec=dict(id='A',kind='half',parent='L',side='bottom',divider=0.,
                       at=0.,ribs=[self.web],linework={})

    def test_crossing_rib_retains_transverse_and_round_boss(self):
        # The projected chords of the two sides end at x=42.254...
        # The centre cut must intersect the actual cylinder at x=42.
        points=[dict(xy=p,hatched=v) for p,v in
                (([18.,-5.],False),([18.,-1.],True),([42.05,-5.],True),([51.,-5.],False))]
        r,=sections(self.body,'U',[dict(self.spec,shown=points)])
        self.assertEqual(r['status'],'agrees',r.get('reason'))
        self.assertEqual([q['material'] for q in r['checks']],[True,True,True,False])
        self.assertAlmostEqual(r['ribs'][0]['area_mm2'],36*7.5)
        self.assertAlmostEqual(r['ribs'][0]['boss_offsets_mm'][0],8.-60**.5)
        self.assertEqual(len(r['rib_interfaces']),3)
        self.assertTrue(any(all(abs(e[k][0]-42.)<1.e-6 for k in ('a','b'))
                            for e in r['rib_interfaces']))
        self.assertAlmostEqual(r['area_mm2'],12*6+36*1.5+12*10)
        self.assertTrue(any(all(abs(e[k][1]+1.5)<1.e-6 for k in ('a','b'))
                            for e in r['linework']['visible'] if 'a' in e))

    def test_eccentric_plane_uses_secant_not_radius_or_chord(self):
        other=dict(self.web,id='other',xy=[18.,5.])
        spec=dict(id='A',kind='full',parent='F',at=1.,ribs=[self.web,other])
        s,=sections(self.body,'U',[spec])
        self.assertEqual(s['status'],'planned',s.get('reason'))
        self.assertAlmostEqual(s['material_area_mm2']-s['area_mm2'],15.*(44.-63**.5))
        self.assertAlmostEqual(s['ribs'][1]['boss_offsets_mm'][0],63**.5-60**.5)

    def test_dont_reassign_seed_inside_bearing(self):
        spec=dict(self.spec,ribs=[dict(self.web,xy=[42.05,-5.])])
        r,=sections(self.body,'U',[spec])
        self.assertEqual(r['status'],'uncertain')
        self.assertIn('支座',r['reason'])


def mount():
    foot=BRepPrimAPI_MakeBox(60.,20.,6.).Shape()
    post=BRepPrimAPI_MakeBox(gp_Pnt(30,0,6),gp_Pnt(38,20,30)).Shape()
    shape=BRepAlgoAPI_Fuse(foot,post).Shape()
    for x,dx in [(30,-20),(38,17)]:
        p=BRepBuilderAPI_MakePolygon()
        for X,z in [(x,6),(x+dx,6),(x,26)]:p.Add(gp_Pnt(X,7,z))
        p.Close()
        face=BRepBuilderAPI_MakeFace(p.Wire()).Face()
        rib=BRepPrimAPI_MakePrism(face,gp_Vec(0,6,0)).Shape()
        op=BRepAlgoAPI_Fuse(shape,rib)
        op.SimplifyResult()
        shape=op.Shape()
    return shape


@skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class RibSections(TestCase):
    def setUp(self):
        self.shape=mount()
        self.r=dict(id='gusset',axis='Y',xy=[22,11])
        self.plan=dict(id='A',kind='full',parent='U',at=10,ribs=[self.r])

    def test_two_webs_keep_thickness_in_material_only(self):
        ribs=[self.r,dict(self.r,id='r',xy=[42,12])]
        plan=dict(self.plan,ribs=ribs,shown=[dict(xy=[22,10],hatched=False),
                   dict(xy=[32,8],hatched=True),dict(xy=[9,15],hatched=False)])
        s,=sections(self.shape,'F',[plan])
        self.assertEqual(s['status'],'agrees',s.get('reason'))
        self.assertEqual(len(s['rib_interfaces']),4)
        self.assertAlmostEqual(s['material_area_mm2'],60*6+24*8+370)
        self.assertAlmostEqual(s['area_mm2'],60*6+24*8)
        self.assertAlmostEqual(s['ribs'][1]['thickness_mm'],6)
        self.assertEqual([(t['material'],t['lining_required']) for t in s['checks']],
                         [(True,False),(True,True),(False,False)])
        # Reverse viewing direction in a paired projection.
        back=dict(self.plan,ribs=[dict(self.r,xy=[-22,11])])
        other,=sections(self.shape,'B',[back])
        self.assertAlmostEqual(other['area_mm2'],60*6+24*8+170)

    def test_actual_cut_supplies_outline_and_extra_conventional_lines(self):
        q,=sections(self.shape,'F',[dict(self.plan,linework={})])
        self.assertEqual(q['status'],'planned',q.get('linework'))
        lines=q['linework']['visible']
        for seam in q['rib_interfaces']:
            self.assertTrue(any('a' in e and all(dist(e[k],seam[k])<.001 for k in ('a','b')) for e in lines))
        drawn=[dict(e,id=str(i)) for i,e in enumerate(lines)]
        row,=sections(self.shape,'F',[dict(self.plan,linework=dict(drawn=drawn,complete=True))])
        self.assertEqual(row['status'],'agrees',row.get('linework'))

    def test_isometric_preserves_the_second_arm_at_full_area(self):
        cut=dict(parent='U',cut_path=[[-5,10],[34,10],[34,-5]],arrows=[[0,1],[1,0]],
                 lining=dict(ribs={'F':[self.r]}))
        _,s=render(self.shape,dict(eye=[-1,-1,1],cut=cut))
        self.assertAlmostEqual(s['section_mm2']['F'],34*6+4*24)
        self.assertAlmostEqual(s['section_mm2']['L'],30*10)
        self.assertEqual(len(s['unlined_ribs']['F']['interfaces']),2)
        with self.assertRaises(ValueError):
            render(self.shape,dict(eye=[-1,-1,1],cut=dict(cut,lining=dict(ribs={'R':[self.r]}))))

    def test_hole_normal_to_skin_is_preserved_in_material_test(self):
        axis=gp_Ax2(gp_Pnt(26,-1,12),gp_Dir(0,1,0))
        shape=BRepAlgoAPI_Cut(self.shape,BRepPrimAPI_MakeCylinder(axis,2.,25.).Shape()).Shape()
        s,=sections(shape,'F',[dict(self.plan,shown=[dict(xy=[26,12],hatched=False)])])
        self.assertEqual(s['status'],'agrees',s.get('reason'))
        self.assertFalse(s['checks'][0]['material'])
        self.assertAlmostEqual(s['ribs'][0]['area_mm2'],200-4*pi)

    def test_do_not_hide_an_unconfirmed_region(self):
        for ribs in [[dict(self.r,axis='X')],[dict(self.r,xy=[10,21])],
                     [dict(self.r,xy=[5,4])],[self.r,dict(self.r,id='again')]]:
            s,=sections(self.shape,'F',[dict(self.plan,ribs=ribs)])
            self.assertEqual(s['status'],'uncertain')
        blind=BRepPrimAPI_MakeBox(gp_Pnt(25,6,12),gp_Pnt(28,8,15)).Shape()
        shape=BRepAlgoAPI_Cut(self.shape,blind).Shape()
        s,=sections(shape,'F',[self.plan])
        self.assertEqual(s['status'],'uncertain')
        # Both sides remain intact even when a hidden void interrupts the thickness.
        pocket=BRepPrimAPI_MakeBox(gp_Pnt(25,8,12),gp_Pnt(28,9,15)).Shape()
        model=BRepAlgoAPI_Cut(self.shape,pocket).Shape()
        q,=sections(model,'F',[self.plan])
        self.assertEqual(q['status'],'uncertain')
        self.assertIn('缺口',q['reason'])
