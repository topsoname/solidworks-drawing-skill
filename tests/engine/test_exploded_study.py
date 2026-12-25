import base64
import unittest
from xml.etree import ElementTree

from exploded_study import _separate, render
from cad_tone import raster
try:
    import numpy as np
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from OCP.BRep import BRep_Builder
    from OCP.TopoDS import TopoDS_Compound
    from axial_verify import _bbox
except ImportError:np=None


def solid(z=0):
    return BRepPrimAPI_MakeBox(gp_Pnt(-4,-4,z),8,8,8).Shape()


def sheet():
    return dict(eye=[1,-1,1],scale=1,axis=[1,0,0],base='mid',gap_mm=3,
                layers=['left',['mid','up'],'right'],
                lift={'up':[0,0,1]},resolution=2,
                links=[dict(id='axial',a='left',b='mid',at=[0,0,0]),
                       dict(id='outer',a='mid',b='right',at=[0,0,0]),
                       dict(id='pin',a='mid',b='up',at=[0,0,8],over=True),
                       dict(id='through',a='left',b='right',at=[0,0,18])])


@unittest.skipUnless(np is not None,'OCP and numpy')
class ExplodedStudy(unittest.TestCase):
    def test_support_separation_in_paper_space(self):
        a=[(1,0),(6,0),(6,2),(1,2)]
        b=[(3,0),(4,0),(4,4),(3,4)]
        self.assertAlmostEqual(_separate(a,b,(2,0),2),2.5)
        self.assertEqual(_separate(a,[(x,y+5) for x,y in b],(2,0),2),0)
        self.assertEqual(_separate(a,b,(-1,0),1),4)
        with self.assertRaises(ValueError):_separate(a,b,(0,0),2)

    def test_registered_parts_and_crossing_bypass(self):
        cube=solid()
        models=dict.fromkeys(('left','mid','right','up'),cube)
        bounds=_bbox(cube)
        svg,r=render(models,sheet())
        doc=ElementTree.fromstring(svg)
        self.assertEqual(r['issues'],[])
        self.assertEqual(r['movement_mm']['mid'],(0,0,0))
        self.assertLess(r['movement_mm']['left'][0],-8)
        self.assertGreater(r['movement_mm']['right'][0],8)
        self.assertGreater(r['lift_mm']['up'][2],21)
        self.assertEqual(_bbox(cube),bounds)
        uri=next(el for el in doc.iter() if el.tag.endswith('image')).get('href')
        self.assertTrue(base64.b64decode(uri.split(',')[1]).startswith(b'\x89PNG'))
        lines,again=render(models,dict(sheet(),resolution=0))
        self.assertEqual(again['movement_mm'],r['movement_mm'])
        self.assertNotIn('<image',lines)
        self.assertEqual(again['connections'],4)

    def test_invalid_links_and_projection(self):
        models=dict.fromkeys(('left','mid','right','up'),solid())
        for key,val in [('paper',[20,20]),('links',sheet()['links'][:2]),
                        ('axis',[1,-1,1]),('scale',0),('base','typo'),
                        ('layers',['left','mid','right','up','up'])]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                render(models,dict(sheet(),**{key:val}))
        plan=sheet()
        plan['links'][0]['to']=[8,.25,0]
        with self.assertRaisesRegex(ValueError,'轴线'):render(models,plan)

    def test_grayscale_contains_only_model_and_is_order_independent(self):
        a,b=solid(0),solid(11)
        def image(shapes):
            comp=TopoDS_Compound()
            maker=BRep_Builder()
            maker.MakeCompound(comp)
            for s in shapes:maker.Add(comp,s)
            return raster(comp,[1,0,4],[0,1,0],[15,15],1.,(30,30),4)
        im=image([a,b])
        self.assertEqual(im.shape,(120,120))
        self.assertEqual(im[0,0],255)
        self.assertLess(im[60,60],255)
        self.assertTrue(np.array_equal(im,image([b,a])))
        with self.assertRaises(ValueError):raster(a,[1,1,1],[0,1,0],[5,5],1,(30,30))
        with self.assertRaises(ValueError):raster(a,[0,0,1],[0,1,0],[0,0],1,(800,900),100)
