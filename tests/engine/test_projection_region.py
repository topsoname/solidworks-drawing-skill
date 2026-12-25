"""Material differences in a bounded region, including equal-volume pieces."""
from importlib.util import find_spec
from unittest import TestCase,skipUnless
from xml.etree import ElementTree
from copy import deepcopy
import json

from projection_region import _compare,select


def screen(w,h):
    a,b,c,d=(0,0),(w,0),(w,h),(0,h)
    return dict(visible=[(a,b),(b,c),(c,d),(d,a),(a,c),(b,d)],hidden=[])


def request():
    return dict(given=dict(F=screen(26,14),U=screen(26,18)),method='first',output=['L'],
                local_variants=dict(direction='L',count=3,
                  areas={'F':[(0,0),(26,0),(26,14),(0,14)]}))


class RegionInput(TestCase):
    def test_no_grade_or_hidden_answer_parameters(self):
        q=request()
        for change in (dict(direction='F'),dict(count=1),dict(count=True),dict(areas={}),
                       dict(areas={'F':[(0,0),(0,0),(1,0)]}),dict(correct='D')):
            with self.assertRaises(ValueError):
                select(dict(q['local_variants'],**change),q['given'],[],.001)


@skipUnless(find_spec('OCP'),'requires cadquery-ocp')
class Region(TestCase):
    def test_equal_partial_volumes_need_a_spatial_comparison(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.gp import gp_Pnt
        def part(x):
            return [BRepPrimAPI_MakeBox(gp_Pnt(x,0,0),6,3,4).Shape()],72.
        self.assertEqual(_compare(part(2),part(2),.001),0.)
        self.assertAlmostEqual(_compare(part(0),part(2),.001),48.)
        self.assertAlmostEqual(_compare(part(0),part(9),.001),144.)

    def test_consistent_drawings_require_both_local_change_and_distinct_projection(self):
        from recover_views import solve
        q=request()
        saved=deepcopy(q)
        out,svg=solve(q,orthographic=True)
        self.assertEqual(q,saved)
        self.assertEqual(out['state'],'ambiguous')
        local=out['local_variants']
        self.assertEqual(local['state'],'witnessed')
        self.assertEqual(len(local['selected']),3)
        for item in local['pairs']:
            if set(item['pair'])<=set(local['selected']):
                self.assertTrue(item['distinct_projection'])
                self.assertGreater(item['material_difference_mm3'],0.)
        self.assertIn('class="difference"',svg)
        self.assertGreater(min(local['contrast']['distinct_visible_mm']),0)
        self.assertEqual(len(local['contrast']['distinct_visible_mm']),3)
        json.dumps(out,allow_nan=False)
        doc=ElementTree.fromstring(svg)
        ids=[el.get('id')for el in doc.iter() if el.get('id')]
        self.assertEqual(len(ids),len(set(ids)))

    def test_contradictory_registered_areas(self):
        q=request()
        req=q['local_variants']
        req['areas']={'F':[(0,0),(5,0),(5,4)],'U':[(7,0),(9,0),(9,7)]}
        with self.assertRaises(ValueError):select(req,q['given'],[],.001)

    def test_do_not_fill_an_empty_zone_with_alternatives_outside_it(self):
        from recover_views import solve
        q=request()
        q['local_variants']['areas']={'F':[(50,1),(52,1),(52,3),(50,3)]}
        out,svg=solve(q,orthographic=True)
        self.assertIsNone(svg)
        self.assertEqual(out['local_variants']['selected'],[])
        self.assertEqual(out['local_variants']['state'],'review')
