"""Assembly convention is opt-in. Never erase a real transverse section."""
import unittest
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
except ImportError:
    BRepPrimAPI_MakeCylinder=None
from section_planes import sections


def cylinder(pt,axis,r,h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*pt),gp_Dir(*axis)),r,h).Shape()


def cut(part,tool):
    return BRepAlgoAPI_Cut(part,tool).Shape()


@unittest.skipUnless(BRepPrimAPI_MakeCylinder,'optional geometry kernel')
class Shaft(unittest.TestCase):
    def setUp(self):
        self.blank=cylinder((-18,3,-4),(1,0,0),18,83)
        self.hole=cut(self.blank,cylinder((10,3,-35),(0,0,1),2.5,60))
        self.seat=cut(self.blank,cylinder((36,1,16),(0,1,0),7,4))
        self.full=dict(id='A',kind='full',at=3,parent='U',shaft_axis='X')
        self.top=dict(self.full,kind='half',side='top',parent='R',divider=-4)

    def test_hatch_only_material_next_to_the_cross_hole(self):
        points=[dict(xy=[u,v],hatched=t) for u,v,t in [
            (13.5,5,False),(3,6,True),(10,-1,True),(6.5,6,True)]]
        row,=sections(self.hole,'F',[dict(self.top,shown=points)])
        self.assertEqual(row['status'],'review')
        self.assertEqual([q['action'] for q in row['checks']],
                         ['add_hatch','clear_hatch','clear_hatch','keep'])
        self.assertEqual([q['material'] for q in row['checks']],[True,True,False,True])
        loc,=row['local_sections']
        self.assertEqual(loc['kind'],'transverse')
        self.assertEqual(loc['extent'],[-4,14])
        self.assertEqual(len(loc['patches']),2)
        self.assertAlmostEqual(row['material_area_mm2'],(83-5)*18.,places=4)
        self.assertLess(row['area_mm2'],row['material_area_mm2']/8.)

    def test_full_and_reversed_section_and_mixed_mask(self):
        both=cut(self.seat,cylinder((10,3,-35),(0,0,1),2.5,60))
        for k in ('F','B'):
            row,=sections(both,k,[self.full])
            self.assertEqual(row['status'],'planned',row.get('reason'))
            self.assertEqual(len(row['regions']),3)
            key,=[r for r in row['local_sections'] if r['kind']=='arc_seat']
            self.assertEqual(key['origin'],[36 if k=='F' else -36,16])
            self.assertAlmostEqual(key['span'][1]-key['span'][0],2*(49-4)**.5)
            self.assertEqual(key['extent'],[9.,14.])
            self.assertEqual(len(key['limits']),6)

    def test_unsectioned_half_and_solid_journal_stay_clean(self):
        for m in (self.blank,self.seat):
            q,=sections(m,'F',[dict(self.top,side='bottom')])
            self.assertEqual(q['status'],'planned',q.get('reason'))
            self.assertGreater(q['material_area_mm2'],0.)
            self.assertEqual(q['regions'],[])
        original=dict(self.top)
        del original['shaft_axis']
        q,=sections(self.seat,'F',[original])
        self.assertGreater(q['area_mm2'],0.)
        self.assertNotIn('lining',q)

    def test_vertical_and_mirrored_coordinates(self):
        z=cylinder((7,3,6),(0,0,1),13,57)
        port=cut(z,cylinder((-17,3,38),(1,0,0),3,45))
        for k,divider in [('F',7),('B',-7)]:
            q,=sections(port,k,[dict(self.top,shaft_axis='Z',parent='U',side='left',divider=divider)])
            self.assertEqual(q['status'],'planned',q.get('reason'))
            loc,=q['local_sections']
            self.assertEqual(loc['origin'],[divider,38.])
            self.assertEqual(loc['extent'],[divider-13,divider])

    def test_fork_end_needs_a_break_even_if_the_pin_misses_the_cut(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        # The central plane cannot see either cheek or its transverse eye.
        slot=BRepPrimAPI_MakeBox(gp_Pnt(40,-2,-25),gp_Pnt(74,8,17)).Shape()
        fork=cut(self.blank,slot)
        fork=cut(fork,cylinder((54,-21,-4),(0,1,0),3,46))
        for view,sgn in [('F',1),('B',-1)]:
            shown=[dict(xy=[x*sgn,4],hatched=False) for x in (24,39,54)]
            row,=sections(fork,view,[dict(self.full,shown=shown)])
            self.assertEqual(row['status'],'review',row.get('reason'))
            self.assertEqual([r['action'] for r in row['checks']],['keep','add_hatch','keep'])
            self.assertEqual([r['material'] for r in row['checks']],[True,True,False])
            mask,=row['local_sections']
            self.assertEqual(mask['kind'],'fork')
            self.assertEqual(mask['open_side'],sgn)
            self.assertAlmostEqual(mask['station'],40.*sgn,places=5)
            self.assertAlmostEqual(mask['width'],10,places=5)
            self.assertEqual(len(mask['limits']),2)
            self.assertAlmostEqual(row['area_mm2'],36*mask['margin'],places=4)
            self.assertAlmostEqual(row['material_area_mm2'],36*58.)
        a,=sections(fork,'F',[self.top])
        self.assertEqual(a['status'],'planned',a.get('reason'))
        self.assertEqual(a['local_sections'][0]['extent'],[-4.,14.])

    def test_fork_with_nearby_cross_hole_and_unsymmetrical_slot(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        def fork(y):
            return cut(self.hole,BRepPrimAPI_MakeBox(gp_Pnt(15,y,-25),gp_Pnt(74,7,17)).Shape())
        row,=sections(fork(-1),'F',[self.full])
        self.assertEqual(row['status'],'planned',row.get('reason'))
        left,right=row['local_sections']
        self.assertEqual([left['kind'],right['kind']],['transverse','fork'])
        self.assertLess(left['span'][1]+left['margin'],right['station']-right['margin'])
        bad,=sections(fork(-3),'F',[self.full])
        self.assertEqual(bad['status'],'uncertain')
        self.assertIn('叉口',bad['reason'])

    def test_uncertain_when_evidence_is_lost(self):
        off=cut(self.blank,cylinder((10,4,-35),(0,0,1),2.5,60))
        tube=cut(self.blank,cylinder((-25,3,-4),(1,0,0),8,100))
        blind=cut(self.blank,cylinder((10,3,3),(0,0,1),2.5,20))
        for m,spec in [(tube,self.full),(off,self.full),(blind,self.full),
                       (self.blank,dict(self.top,divider=2)),
                       (self.hole,dict(self.top,shaft_axis='Y'))]:
            q,=sections(m,'F',[spec])
            self.assertEqual(q['status'],'uncertain')
            self.assertEqual(q['regions'],[])
        with self.assertRaises(ValueError):sections(self.blank,'F',[dict(self.top,shaft_axis=1)])
