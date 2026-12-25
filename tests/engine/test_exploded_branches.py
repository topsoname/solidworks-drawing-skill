from copy import deepcopy
from unittest import TestCase,skipUnless
from xml.etree import ElementTree
from exploded_study import render
from exploded_branches import _clip,_routes,_pack,_choose,_distance,_ties
from study_clearance import place,SpaceError
try:
    import numpy
except ImportError:numpy=None
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
except ImportError:BRepPrimAPI_MakeBox=None


def rect(x=0,y=0,w=4,h=4):
    return [(x,y),(x+w,y),(x+w,y+h),(x,y+h)]


def project(point):return point[0],point[1]


def plan():
    return dict(base='plate',scale=1,eye=[1,-1,1],resolution=0,gap_mm=1,
        branches=[dict(parent='plate',part='nut',axis=[1,0,0],at=[[1,2,1]]),
                  dict(parent='nut',part='key',axis=[0,1,0],at=[[2,2,1]])],
        ties=[dict(a='plate',b='key',at=[3,1,2],order='YXZ')])


class FixedSpace(TestCase):
    def test_protect_a_title_without_moving_any_individual_part(self):
        # Centre of a 30 x 20 plate overlaps the reserved corner. Move left.
        p=dict(paper=[70,45],margins=[5]*4,keep_clear=[[45,15,70,45]])
        paper,(x,y)=place([rect(0,0,30,20)],[],p)
        self.assertEqual(paper,(70,45))
        self.assertAlmostEqual(y,12.5)
        self.assertLessEqual(x+30,45-.37)
        self.assertGreater(x,14)
        # A connector can violate the space with every part still clear.
        fixed=dict(p,margins=[20,12.5,20,12.5],keep_clear=[[31,21,39,25]])
        shapes=[rect(0,0,2,20),rect(28,0,2,20)]
        self.assertEqual(place(shapes,[],fixed)[1],(20,12.5))
        with self.assertRaises(SpaceError):
            place(shapes,[dict(a=(0,10),b=(30,10))],fixed)
        with self.assertRaises(ValueError):
            place(shapes,[],dict(keep_clear=[[22,3,25,12]]))

    def test_keep_true_diagonal_clear_without_excluding_its_box(self):
        p=dict(paper=[35,35],margins=[5]*4,keep_clear=[[6,21,12,25]])
        self.assertEqual(place([[(0,0),(25,0),(25,25)]],[],p)[1],(5,5))

    def test_guides_bend_away_from_unrelated_parts(self):
        r=rect(4,-1,2,2)
        r.insert(1,(4.,-1.+1.e-12))
        self.assertAlmostEqual(_clip((0,0),(10,0),r),2)
        self.assertAlmostEqual(_clip((5,0),(10,0),r),1)
        shifts={'fixed':(0,0,0),'part':(10,10,0)}
        hulls={'other':r}
        edge=dict(a='fixed',b='part',at=[0,0,0])
        lines,blocked,issues=_routes(hulls,shifts,_ties(shifts,[edge]),project)
        self.assertEqual(lines[0][1][0]['b'],(0,10))
        self.assertFalse(blocked or issues)
        _,blocked,_=_routes(hulls,shifts,_ties(shifts,[dict(edge,order='XYZ')]),project)
        self.assertAlmostEqual(blocked[0]['possible_cover_mm']['other'],2.)
        with self.assertRaises(ValueError):_ties(shifts,[edge,edge])

    @skipUnless(numpy is not None,'NumPy')
    def test_clear_only_the_current_blockers(self):
        self.assertAlmostEqual(_distance(rect(),[rect(),rect(28)],(1,0),0,2),6.)
        self.assertAlmostEqual(_distance(rect(),[rect(),rect(8)],(1,0),0,2),14.)
        self.assertAlmostEqual(_distance(rect(),[rect(32)],(2,0),8,2),8.)
        with self.assertRaises(ValueError):_distance(rect(),[],(0,0),0,2)

    @skipUnless(numpy is not None,'NumPy')
    def test_automatic_side_shift_clears_paper(self):
        p=plan()
        p.update(paper=[28,25],margins=[2]*4,auto_jogs=True,ties=[])
        p['branches']=p['branches'][:1]
        p['branches'][0].update(min_mm=7,jogs=[[0,21,0]])
        models=dict.fromkeys(('plate','nut'),rect())
        chosen,count=_choose(models,p,'plate',project,1)
        self.assertEqual(count,5)
        self.assertEqual(chosen['offset']['nut'],(7,15.75,0))
        self.assertEqual(p['branches'][0]['jogs'],[[0,21,0]])
        with self.assertRaises(SpaceError):
            _choose(models,dict(p,auto_jogs=False),'plate',project,1)

    @skipUnless(numpy is not None and BRepPrimAPI_MakeBox,'OCP and NumPy')
    def test_multi_axis_moves_and_cli_data_are_stable(self):
        p=plan()
        p.update(layout_options=[{'nut':{'min_mm':30}}])
        orig=deepcopy(p)
        model=BRepPrimAPI_MakeBox(4.,4.,4.).Shape()
        parts=dict.fromkeys(('plate','key','nut'),model)
        svg,out=render(parts,p)
        ElementTree.fromstring(svg)
        self.assertEqual(out['connections'],3)
        self.assertEqual(out['options_checked'],2)
        self.assertEqual(out['movement_mm']['plate'],(0,0,0))
        self.assertGreater(out['movement_mm']['nut'][0],0)
        self.assertGreater(out['movement_mm']['key'][1],0)
        self.assertEqual(out['movement_mm']['key'][0],out['movement_mm']['nut'][0])
        self.assertEqual(orig,p)
        self.assertEqual(out,render(parts,p)[1])
        for detail in [dict(branches=p['branches'][:1]),dict(branches=p['branches']*2),
                       dict(branches=p['branches'][::-1]),dict(shade_only=['nut']),
                       dict(layout_options=[{'key':{'axis':[1,0,0]}}])]:
            with self.subTest(detail=detail),self.assertRaises(ValueError):
                render(parts,dict(p,**detail))
