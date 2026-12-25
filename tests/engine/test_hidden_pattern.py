"""Geometry of gaps in practice views and actual native centre readback."""
from importlib.util import find_spec
import json
from math import cos,pi,sin,tau
from unittest import TestCase,skipUnless
import xml.etree.ElementTree as xml
from hidden_pattern import _length,_point,plan,style
from turret_sw_centers import verify_cross


def line(x,y,u,v,visible=False):
    return dict(a=(x,y),b=(u,v),visible=visible)


def arc(x,y,r,t=0,w=tau,visible=False):
    return dict(center=(x,y),radius=r,start_rad=t,sweep_rad=w,visible=visible)


class HiddenInk(TestCase):
    def test_stop_visible_continuation_only_on_hidden_side(self):
        edges=[line(0,2,13,2,True),line(13,2,42,2),line(42,1,42,4,True)]
        raw=json.dumps(edges)
        result=plan(edges,1.)
        self.assertEqual(set(result),{1})
        gaps=result[1]['gaps']
        self.assertEqual(gaps[0][0],0.)
        self.assertLess(gaps[-1][1],29.)
        self.assertEqual(json.dumps(edges),raw)
        elem=xml.fromstring('<path'+style(result[1])+'/>')
        self.assertEqual(float(elem.attrib['pathLength']),29.)
        self.assertEqual(float(elem.attrib['stroke-dasharray'].split()[0]),0.)

    def test_tangent_belongs_to_arc_on_both_ends(self):
        e=[line(-23,-9,0,-9),arc(0,0,9,-pi/2,pi),line(0,9,-23,9)]
        a,b,c=plan(e,1.).values()
        self.assertAlmostEqual(a['gaps'][-1][1],23.)
        self.assertEqual(c['gaps'][0][0],0.)
        self.assertGreater(b['gaps'][0][0],0.)
        self.assertLess(b['gaps'][-1][1],9*pi)
        self.assertAlmostEqual(b['length'],pi*9)

    def test_crossing_with_contour_axis_or_hidden_edge_is_on_ink(self):
        traces=[line(0,0,36,0),line(18,-18,18,18),line(9,-3,9,3,True)]
        for scale in (.5,1.,1.7):
            ruled=plan(traces,scale,[((27,-1),(27,1))])
            self.assertEqual(ruled[0]['hits'],[9*scale,18*scale,27*scale])
            self.assertEqual(ruled[1]['hits'],[18*scale])
            for item in ruled.values():
                for t in item['hits']:
                    self.assertFalse(any(a-.1<t<b+.1 for a,b in item['gaps']))

    def test_parallel_pair_staggered_even_with_reverse_direction(self):
        a,b=plan([line(0,0,40,0),line(40,1.2,0,1.2)],1.).values()
        centers=[(x+y)/2 for x,y in a['gaps']]
        self.assertTrue(centers)
        for x,y in b['gaps']:
            self.assertGreater(min(abs(40-(x+y)/2-c)for c in centers),.75)

    def test_circle_rim_crossed_by_axis_at_cardinal_points(self):
        row=plan([arc(0,0,12)],1.,[((0,-13),(0,13)),((-13,0),(13,0))])[0]
        self.assertAlmostEqual(row['length'],tau*12)
        for i in range(5):
            self.assertFalse(any(a<=6*pi*i<=b for a,b in row['gaps']))

    def test_oblique_ellipse_distance_depends_on_parameter(self):
        e=dict(center=(7.,11.),semi_major=19,semi_minor=4.2,
               rotation_rad=.48,start_rad=.51,sweep_rad=4.9,visible=False)
        p=_point(e,1.62)
        q=plan([e,line(*e['center'],*p,True)],2.)[0]
        self.assertTrue(any(abs(x-_length(e,1.11)*2)<1.e-4 for x in q['hits']))
        self.assertGreater(abs(_length(e,1.11)-_length(e)*1.11/4.9),.5)

    @skipUnless(find_spec('OCP'),'requires OCP for conic intersections')
    def test_intersecting_hidden_arcs_only_share_real_trim(self):
        p=plan([arc(0,0,10,0,pi),arc(10,0,10)],1.)
        self.assertAlmostEqual(p[0]['hits'][0],pi*10/3)
        self.assertEqual(len(p[0]['hits']),1)
        self.assertAlmostEqual(p[1]['hits'][0],pi*20/3)
        self.assertEqual(len(p[1]['hits']),1)


class CenterReadback(TestCase):
    def test_extensions_do_not_prove_crossing_at_center(self):
        spec=dict(cross=dict(extend=True,reach=8.,size=2.),members=[dict(p=(33.,49.))])
        def ray(angle,a,b):
            return [v for d in (a,b)for v in (33+d*cos(angle),49+d*sin(angle))]
        axes=[.417+i*pi/2 for i in range(4)]
        arms=[ray(t,3.,8.)for t in axes]
        row=dict(extensions=True,font=True,size=2.,strokes=arms)
        with self.assertRaises(ValueError):verify_cross(row,spec)
        verify_cross(dict(row,strokes=arms+[ray(t,-2.,2.)for t in axes[:2]]),spec)
        verify_cross(dict(row,strokes=arms+[ray(t,0.,2.)for t in axes]),spec)
        for d in (.03,.7):
            with self.assertRaises(ValueError):
                verify_cross(dict(row,strokes=arms+[ray(t,d,2.)for t in axes]),spec)
