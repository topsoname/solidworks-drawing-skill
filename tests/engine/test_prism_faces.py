from unittest import TestCase,skipUnless
from math import cos,sin,pi,sqrt
from prism_faces import facets,measures
from step_sight import review,export
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism,BRepPrimAPI_MakeBox
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Vec
except ImportError:BRepPrimAPI_MakePrism=None


def prism(n,angle,axis='Z'):
    path=BRepBuilderAPI_MakePolygon()
    for i in range(n):
        t=i*2*pi/n+angle*pi/180.
        u,v=12*cos(t),12*sin(t)
        path.Add(gp_Pnt(3+u,5+v,0) if axis=='Z' else gp_Pnt(0,3+u,5+v))
    path.Close()
    face=BRepBuilderAPI_MakeFace(path.Wire()).Face()
    return BRepPrimAPI_MakePrism(face,gp_Vec(0,0,10) if axis=='Z' else gp_Vec(10,0,0)).Shape()


def request(**fields):
    return {**dict(id='faces',from_view='U',at=5,sides=6,profile='outer',count=3,symmetric=True),**fields}


class RegularPolygon(TestCase):
    def test_preserve_dimension_basis(self):
        d=measures(6,dict(side=9))
        self.assertAlmostEqual(d['across_flats'],9*sqrt(3))
        self.assertAlmostEqual(d['across_corners'],18)
        self.assertAlmostEqual(measures(4,dict(across_flats=14))['side'],14)
        for size in [dict(side=-1),dict(across=17),dict(side=4,across_corners=8),{}]:
            with self.assertRaises(ValueError):measures(6,size)


@skipUnless(BRepPrimAPI_MakePrism,'optional geometry kernel')
class Prism(TestCase):
    def test_size_alone_never_requests_rotation(self):
        s=prism(6,0)
        rec=review(s,{'F':dict(scan=False,facets=[request(given=dict(across_flats=21))])})
        row,=rec['F']['facets']
        self.assertEqual(row['status'],'disagrees')
        self.assertFalse(row['size_matches'])
        self.assertNotIn('profile_turn_deg',row)
        self.assertAlmostEqual(row['dimension_deviation_mm'],12*sqrt(3)-21)
        task,=export(rec,True)['projection_review']['tasks']
        self.assertIn('对角宽',task['reason'])
        good,=facets(s,'F',[request(given=dict(side=12))])
        self.assertEqual(good['status'],'agrees')

    def test_hex_three_bands_read_from_the_model(self):
        s=prism(6,0)
        item,=facets(s,'F',[request(center=[3,5])])
        self.assertEqual(item['status'],'agrees')
        self.assertEqual(item['transverse_axis'],'x')
        for x,t in zip(item['projected_widths_mm'],[6,12,6]):self.assertAlmostEqual(x,t)
        self.assertAlmostEqual(item['across_flats_mm'],12*sqrt(3))
        other,=facets(s,'R',[request()])
        self.assertEqual(other['projected_count'],2)
        self.assertAlmostEqual(abs(other['profile_turn_deg']),30.)

    def test_check_again_after_rotation_into_assembly(self):
        a=prism(6,12,'X')
        rec=review(a,{'F':dict(scan=False,facets=[request(from_view='R')])})
        row,=rec['F']['facets']
        self.assertEqual(row['projected_count'],3)
        self.assertFalse(row['symmetric_projection'])
        self.assertEqual(row['status'],'disagrees')
        result=export(rec,True)
        self.assertIn('可见面数',result['projection_review']['tasks'][0]['reason'])
        d=row['profile_turn_deg']
        self.assertAlmostEqual(d,18.)
        b=prism(6,12+d,'X')
        fixed,=facets(b,'F',[request(from_view='R')])
        self.assertEqual(fixed['status'],'agrees')
        self.assertEqual(fixed['transverse_axis'],'y')
        self.assertEqual(facets(b,'B',[request(from_view='L')])[0]['status'],'agrees')

    def test_outer_square_and_inner_socket(self):
        block=BRepPrimAPI_MakeBox(gp_Pnt(-15,-15,1),gp_Pnt(21,21,9)).Shape()
        shape=BRepAlgoAPI_Cut(block,prism(6,30)).Shape()
        both=facets(shape,'F',[request(sides=4,count=1),request(id='inner',profile='socket',count=2)])
        self.assertTrue(all(q['status']=='agrees' for q in both))
        self.assertAlmostEqual(both[0]['projected_widths_mm'][0],36)
        self.assertAlmostEqual(both[1]['projected_widths_mm'][0],6*sqrt(3))
        rotated,=facets(prism(4,0),'F',[request(sides=4,count=2)])
        self.assertEqual(rotated['status'],'agrees')

    def test_no_extrapolation_through_a_corner_or_missing_profile(self):
        m=prism(6,0)
        for bad in [request(center=[5,3]),request(at=12),request(profile='socket')]:
            self.assertEqual(facets(m,'F',[bad])[0]['status'],'unresolved')
        for bad in [request(from_view='B'),request(at=False),request(sides=4),
                    request(count=1),request(symmetric=3)]:
            with self.assertRaises(ValueError):facets(m,'F',[bad])
