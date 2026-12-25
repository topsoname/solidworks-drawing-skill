from unittest import TestCase
from xml.etree import ElementTree as ET

from draw_spring import convention,render


class Convention(TestCase):
    def test_direction_and_both_faces(self):
        job=dict(kind='spring_symbol',profile='EGD',length_mm=42,height_mm=12)
        svg,row=render(job)
        ET.fromstring(svg)
        self.assertFalse(row['issues'])
        points=row['points']
        self.assertEqual(points[:2],[(0.,12.),(0.,0.)])
        self.assertEqual(points[-2:],[(42.,12.),(42.,0.)])
        self.assertTrue(all(x<a and {y,b}=={0.,12.}
                            for (x,y),(a,b) in zip(points[1:-2],points[2:-1])))

    def test_do_not_infer_physical_turns_or_use_for_other_profiles(self):
        j=dict(kind='spring_symbol',profile='EGD',length_mm=20,height_mm=9)
        for patch in (dict(profile='GB'),dict(diagonals=4),dict(wire=1),
                      dict(diagonals=0),dict(diagonals=31),dict(total=5)):
            with self.assertRaises(ValueError):
                render(dict(j,**patch))
        self.assertEqual(len(convention(14,6,7)),10)
