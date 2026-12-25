import unittest
from xml.etree import ElementTree as ET
from study_views import render
from section_planes import half_from_path
try:
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
except ImportError:gp_Pnt=None


def blank():
    return BRepPrimAPI_MakeBox(gp_Pnt(-10,-13,-9),28,30,28).Shape()


def bored(x=4):
    recess=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,2,21),gp_Dir(0,0,-1)),3,18).Shape()
    return BRepAlgoAPI_Cut(blank(),recess).Shape()


def spec(**kwargs):
    return dict(dict(id='P',kind='half',view='F',parent='U',at=2,side='right',divider=4),**kwargs)


def job(*rows,**kw):
    return dict(dict(views=['F','U','L'],method='first',sections=list(rows)),**kw)


@unittest.skipUnless(gp_Pnt,'optional OCP')
class HalfSheet(unittest.TestCase):
    def test_right_and_left_sections_in_place(self):
        for m in ('first','third'):
            for side in ('left','right'):
                svg,info=render(bored(),job(spec(side=side),method=m))
                ET.fromstring(svg)
                self.assertEqual(svg.count('id="F"'),1)
                self.assertNotIn('id="cut-P"',svg)
                self.assertEqual(svg.count('<polygon '),2)
                self.assertIn('P—P',svg)
                f,l,u=(info['views'][k]['origin_mm'] for k in 'FLU')
                self.assertEqual(f[0],u[0])
                self.assertEqual(f[1],l[1])
                self.assertEqual(m=='first',f[0]<l[0])
                self.assertEqual(info['views']['F']['hidden'],0)
                row,=info['sections']
                self.assertEqual(f,row['origin_mm'])
                self.assertAlmostEqual(row['area_mm2'],14*28-3*16)
                tr=row['trace']
                a,b=tr['arms']
                r=half_from_path('F','U',[a['at'],tr['corner'],b['at']],[a['arrow'],b['arrow']])
                self.assertEqual(r,dict(side=side,divider=4,at=2))

    def test_horizontal_divider_retained_with_centers_off(self):
        svg,info=render(bored(),job(spec(view='U',parent='L',side='bottom',at=8,
                                divider=2),centers=False))
        self.assertEqual(info['views']['U']['axes'],1)
        self.assertEqual(svg.count('class="axis"'),1)

    def test_half_is_parent_and_has_own_indicators(self):
        svg,info=render(bored(),job(
            spec(),dict(id='A',view='L',kind='full',parent='F',at=4),
            spec(id='B',view='U',parent='L',side='top',divider=2,at=1)))
        self.assertEqual(svg.count('<polygon '),6)
        self.assertIn('id="cut-A"',svg)
        self.assertEqual([r['id'] for r in info['sections']],list('PAB'))
        w,h=info['size_mm']
        for row in info['sections']:
            x,y=row['origin_mm']
            a,b,c,d=row['bounds']
            self.assertTrue(0<a+x<c+x<w and 0<b+y<d+y<h)

    def test_do_not_guess_from_the_outline(self):
        with self.assertRaisesRegex(ValueError,'镜像'):render(bored(5),job(spec()))
        with self.assertRaisesRegex(ValueError,'中心'):render(bored(),job(spec(divider=4.25)))
        for q in (job(spec(),spec(id='A')),job(spec(),views=['F']),
                  job(spec(),views=['U','F'],breakouts={'F':{}}),job(spec(view='B'))):
            with self.assertRaises(ValueError):render(bored(),q)

    def test_many_tiny_projected_spline_fragments(self):
        def shaft(p,n,r,h):
            return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p),gp_Dir(*n)),r,h).Shape()
        part=shaft((0,0,0),(0,0,1),17,44)
        for z,r in [(0,6),(23.5,8.5)]:
            part=BRepAlgoAPI_Cut(part,shaft((0,-20,z),(0,1,0),r,40)).Shape()
        svg,info=render(part,job(spec(view='U',parent='L',side='bottom',at=23.5,divider=0),
                                 views=['F','U','L'],hidden=False))
        self.assertIn('section-hatch-P',svg)
        self.assertGreater(info['views']['U']['visible'],2)
