from math import cos, pi, radians, sin
from unittest import TestCase
from xml.etree import ElementTree as ET
from dimension_evidence import check
from draw_motion import render
from thread_locus import Ridge, _pieces


class HelicalProjection(TestCase):
    def setUp(self):
        self.q=dict(kind='thread_locus',id='study',start='top',hand='RH',turns=1.5,
                    lead_mm=72,shaft_mm=28,outside_mm=56,base_mm=18,crest_mm=14,
                    ends=['radial','plane'])

    def test_actual_plane_clips_each_edge_at_its_own_parameter(self):
        q=self.q
        h=-28*cos(radians(20))
        r=check(dict(q,length_mm=126,compare=[dict(edge='crest_out',at_deg=560,
                     x_mm=126,height_mm=h,right_mm=28*sin(radians(20)))]))
        self.assertFalse(r['issues'])
        self.assertAlmostEqual(r['right_span_mm'][0],h)
        for name,last in (('root_in',630),('crest_out',560),('root_out',540)):
            self.assertAlmostEqual(r['edge_ranges_deg'][name][1],last)
            self.assertAlmostEqual(r['end_points'][name][1][0],126)
        self.assertEqual(len(r['stations']),19)
        self.assertAlmostEqual(r['travel_mm'],108)
        self.assertEqual(r['length_mm'],126)
        svg=render(q)
        ET.fromstring(svg)
        self.assertIn('126.00000,26.31139',svg)

    def test_unknown_or_disagreeing_trim_has_no_automatic_ink(self):
        q=dict(self.q,ends=['radial',None])
        self.assertEqual(check(q)['issues'],['identify_termination_right'])
        with self.assertRaises(ValueError):
            render(q)
        q['end_spans_mm']=[None,[-26.311,14]]
        self.assertEqual(check(q)['ends'],['radial','plane'])
        ET.fromstring(render(q))
        q['end_spans_mm']=[None,[-14,14]]
        self.assertEqual(check(q)['ends'],['radial','radial'])
        self.assertEqual(check(dict(q,ends=['plane','plane']))['issues'],['end_span_conflict_right'])

    def test_root_occlusion_and_reversed_camera_side(self):
        a=Ridge(self.q)
        b=Ridge(dict(self.q,hand='LH'))
        c=Ridge(dict(self.q,start='bottom'))
        for edge,(x,r) in a.corners.items():
            for theta in (12,67,129,216,287):
                p=a.point(radians(theta),x,r)
                s=b.point(radians(theta),x,r)
                self.assertEqual(p[:2],s[:2])
                self.assertAlmostEqual(p[2],-s[2])
                self.assertEqual(b.visible(*s),c.visible(s[0],-s[1],s[2]))
        self.assertTrue(a.station(pi/4)['edges']['root_in']['visible'])
        self.assertFalse(b.station(pi/4)['edges']['root_in']['visible'])
        self.assertFalse(a.station(pi/4)['edges']['root_out']['visible'])
        self.assertTrue(a.station(3*pi/4)['edges']['root_out']['visible'])

    def test_unequal_axial_cuts_and_square_section(self):
        # Include cases crossing an extra half-turn near a clipping plane.
        for b,c in ((16.,16.),(17.,5.),(60.,44.)):
            for start in ('bottom','top'):
                g=Ridge(dict(self.q,turns=2,base_mm=b,crest_mm=c,start=start,ends=['plane','plane']))
                paths=list(g.paths())
                self.assertEqual(any(k=='flank_envelope' for k,*_ in paths),b!=c)
                for key,fn,knots,step in paths:
                    for line in _pieces(fn,knots,step,g.visible):
                        self.assertTrue(all(-1.e-7<=x<=g.length+1.e-7 and abs(z)<=g.R+1.e-7
                                            for x,z in line))

    def test_reject_wrong_family_and_misleading_comparisons(self):
        for patch in (dict(turns=1.33),dict(crest_mm=19),dict(divisions=11),
                      dict(ends=['plane','auto']),dict(lead_mm=18),dict(starts=2),
                      dict(compare=[dict(edge='root_out',at_deg=545,x_mm=100)])):
            with self.assertRaises(ValueError):
                check(dict(self.q,**patch))
        self.assertIn('overall_length_includes_base_width',check(dict(self.q,length_mm=108))['issues'])
        self.assertTrue(check(dict(self.q,compare=[dict(edge='crest_in',at_deg=90,x_mm=20)]))['issues'])
        with self.assertRaises(ValueError):
            render(dict(self.q,compare=[]))
