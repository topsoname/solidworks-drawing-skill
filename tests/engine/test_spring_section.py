import unittest
from math import dist
from xml.etree import ElementTree as ET

from dimension_evidence import check
from spring_section import STANDARD,section
from draw_spring import render


BASE=dict(id='S',kind='spring_section',standard=STANDARD,ends='closed_ground',
          wire=4,outer=34,pitch=10,active=6,support=2.5)


class SpringDrawing(unittest.TestCase):
    def test_diameters_height_and_return(self):
        r=check(BASE)
        self.assertEqual((r['mean'],r['inner'],r['free'],r['total']),(30,26,68,8.5))
        self.assertIsNone(r['hand'])
        self.assertTrue(r['omit'])
        job={k:v for k,v in BASE.items() if k not in ('wire','pitch','active')}
        r=check(dict(job,inner=26,total=8.5,free=68))
        self.assertEqual((r['active'],r['wire'],r['pitch']),(6,4,10))
        self.assertEqual(check(dict(BASE,free=70))['issues'],['inconsistent_free'])
        self.assertEqual(check(dict(BASE,hand_required=True))['issues'],['confirm_winding_hand'])

    def test_left_note_and_drawing_direction_are_separate(self):
        r=check(dict(BASE,hand='left'))
        self.assertEqual((r['depicted'],r['hand_note']),('right','left'))
        self.assertIn('missing_winding_note',check(dict(BASE,hand='left',shown={}))['issues'])
        self.assertIn('check_winding_note',check(dict(BASE,hand='right',shown={'hand_note':'left'}))['issues'])
        self.assertEqual(check(dict(BASE,hand='right',shown={}))['issues'],[])
        self.assertEqual(check(dict(BASE,hand='left',shown=dict(hand_note='left')))['issues'],[])

    def test_geometry_at_both_ends_and_tangency(self):
        for active,omit,count in [(4,False,6),(6,False,8),(6,True,5),(8.5,True,5)]:
            for hand in ('left','right'):
                svg,r=render(dict(BASE,active=active,omit=omit,hand=hand,depicted=hand))
                self.assertFalse(r['issues'])
                self.assertEqual(len(r['pairs']),count)
                self.assertEqual(r['half_ends'][-1][1],10*active+8)
                circles=ET.fromstring(svg).findall('.//{*}circle')
                self.assertEqual(len(circles),2*count*2+2)
                for (p,q),tangents in zip(r['pairs'],r['tangents']):
                    for a,b in tangents:
                        self.assertAlmostEqual(dist(a,p),2)
                        self.assertAlmostEqual(dist(b,q),2)
                        self.assertAlmostEqual(sum((u-v)*(z-u) for u,v,z in zip(a,p,b)),0)
                self.assertIn('Ø34',svg)
                self.assertIn('Ø30',svg)

    def test_unsupported_geometry_keeps_question_open(self):
        for change in [dict(active=3,omit=True),dict(active=4,omit=True),dict(hand_required=True),
                       dict(ends='open'),dict(active=2.5),dict(pitch=3),dict(support=2.0),
                       dict(total=9),dict(shown=dict(free=75)),dict(standard='GB/T 4459.4-1984')]:
            svg,row=render(dict(BASE,**change))
            self.assertTrue(row['issues'])
            self.assertIsNone(svg)
        self.assertEqual(section(dict(BASE,wire=6,outer=42,pitch=12))['free'],84)
