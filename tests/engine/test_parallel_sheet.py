"""Step indicators in the parent, with one connected section below."""
import unittest
from importlib.util import find_spec
from xml.etree import ElementTree
from section_sheet import _at_stations
from study_views import render


class Inventory(unittest.TestCase):
    def test_vertical_and_reversed_strips(self):
        from projection_frame import AXES
        view=next(k for k,(x,y,n) in AXES.items() if y<0 or x<0)
        x,y,n=AXES[view]
        i=int(x>0)
        j=abs((x,y)[i])-1
        d=abs(n)-1
        box=[-10]*3+[10]*3
        zone=[dict(at=4,band=[i,-7,1])]
        c=[0]*3
        c[d]=4
        correct=dict(kind='cylinder',axis=j,box=box,center=c)
        wrong=dict(correct,center=[0]*3)
        ball=dict(kind='sphere',center=c,box=box)
        result=list(_at_stations([correct,wrong,ball],zone,view))
        self.assertEqual([q['kind'] for q in result],['cylinder','sphere'])
        for row in result:
            self.assertEqual([row['box'][j],row['box'][j+3]],[-1,7])
        self.assertEqual(correct['box'],[-10]*3+[10]*3)


@unittest.skipUnless(find_spec('OCP'),'optional geometry package')
class Drawing(unittest.TestCase):
    def setUp(self):
        from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        self.body=BRepPrimAPI_MakeBox(gp_Pnt(-42,-24,0),gp_Pnt(42,24,18)).Shape()
        for x,y,r in ((-26,8,6),(0,-5,4),(26,8,5),(31,-5,3)):
            cyl=gp_Ax2(gp_Pnt(x,y,-2),gp_Dir(0,0,1))
            self.body=BRepAlgoAPI_Cut(self.body,BRepPrimAPI_MakeCylinder(cyl,r,22.).Shape()).Shape()
        path=[[-46,8],[-14,8],[-14,-5],[13,-5],[13,8],[47,8]]
        self.spec=dict(id='Q',kind='offset',view='F',parent='U',cut_path=path,arrows=[[0,1]]*2)

    def sheet(self,spec,**kwargs):
        return render(self.body,dict(method='first',views=['F','U'],sections=[spec],**kwargs))

    def test_multiple_stations_backtracking_and_no_false_jog_seams(self):
        for steps in (self.spec['cut_path'],self.spec['cut_path'][::-1]):
            svg,r=self.sheet(dict(self.spec,cut_path=steps),scale=.7)
            ElementTree.fromstring(svg)
            j,k=svg.split('id="cut-Q"')
            self.assertEqual(j.count('class="cut-jog"'),4)
            self.assertNotIn('cut-jog',k)
            self.assertIn('class="axis"',k)
            item,=r['sections']
            self.assertEqual([z['at'] for z in item['stations']],[8,-5,8])
            self.assertNotIn('at',item)
            self.assertAlmostEqual(item['area_mm2'],18*(84-2*(6+4+5)))
            self.assertEqual(item['trace']['parent'],'U')
            self.assertEqual(len(item['trace']['arms']),2)
            self.assertEqual(len(item['trace']['path']),6)

    def test_bad_path_wrong_arrows_review_and_no_centres(self):
        path=self.spec['cut_path']
        for bad in [dict(arrows=[[0,-1]]*2),dict(cut_path=[path[0],[-26,8],[-26,-5],*path[3:]]),
                    dict(at=5),dict(arrows=None)]:
            with self.assertRaises(ValueError):self.sheet(dict(self.spec,**bad))
        svg,_=self.sheet(self.spec,centers=False)
        self.assertNotIn('class="axis"',svg.split('id="cut-Q"')[1])
