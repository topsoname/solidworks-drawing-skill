import unittest
from xml.etree import ElementTree
from itertools import product
from assembly_quarter import section, render
from study_union import volume
from cad_tone import raster
from exploded_study import _combine
try:
    import numpy as np
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
    from OCP.TopAbs import TopAbs_SOLID
    from section_planes import _objects
except ImportError:np=None


def block(x=-5,y=-5,z=-5,d=10):
    return BRepPrimAPI_MakeBox(gp_Pnt(x,y,z),d,d,d).Shape()


def sheet():
    return dict(eye=[1,-1,1],scale=1,axis='Z',pivot=[0,0,0],
                parts={'case':'housing','pin':dict(role='pin',direction=[0,0,1],
                        point=[0,-9,0])},resolution=5)


@unittest.skipUnless(np is not None,'OCP and numpy')
class Quarter(unittest.TestCase):
    def setUp(self):
        self.block=block()
        self.rod=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0,-9,-6),gp_Dir(0,0,1)),1.,15.).Shape()
        self.bodies={'case':self.block,'pin':self.rod}

    def test_keep_on_axis(self):
        plan=sheet()
        q,masks,r=section(self.bodies,plan)
        self.assertAlmostEqual(volume(q['case']),750)
        self.assertIs(q['pin'],self.rod)
        self.assertEqual(r['pin']['mode'],'uncut')
        self.assertEqual(len(masks),1)
        self.assertEqual(len(masks[0][0]),2)
        svg,r=render(self.bodies,plan)
        self.assertEqual(r['section_faces'],2)
        self.assertEqual(len(list(ElementTree.fromstring(svg).iter('{http://www.w3.org/2000/svg}image'))),1)
        self.assertAlmostEqual(volume(self.block),1000)

    def test_quadrant_and_fixed_instances(self):
        for axis in 'XYZ':
            for eye in product((-1,1),repeat=3):
                p=dict(sheet(),axis=axis,eye=eye,preserve=['pin'])
                q,_,r=section(self.bodies,p)
                self.assertAlmostEqual(volume(q['case']),750)
                self.assertEqual(r['pin']['mode'],'preserve')
                self.assertEqual(set(r['case']['planes']),set('XYZ')-{axis})
        q,_,r=section(self.bodies,dict(sheet(),pivot=[-2,1,0]))
        self.assertAlmostEqual(volume(q['case']),580)
        self.assertNotIn('pin',q)
        self.assertEqual(r['pin']['mode'],'removed')

    def test_eccentric_or_local(self):
        for role in [dict(role='unknown'),dict(role='rib'),dict(role='pin',direction=[0,0,1],
                     point=[.1,-9,0]),dict(role='solid_shaft',point=[0,-9,0],
                     direction=[0,0,1],reveal=['bore'])]:
            p=sheet()
            p['parts']['pin']=role
            with self.subTest(role=role),self.assertRaisesRegex(ValueError,'pin'):section(self.bodies,p)
        with self.assertRaises(ValueError):section(self.bodies,dict(sheet(),preserve=['case']))

    def test_original_shoulder_coplanar_with_cut_is_not_hatched(self):
        removal=block(0,-5,-5,3)
        trimmed=next(_objects(BRepAlgoAPI_Cut(self.block,removal).Shape(),TopAbs_SOLID))
        q,masks,r=section(dict(self.bodies,case=trimmed),sheet())
        self.assertAlmostEqual(volume(q['case']),750)
        self.assertEqual(len(masks[0][0]),2)

    def test_hatch_is_hidden_by_uncut_parts(self):
        q,masks,_=section(self.bodies,sheet())
        # Place a full plate in front of every cut surface. The image
        # must not depend on whether the hidden faces were hatched.
        def picture(x):
            group=_combine(q,dict.fromkeys(q,(0,0,0)))
            return raster(group,(1,-1,1),(1,1,0),(15,15),1.,(30,30),5,sections=x)
        self.assertFalse(np.array_equal(picture([]),picture(masks)))
        q['cover']=block(-20,-40,7,60)
        self.assertTrue(np.array_equal(picture([]),picture(masks)))
        with self.assertRaises(ValueError):picture(masks+masks)
