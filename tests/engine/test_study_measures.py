"""Geometric checks use constructed local solids. No CAD document is edited."""
import unittest
from math import pi
from xml.etree import ElementTree as ET
from study_measures import place
from study_views import render


def rectangle():
    return [dict(a=a,b=b,visible=True) for a,b in (
        ((0,0),(54,0)),((54,0),(54,18)),((54,18),(0,18)),((0,18),(0,0)))]


def plan(*items):
    return place(items and list(items),rectangle(),[],[],1,[0,-18,54,0])


class Paper(unittest.TestCase):
    def test_remain_inside_with_external_heads_and_shared_dot(self):
        lines,report,box=plan(dict(id='short',x=[[54,0],[36,0],[31,0],[26,0],[0,0]],side='bottom'))
        self.assertEqual(report[0]['level'],0)
        self.assertEqual([d['value_mm'] for d in report[0]['segments']],[26,5,5,18])
        self.assertTrue(all(d['inside'] for d in report[0]['segments']))
        self.assertEqual(report[0]['segments'][1]['ends'],['dot','dot'])
        self.assertEqual(''.join(lines).count('<circle'),3)
        self.assertGreater(box[3],8)
        _,items,_=plan(dict(id='second',y=[[54,0],[54,5],[54,18]],side='left'))
        self.assertEqual(items[0]['segments'][0]['ends'],['out','dot'])

    def test_shorter_span_near_body(self):
        a=dict(id='long',x=[[0,0],[54,0]],side='bottom')
        b=dict(id='short',x=[[0,0],[20,0]],side='bottom')
        result=plan(a,b)[1]
        self.assertEqual([(r['id'],r['level'])for r in result],[('short',0),('long',1)])
        with self.assertRaises(ValueError):plan(a,dict(a,id='duplicated'))

    def test_invalid_and_unsupported_witnesses(self):
        q=dict(id='u',x=[[0,0],[20,0]])
        for row in [dict(q,value=16),dict(q,y=[[0,0],[0,18]]),dict(q,side='right'),
                    dict(q,x=[[0,0],[14,3]]),dict(q,x=[[0,0],[14,0],[9,0]]),
                    dict(q,x=[{'center':[12,12]},[0,0]])]:
            with self.assertRaises(ValueError):plan(row)

    def test_partial_circle_allows_only_its_actual_arc(self):
        record=dict(center=[0,0],radius=6,start_rad=0,sweep_rad=pi,visible=True)
        def attempt(mark='radius',centers=None,r=6):
            return place([dict(id='s',centers=centers or [[0,0]],mark=mark,radius=r)],
                        [record],[],[],2,[-12,-12,12,0])
        self.assertLess(attempt()[1][0]['tip_mm'][1],0)
        with self.assertRaises(ValueError):attempt('diameter')
        with self.assertRaises(ValueError):attempt(r=5.9)
        with self.assertRaises(ValueError):attempt(centers=[[0,0],[0,0]])


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
except ImportError:
    pass
else:
    def block(second=4):
        part=BRepPrimAPI_MakeBox(62,44,17).Shape()
        for x,d in [(12,4),(50,second)]:
            for r,z in [(3,-1),(6,17-d)]:
                tool=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,22,z),gp_Dir(0,0,1)),r,20)
                part=BRepAlgoAPI_Cut(part,tool.Shape()).Shape()
        return part

    def specification(k):
        points=[[12,22],[50,22]]
        measures=[dict(id='pitch',x=[dict(center=p) for p in points]),
                  dict(id='rim',centers=points,radius=6,mark='counterbore'),
                  dict(id='through',centers=points,radius=3,mark='diameter')]
        return dict(method='first',views=['F','U','L'],scale=k,dimensions=dict(U=measures))

    class Entrances(unittest.TestCase):
        def test_one_group_on_front_lip_not_quoted_wall_length(self):
            part=block()
            for k in (1,2.5):
                ink,r=render(part,specification(k))
                ET.fromstring(ink)
                self.assertIn('2×Φ12↧4',ink)
                self.assertIn('2×Φ6<',ink)
                self.assertEqual(ink.count('↧'),1)
                items={q['id']:q for q in r['views']['U']['dimensions']}
                self.assertEqual(items['pitch']['segments'][0]['value_mm'],38)
                self.assertIsNone(items['rim']['core_depth_mm'])
                self.assertTrue(items['rim']['through'])
                self.assertEqual(r['views']['U']['origin_mm'][0],r['views']['F']['origin_mm'][0])

        def test_wrong_view_or_different_depth_do_not_get_a_shared_label(self):
            request=specification(1)
            with self.assertRaises(ValueError):render(block(6),request)
            request['dimensions']={'D':[dict(id='reverse',mark='counterbore',radius=3,centers=[[12,-22]])]}
            request['views'].append('D')
            with self.assertRaises(ValueError):render(block(),request)
