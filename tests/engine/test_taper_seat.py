import unittest
from math import pi, sqrt
from taper_seat import inspect_solids
from dimension_evidence import check
try:
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone, BRepPrimAPI_MakeCylinder
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir
    from OCP.TopAbs import TopAbs_SOLID
    from section_planes import _objects
    from terminal_seat import _translate, _extrema
except ImportError:BRepAlgoAPI_Cut=None


class Taper(unittest.TestCase):
    def setUp(self):
        self.row=dict(id='t',kind='taper_seat',
            female=dict(span_mm=[14,34],diameters_mm=[10,14]),
            male=dict(span_mm=[-3,22],diameters_mm=[9,None],ratio='1:5',narrow_at='start'),
            align=[dict(id='passage',fixed_mm=20,moving_mm=5)])

    def test_translation_and_diameter_not_radius(self):
        r=check(self.row)
        # At the first shared station the male must have grown by 1 mm
        # in diameter, requiring 5 mm of travel along its axis.
        self.assertEqual(r['shift_mm'],12.)
        self.assertEqual(r['contact_span_mm'],[14,34])
        self.assertEqual(r['issues'],['station_conflict:passage'])
        self.assertFalse(r['nominal_unique'])
        self.row['align'][0]['moving_mm']=8
        self.assertTrue(check(self.row)['nominal_unique'])

    def test_smaller_diameter_at_the_other_end(self):
        self.row.update(female=dict(span_mm=[2,12],diameters_mm=[18,13]),
                        male=dict(span_mm=[1,9],diameters_mm=[None,15],ratio='.5:1',narrow_at='end'),
                        align=[])
        r=check(self.row)
        self.assertAlmostEqual(r['shift_mm'],-1.)
        self.assertEqual(r['contact_span_mm'],[2,8])
        self.assertEqual(r['diameter_interval_mm'],[18,15])

    def test_not_every_cone_pair_has_a_solution(self):
        for d,issue in [([8,4],'taper_reversed'),([8,10],'taper_mismatch'),([20,24],'no_finite_seat')]:
            self.row['female']['diameters_mm']=d
            r=check(self.row)
            self.assertEqual(r['issues'],[issue])
            self.assertNotIn('shift_mm',r)
        self.row['male'].pop('narrow_at')
        with self.assertRaises(ValueError):check(self.row)


def seat():
    return dict(kind='taper_seat',id='contact',axis=[0,0,1],female='base',male='hub')


def cut(a,b):
    m,=_objects(BRepAlgoAPI_Cut(a,b).Shape(),TopAbs_SOLID)
    return m


def tool(x=0,z=0):
    return BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(x,0,z),gp_Dir(0,0,1)),3.,6.,12.).Shape()


def port(m,z=6,d=(1,0,0)):
    axis=gp_Ax2(gp_Pnt(-14*d[0],-14*d[1],z),gp_Dir(*d))
    return cut(m,BRepPrimAPI_MakeCylinder(axis,1.,28.).Shape())


@unittest.skipUnless(BRepAlgoAPI_Cut,'optional geometry kernel')
class OnSolids(unittest.TestCase):
    def setUp(self):
        self.block=BRepPrimAPI_MakeBox(gp_Pnt(-10,-10,2),20,20,8).Shape()
        self.base=cut(self.block,tool())
        self.hub=tool(z=-3)
        self.parts={'base':self.base,'hub':self.hub}

    def test_area_signed_translation_and_unchanged_inputs(self):
        for sign in (1,-1):
            r=inspect_solids(dict(seat(),axis=[0,0,sign]),self.parts)
            self.assertEqual(r['issues'],[])
            self.assertAlmostEqual(r['shift_mm'],sign*3)
            self.assertAlmostEqual(r['translation_mm'][2],3.)
            self.assertAlmostEqual(r['contact_area_mm2'],pi*(3.5+5.5)*sqrt(8**2+2**2),places=5)
        self.assertAlmostEqual(_extrema(self.hub,(0,0,1))[0],-3.)

    def test_angular_and_axial_alignment_are_independent(self):
        target=dict(seat(),cross_bore=dict(diameters_mm=[2,2],angle_deg=0))
        p=dict(base=port(self.base),hub=port(self.hub,3,(0,1,0)))
        r=inspect_solids(target,p)
        self.assertEqual(r['issues'],['cross_bore_angle'])
        self.assertFalse(r['trial_available'])
        self.assertAlmostEqual(r['cross_bore']['angle_deg'],90)
        target['cross_bore']['angle_deg']=90
        self.assertTrue(inspect_solids(target,p)['trial_available'])
        p['hub']=port(self.hub,5,(0,1,0))
        self.assertIn('cross_bore_station',inspect_solids(target,p)['issues'])
        p['hub']=self.hub
        self.assertIn('select_cross_bore',inspect_solids(target,p)['issues'])

    def test_missing_pair_and_collision_after_translation(self):
        self.assertIn('offset_axes',inspect_solids(seat(),dict(self.parts,hub=tool(1,-3)))['issues'])
        self.assertIn('no_cone_pair',inspect_solids(dict(seat(),ratio='1:4'),self.parts)['issues'])
        self.assertIn('no_cone_pair',inspect_solids(dict(seat(),origin=[1,0,0]),self.parts)['issues'])
        other=BRepPrimAPI_MakeBox(2,2,2).Shape()
        r=inspect_solids(seat(),dict(self.parts,obstacle=other))
        self.assertIn('solid_overlap:obstacle',r['issues'])
        self.assertFalse(r['trial_available'])
