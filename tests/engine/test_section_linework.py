"""Derive ink from retained solids, including hole edges behind an offset cut."""
import unittest
from math import pi
from section_linework import _clip,_minus
from section_planes import sections
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
except ImportError:
    BRepPrimAPI_MakeBox=None


class Intervals(unittest.TestCase):
    def test_arcs_on_both_sides_of_a_jog(self):
        e=dict(center=(3,-2),start_rad=0.,sweep_rad=2*pi,radius=7,visible=True)
        r=list(_clip(e,(0,3,12)))
        self.assertEqual(len(r),2)
        self.assertAlmostEqual(sum(t['sweep_rad'] for t in r),pi)
        other,=_minus([e],r,1.e-6)
        self.assertAlmostEqual(other['start_rad'],pi/2)
        self.assertAlmostEqual(other['sweep_rad'],pi)


def drill(m,x,y,r):
    tool=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,y,-2),gp_Dir(0,0,1)),r,25).Shape()
    return BRepAlgoAPI_Cut(m,tool).Shape()


def ink(s):
    return [dict(id=str(i),a=p,b=q) for i,(p,q) in enumerate(s)]


def rect(a,b):
    v=[(a,0),(a,12),(b,12),(b,0),(a,0)]
    return list(zip(v,v[1:]))


@unittest.skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class ProjectionAfterCut(unittest.TestCase):
    def setUp(self):
        self.blank=BRepPrimAPI_MakeBox(53.,38.,12.).Shape()
        self.one=drill(self.blank,12,9,4)
        self.plate=drill(self.one,36,26,6)
        self.path=[[-4,9],[23,9],[23,26],[55,26]]
        self.spec=dict(id='k',kind='offset',parent='U',cut_path=self.path,
                       arrows=[[0,1],[0,1]],linework={})

    def test_offset_takes_each_bore_at_its_axis_not_the_join(self):
        from step_sight import review,export
        wrong=rect(0,8)+rect(16,30)+rect(42,53)+[((23,0),(23,12))]
        section=dict(self.spec,linework=dict(drawn=ink(wrong),complete=True))
        sets=review(self.plate,{'F':dict(scan=False,sections=[section])})
        result,=sets['F']['sections']
        self.assertEqual(result['status'],'review')
        self.assertAlmostEqual(result['area_mm2'],(53-20)*12,places=5)
        self.assertEqual([q['at'] for q in result['stations']],[9,26])
        r=result['linework']
        self.assertEqual(r['unsupported_curves'],0)
        self.assertEqual(len(r['axial_openings']),2)
        self.assertEqual(len(r['add']),4)
        self.assertEqual(r['add'],r['missing_beyond'])
        self.assertEqual(r['remove'],[dict(a=[23,0],b=[23,12])])
        task,=export(sets,True)['projection_review']['tasks']
        self.assertIn('孔后',task['reason'])
        self.assertNotIn('visible',task['evidence']['linework'])
        correct=wrong[:-1]+[(q['a'],q['b']) for q in r['add']]
        row,=sections(self.plate,'F',[dict(self.spec,cut_path=self.path[::-1],
                   linework=dict(drawn=ink(correct),complete=True))])
        self.assertEqual(row['status'],'agrees')
        self.assertEqual(row['linework']['remove']+row['linework']['add'],[])

    def test_unresolved_curves_and_partial_openings_are_not_direct_repairs(self):
        from section_linework import _axis_holes,_bundle
        a=dict(a=[1,0],b=[1,2],visible=True)
        r=_bundle([a],dict(drawn=ink([[(2,0),(2,2)]]),complete=True),[a],1)
        self.assertEqual(r['add']+r['remove']+r['missing_beyond'],[])
        self.assertEqual(len(r['review']),2)
        self.assertEqual(_axis_holes(self.one,'F',[(9,(0,13.,52.))]),[])
        m=drill(self.blank,0,0,4)
        self.assertEqual(_axis_holes(m,'F',[(0,None)]),[])

    def test_rear_view_and_reflected_parent_only_reverse_projection(self):
        spec=dict(self.spec,parent='D',arrows=[[0,1],[0,1]],cut_path=[[x,-y] for x,y in self.path],
                  shown=[dict(xy=[-36,8],hatched=False),dict(xy=[-18,8],hatched=True)])
        row,=sections(self.plate,'B',[spec])
        self.assertEqual(row['status'],'agrees',row.get('reason'))
        self.assertEqual([t['at'] for t in row['stations']],[26,9])
        self.assertEqual(len(row['linework']['beyond']),4)
        self.assertTrue(all(s['a'][0]<0 for s in row['linework']['beyond']))

    def test_aligned_edge_on_projection_is_not_lost(self):
        inked=rect(0,53)+[((8,0),(8,12)),((16,0),(16,12))]
        q=dict(id='a',kind='full',at=9,parent='U',linework=dict(drawn=ink(inked),complete=True))
        row,=sections(self.one,'F',[q])
        self.assertEqual(row['status'],'agrees')
        self.assertEqual(len(row['linework']['beyond']),2)

    def test_half_divider_never_generates_a_spurious_stroke(self):
        q=dict(id='A',kind='half',at=9,parent='R',divider=6,side='top',
               linework=dict(drawn=ink([[(0,6),(53,6)]])))
        row,=sections(self.one,'F',[q])
        self.assertEqual(row['status'],'review')
        self.assertEqual(len(row['linework']['remove']),1)
        for e in row['linework']['beyond']:self.assertAlmostEqual(e['a'][1],12)

    def test_jog_through_unrelated_hole_and_bad_arrows_go_to_review(self):
        m=drill(self.plate,23.,17.,2.)
        for shape,q in [(m,self.spec),(self.plate,dict(self.spec,arrows=[[0,-1],[0,1]])),
                        (self.plate,dict(self.spec,cut_path=[[1,9],[22,9],[22,26],[55,26]])),
                        (self.plate,dict(self.spec,cut_path=[[-2,9],[12,9],[12,26],[55,26]]))]:
            row,=sections(shape,'F',[q])
            self.assertEqual(row['status'],'uncertain')
            self.assertEqual(row['regions'],[])

    def test_boundary_requires_another_sample(self):
        q=dict(self.spec,shown=[dict(xy=[23,5],hatched=True)])
        row,=sections(self.plate,'F',[q])
        self.assertEqual(row['checks'][0]['action'],'review_boundary')
        for value in (None,{'complete':True},{'drawn':[dict(id='x',expect='absent')]}):
            with self.assertRaises(ValueError):sections(self.plate,'F',[dict(self.spec,linework=value)])
