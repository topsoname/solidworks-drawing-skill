"""A sliding handle in a drilled shaft. All dimensions are fictitious."""
import unittest
from copy import deepcopy
from section_members import inspect_solids
from shaft_crossing import prepare_window, window_paths
try:
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.TopAbs import TopAbs_SOLID
    from section_planes import _objects
    from study_union import volume
except ImportError:BRepPrimAPI_MakeCylinder=None


def cylinder(p,n,r,h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p),gp_Dir(*n)),r,h).Shape()


def bore(m,tool):
    solid,=_objects(BRepAlgoAPI_Cut(m,tool).Shape(),TopAbs_SOLID)
    return solid


def grip(r=3,x=0,length=34):
    return cylinder([x,5,16],[1,0,0],r,length)


@unittest.skipUnless(BRepPrimAPI_MakeCylinder,'optional geometry kernel')
class ShaftCrossing(unittest.TestCase):
    def setUp(self):
        self.blank=cylinder([15,5,-30],[0,0,1],11,56)
        self.shaft=bore(self.blank,grip())
        self.scene=dict(S=self.shaft,H=grip())
        self.roles=dict(S=dict(role='solid_shaft',point=[15,5,-28],direction=[0,0,-2]),
                        H=dict(role='solid_handle',point=[1,5,16],direction=[1,0,0]))
        self.item=dict(id='opening',kind='section_members',view='F',at=5,roles=self.roles)

    def test_only_local_hatch_and_rod_kept(self):
        old=deepcopy(self.item)
        r=inspect_solids(self.item,self.scene)
        self.assertEqual(self.item,old)
        self.assertEqual(r['issues'],['S:local_reveal'])
        self.assertEqual(r['whole'],['S','H'])
        self.assertEqual(r['local'],dict(S=['cross/H']))
        pair,=r['cross_rods']
        self.assertEqual(pair['status'],'matched')
        self.assertEqual((pair['shaft_axis'],pair['cross_axis']),('Z','X'))
        self.assertEqual(pair['bore_mm'],6)
        self.assertEqual(pair['rod_mm'],6)
        first,outer,inner=prepare_window(self.item,self.scene,'S','H')
        self.assertEqual(len(first['regions']),2)
        self.assertIs(outer['S'],self.shaft)
        self.assertIs(inner['H'],self.scene['H'])
        self.assertAlmostEqual(volume(inner['S'])/volume(self.shaft),.5,places=5)
        for side,view in [('left','F'),('right','B')]:
            reveal,_,_=prepare_window(dict(self.item,view=view),self.scene,'S','H',side=side)
            self.assertAlmostEqual(2*reveal['area_mm2'],first['area_mm2'],places=4)
            paths=window_paths(reveal)
            more=window_paths(reveal,overhang=.3)
            self.assertEqual(more['clip'].count('L')-paths['clip'].count('L'),3)
            self.assertEqual(more['patches'],paths['patches'])
            self.assertEqual(more['waves'],paths['waves'])
            self.assertEqual(paths['clip'].count('A'),4)
            self.assertTrue(paths['clip'].endswith('Z'))
            self.assertEqual(paths['waves'].count('M'),2)
            self.assertEqual(len(paths['patches']),2)
            self.assertTrue(all(p.count('A')==2 and p.endswith('Z') for p in paths['patches']))
        with self.assertRaises(ValueError):prepare_window(self.item,self.scene,'S','H',side='top')

    def test_clearance_possible_missing_metal_is_not_a_complete_rod(self):
        r=inspect_solids(self.item,dict(self.scene,H=grip(2.7)))
        self.assertEqual(r['cross_rods'][0]['rod_mm'],5.4)
        for rod in (grip(3.1),grip(3,9,16),bore(grip(),grip(1))):
            m=dict(self.scene,H=rod)
            pair,=inspect_solids(self.item,m)['cross_rods']
            self.assertEqual(pair['status'],'review')
            with self.assertRaises(ValueError):prepare_window(self.item,m,'S','H')

    def test_no_inference_from_axis_or_role_alone(self):
        self.assertNotIn('cross_rods',inspect_solids(self.item,dict(self.scene,S=self.blank)))
        self.roles['H']['role']='piece'
        self.assertNotIn('cross_rods',inspect_solids(self.item,self.scene))
        self.roles['H'].update(role='pin',point=[0,5,17])
        self.assertNotIn('cross_rods',inspect_solids(self.item,self.scene))
        self.roles['H']['point']=[0,5,16]
        self.roles['extra']=self.roles['H']
        scene=dict(self.scene,extra=grip())
        report=inspect_solids(self.item,scene)
        self.assertTrue(all(v['reason']=='multiple_inserts' for v in report['cross_rods']))
        self.assertFalse(report['local'])

    def test_check_blockers_in_front_of_material(self):
        self.roles['cover']=dict(role='solid_rod',point=[16,5,8],direction=[1,0,0])
        other=BRepPrimAPI_MakeBox(gp_Pnt(6,-12,10),4,18,6).Shape()
        scene=dict(self.scene,cover=other)
        with self.assertRaisesRegex(ValueError,'cover'):prepare_window(self.item,scene,'S','H',side='left')
        a,_,_=prepare_window(self.item,scene,'S','H',side='right')
        self.assertEqual(a['side'],'right')

    def test_rotated_section_on_top(self):
        blank=cylinder([3,-22,2],[0,1,0],13,65)
        pin=cylinder([-18,7,2],[1,0,0],4,39)
        item=dict(self.item,view='U',at=2,roles={
            'S':dict(role='screw',point=[3,4,2],direction=[0,-1,0]),
            'H':dict(role='pin',point=[2,7,2],direction=[1,0,0])})
        r=inspect_solids(item,dict(S=bore(blank,pin),H=pin))
        pair,=r['cross_rods']
        self.assertEqual(pair['shaft_axis'],'Y')
        self.assertEqual(pair['station_mm'],7)
        self.assertEqual(pair['status'],'matched')
