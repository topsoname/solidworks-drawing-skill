from unittest import TestCase
from xml.etree import ElementTree as ET
from math import cos, hypot, isclose, pi, radians, sin

from dimension_evidence import check
import draw_motion


def example(**kwargs):
    base=dict(id='helix',kind='flight',shaft_mm=20.,outside_mm=40.,
              lead_mm=60.,turns=1.25,hand='LH',start_deg=0.)
    return dict(base,**kwargs)


class Flight(TestCase):
    def test_given_leading_radius_symbols_keep_roles_in_both_views(self):
        t=example(labels=dict(center='C',root='B',tip='A'),start_deg=90.)
        doc=ET.fromstring(draw_motion.render(t))
        marks={k:[float(p.get('y')) for p in doc.iter() if p.text==k]for k in 'ABC'}
        self.assertEqual([len(marks[k])for k in 'ABC'],[2,2,1])
        self.assertLess(max(marks['A']),min(marks['B']))
        self.assertLess(max(marks['B']),min(marks['C']))
        self.assertNotIn('<text',draw_motion.render(example(labels={})))
        for labels in (dict(center='A',tip='A'),dict(pitch='B'),dict(root=''),dict(tip=[])):
            with self.assertRaises(ValueError):check(example(labels=labels))

    def test_clip_both_sides_and_avoid_false_spokes(self):
        row=check(example(divisions=7))
        self.assertFalse(row['issues'])
        self.assertEqual(len(row['stations']),10)
        self.assertEqual(row['length_mm'],75.)
        self.assertAlmostEqual(row['tip_length_mm'],hypot(40*pi,60)*1.25)
        self.assertEqual(row['ranges_deg']['tip'],[[0.,150.],[210.,450.]])
        self.assertEqual(row['ranges_deg']['root'],[[0.,90.],[270.,450.]])
        self.assertTrue(isclose(row['ranges_deg']['top'][0][1],30.))
        s=draw_motion.render(example())
        root=ET.fromstring(s)
        # The 90 degree generator is a division only. No thick radial
        # edge at x=20+12+15, between the crest and the shaft.
        for p in root.findall('.//{*}path'):
            if float(p.get('stroke-width'))>.4:
                self.assertNotIn('M47.00000,-10.00000L47.00000,-20.00000',p.get('d'))
        self.assertIn('>Q</text>',s)
        self.assertIn('>P</text>',s)

    def test_rotated_partial_turn_and_reverse(self):
        t=example(hand='RH',start_deg=60.)
        del t['turns']
        t['length_mm']=25.
        result=check(t)
        self.assertAlmostEqual(result['turns'],5/12)
        self.assertAlmostEqual(result['stations'][-1]['left_deg'],270.)
        self.assertAlmostEqual(result['stations'][-1]['tip_mm'],-20.)
        self.assertAlmostEqual(result['stations'][-1]['root_mm'],-10.)
        ET.fromstring(draw_motion.render(t))

    def test_all_visibility_intervals_cover_the_right_ordinate(self):
        for hand,sign in (('LH',1),('RH',-1)):
            t=example(hand=hand,shaft_mm=14.,start_deg=71.,turns=2.125)
            r=check(t)['ranges_deg']
            for i in range(201):
                angle=2.125*360*(i+.243)/201
                y=radians(71.+sign*angle)
                near=cos(y)>0.
                z=sin(y)*20.
                truth=dict(root=near,tip=near or abs(z)>7.,top=not(near and z>7.),
                           bottom=not(near and z< -7.))
                for k,pairs in r.items():
                    self.assertEqual(sum(a<=angle<=b for a,b in pairs),int(truth[k]))

    def test_preserve_independent_answer_and_refuse_conflict(self):
        t=example(compare=[dict(at_deg=90.,tip_mm=-20.,x_mm=15.,left_deg=450.)])
        r=check(t)
        self.assertEqual(r['issues'],['90:conflict_tip_mm'])
        self.assertEqual(r['ranges_deg'],check(example())['ranges_deg'])
        for t in (t,example(length_mm=74.),example(start_deg=None),
                  example(hand='left'),example(starts=2),example(shaft_mm=40.)):
            with self.assertRaises(ValueError):draw_motion.render(t)

    def test_non_grid_change_and_harmonic_divisions(self):
        m=dict(kind='cam',id='odd',phases=[[75.,8.,'linear'],[105.,14.,'harmonic'],
                [90.,0.,'dwell'],[90.,-22.,'parabolic']])
        root=ET.fromstring(draw_motion.render(m))
        self.assertIn('75°',[p.text for p in root.findall('.//{*}text')])
        rays=[p for p in root.findall('.//{*}path') if p.get('d').startswith('M124.00000,-15.00000L')]
        self.assertEqual(len(rays),8)
