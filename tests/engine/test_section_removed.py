"""Removed sections must respect the local window of a hole or slot."""
import unittest
from math import hypot
from section_planes import sections
from study_views import render
from xml.etree import ElementTree as ET
try:
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
except ImportError:
    gp_Pnt=None


def cylinder(p,d,r,h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p),gp_Dir(*d)),r,h).Shape()


def box(a,b):return BRepPrimAPI_MakeBox(gp_Pnt(*a),gp_Pnt(*b)).Shape()


def main(r=12.):return cylinder((-16,0,0),(1,0,0),r,34)


def cut(m,*tools):
    for t in tools:m=BRepAlgoAPI_Cut(m,t).Shape()
    return m


def slot(flat=True):
    tools=[box((-20,-3,-16),(5,3,16))]
    if flat:tools.append(box((-20,-16,-16),(9,-7,16)))
    return cut(main(),*tools)


def crossing(recess):
    tools=[cylinder((0,-16,0),(0,1,0),2.5,33),cylinder((0,0,0),(0,0,1),2.5,15)]
    if recess:tools.append(box((-5,-14,-2.5),(6,4,2.5)))
    return cut(main(),*tools)


@unittest.skipUnless(gp_Pnt,'optional geometry package')
class LocalCuts(unittest.TestCase):
    def inspect(self,m,v='L',at=0,kind='removed',**extras):
        row,=sections(m,v,[dict(kind=kind,id='A',parent='F',at=at,**extras)])
        return row

    def test_only_join_over_slot(self):
        m=slot()
        row=self.inspect(m)
        self.assertEqual(row['status'],'planned')
        self.assertEqual(len(row['regions']),2)
        self.assertEqual(row['local_projection'][0]['mode'],'split_opening')
        def arc(row):
            return sum(e['sweep_deg'] for e in row['linework']['beyond'] if 'radius'in e)
        self.assertAlmostEqual(arc(row),57.9100487,places=4)
        full=self.inspect(m,kind='full',linework={})
        self.assertGreater(arc(full),arc(row)+90)
        self.assertAlmostEqual(full['area_mm2'],row['area_mm2'])
        rev=self.inspect(m,v='R',at=1)
        self.assertEqual(rev['status'],'review')
        self.assertIn('分离',rev['linework']['reason'])

    def test_slot_floor_changes_the_projected_intersection(self):
        for recess in (True,False):
            m=crossing(recess)
            row=self.inspect(m)
            self.assertEqual(len(row['linework']['axial_openings']),2)
            lines=[s for s in row['linework']['beyond']if 'a' in s]
            tilts=[e for e in lines if min(abs(x-y)for x,y in zip(e['a'],e['b']))>1.e-4]
            if recess:
                self.assertFalse(tilts)
                self.assertTrue(any(all(abs(p[0]+4)<1.e-5 for p in e.values())for e in lines))
            else:
                self.assertEqual(len(tilts),2)
                self.assertTrue(all(min(hypot(*p)for p in e.values())<1.e-5 for e in tilts))
            result=self.inspect(m,linework=dict(drawn=[dict(id='bad',a=[-10,8],b=[9,8])],complete=True))
            self.assertEqual(result['status'],'review')
            self.assertTrue(result['linework']['missing_beyond'])
            again=self.inspect(m,linework=result['linework']['revised'])
            self.assertEqual(again['status'],'agrees')

    def test_four_milled_quarters_do_not_restore_the_stock(self):
        m=cut(main(),*(box((-6,y,z),(5,y+11,z+11))
                        for z in (-14,3) for y in (-14,3)))
        row=self.inspect(m)
        self.assertEqual(len(row['regions']),1)
        self.assertEqual(row['local_projection'],[])
        self.assertEqual(row['linework']['beyond'],[])
        self.assertGreater(len(self.inspect(m,kind='full',linework={})['linework']['beyond']),0)

    def test_sheet_has_real_arrow_views_and_unrepeated_names(self):
        spec=dict(id='J',parent='F',kind='removed',at=1,view='L')
        job=dict(method='first',views=['F','U'],scale=2.,
                 sections=[spec,dict(spec,id='H',at=2.,kind='full')])
        svg,info=render(slot(),job)
        ET.fromstring(svg)
        self.assertIn('J—J',svg)
        self.assertEqual(svg.count('<polygon '),4)
        self.assertIn('section-hatch-H',svg)
        self.assertGreater(info['sections'][1]['beyond'],info['sections'][0]['beyond'])
        for row in info['sections']:
            x,y=row['origin_mm']
            a,b,c,d=row['bounds']
            w,h=info['size_mm']
            self.assertTrue(0<x+a<x+c<w and 0<y+b<y+d<h)
        with self.assertRaises(ValueError):render(slot(),dict(job,sections=[spec,spec]))
        with self.assertRaises(ValueError):render(slot(),dict(job,sections=[dict(spec,view='F')]))
