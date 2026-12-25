import unittest
from math import acos,degrees,pi,sqrt
from pathlib import Path
from unittest.mock import patch
from copy import deepcopy
import check_stack
from split_bore import inspect_solids
from section_members import inspect_solids as members
try:
    from OCP.gp import gp_Ax1,gp_Ax2,gp_Dir,gp_Pnt,gp_Trsf
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
    from section_planes import _objects
except ImportError:BRepAlgoAPI_Cut=None


def body(r,x=0,z=2,h=20):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,0,z),gp_Dir(0,0,1)),r,h).Shape()


def cut(a,b):
    return next(_objects(BRepAlgoAPI_Cut(a,b).Shape(),TopAbs_SOLID))


def model(shaft=7,hub=7,offset=7,start=9,start2=9,r=1.5):
    a=cut(body(shaft),body(r,offset,start))
    b=cut(cut(body(14),body(hub,0,1,22)),body(r,offset,start2))
    return dict(A=a,B=b)


def rotate(models):
    t=gp_Trsf()
    t.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(0,1,0)),pi/4)
    return {k:BRepBuilderAPI_Transform(m,t,False).Shape() for k,m in models.items()}


@unittest.skipUnless(BRepAlgoAPI_Cut,'optional STEP')
class Split(unittest.TestCase):
    def setUp(self):
        self.spec=dict(id='pair',kind='split_bore',axis=[0,0,1],shaft='A',hub='B')
        self.models=model()
        self.section=dict(kind='section_members',id='side',at=0,view='F',
                    roles={'B':'pulley','A':dict(role='solid_shaft',direction=[0,0,1],point=[0,0,0])},
                    split_pairs=[dict(id='seat',shaft='A',hub='B')])

    def test_not_equal_halves_or_two_holes(self):
        result=inspect_solids(self.spec,self.models)
        self.assertEqual(result['issues'],[])
        hit,=result['bores']
        self.assertAlmostEqual(hit['wall_diameter_mm'],3.)
        self.assertAlmostEqual(hit['shaft_arc_deg'],2*degrees(acos(1.5/14)))
        self.assertAlmostEqual(hit['shaft_arc_deg']+hit['hub_arc_deg'],360.)
        self.assertNotIn('thread',hit)
        a,b=hit['confirmed_bands_mm'][0]
        self.assertAlmostEqual(a,9,places=5)
        self.assertAlmostEqual(b,22,places=5)

    def test_rotated_seams_and_reverse(self):
        for sign in [-1,1]:
            got=inspect_solids(dict(self.spec,axis=[sign,0,sign]),rotate(self.models))
            self.assertEqual(got['issues'],[])
            hit,=got['bores']
            self.assertAlmostEqual(hit['eccentricity_mm'],7.)
            a,b=hit['confirmed_bands_mm'][0]
            self.assertAlmostEqual(a,9 if sign==1 else -22,places=5)
            self.assertAlmostEqual(b,22 if sign==1 else -9,places=5)

    def test_off_pitch_inside_and_outside_journal(self):
        for d in [6.5,7.5,-7.2]:
            hit,=inspect_solids(self.spec,model(offset=d))['bores']
            self.assertAlmostEqual(hit['eccentricity_mm'],abs(d))
            self.assertAlmostEqual(hit['shaft_arc_deg'],2*degrees(acos((d*d+2.25-49)/(3*abs(d)))))

    def test_two_separate_walls_wrong_axis_and_clearance_are_not_keys(self):
        for data in [model(hub=7.1),model(offset=4),model(offset=10),
                     dict(self.models,B=model(offset=-7)['B']),
                     dict(self.models,B=model(r=1.6)['B'])]:
            r=inspect_solids(self.spec,data)
            self.assertEqual(r['issues'],['no_shared_wall'])
            self.assertFalse(r['bores'])
        self.assertFalse(inspect_solids(dict(self.spec,origin=[0,1,0]),self.models)['bores'])

    def test_incompatible_lengths_flag_only(self):
        result=inspect_solids(self.spec,model(start2=13))
        self.assertFalse(result['bores'])
        self.assertEqual(result['issues'],['partial_or_interrupted_match'])
        row,=result['review']
        self.assertAlmostEqual(row['confirmed_bands_mm'][0][0],13,places=5)
        self.assertAlmostEqual(row['incomplete_bands_mm'][0][0],9,places=5)

    def test_two_actual_openings_and_cli(self):
        files=dict(A='A.stp',B='B.stp')
        both={k:cut(m,body(1.5,-7,11)) for k,m in self.models.items()}
        with patch('step_preflight.read_solid',side_effect=lambda p:(both[p.stem],)):
            r=check_stack.solve(dict(models=files,shared=self.spec),Path('.'))
        self.assertEqual(len(r['bores']),2)
        self.assertEqual(r['issues'],[])

    def test_local_shaft_reveal_only_if_plane_contains_pilot(self):
        self.section['roles']['A']['reveal']=['socket']
        before=deepcopy(self.section)
        for _ in range(2):
            r=members(self.section,self.models)
            self.assertEqual(r['local'],{'A':['socket','seat/1']})
            self.assertEqual(r['issues'],['A:local_reveal'])
            self.assertEqual(self.section,before)
        del self.section['roles']['A']['reveal']
        r=members(dict(self.section,view='R'),self.models)
        self.assertEqual(r['issues'],['seat/1:choose_cut_through_bore'])
        self.assertFalse(r['local'])
        r=members(dict(self.section,view='U',at=15),self.models)
        self.assertEqual(r['sectioned'],['A','B'])
        self.assertFalse(r['local'])

    def test_names_and_missing_or_duplicate_pair(self):
        with self.assertRaises(ValueError):inspect_solids(dict(self.spec,hub='A'),self.models)
        with self.assertRaises(ValueError):inspect_solids(dict(self.spec,axis=[0,0,0]),self.models)
        with self.assertRaises(ValueError):inspect_solids(dict(self.spec,thread='M3'),self.models)
        self.section['split_pairs']*=2
        with self.assertRaises(ValueError):members(self.section,self.models)
