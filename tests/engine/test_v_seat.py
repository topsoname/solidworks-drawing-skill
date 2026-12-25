import unittest
from math import sqrt,pi
from dimension_evidence import check
from v_seat import inspect_solids

try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Dir,gp_Pnt,gp_Ax2,gp_Vec
    from OCP.TopAbs import TopAbs_SOLID
    from section_planes import _objects
except ImportError:BRepPrimAPI_MakeBox=None


def row(**opt):
    r=dict(id='test',kind='v_seat',angle_deg=90,opening_mm=24,rim_mm=18,diameter_mm=20)
    r.update(opt)
    return r


class SymmetricSeat(unittest.TestCase):
    def test_vertex_and_floor_are_different(self):
        r=check(row(relief_mm=6,floor_mm=3,angle_deg=120))
        a=r['expected']
        self.assertTrue(r['nominal_consistent'])
        self.assertAlmostEqual(a['half_contact_width'],5.)
        self.assertAlmostEqual(a['axis'],18+8/sqrt(3))
        self.assertAlmostEqual(a['vertex'],18-12/sqrt(3))
        self.assertAlmostEqual(a['floor_gap'],a['axis']-13)
        self.assertAlmostEqual(a['touch_height'],a['axis']-5*sqrt(3))

    def test_incompatible_position_is_preserved_in_review(self):
        import review_plan
        a=row(stop_mm=29,compare={'top':29})
        r=check(a)
        self.assertIn('stop_overlap',r['issues'])
        self.assertIn('reference_conflict',r['issues'])
        self.assertAlmostEqual(r['expected']['stop_gap'],13-10*sqrt(2))
        self.assertAlmostEqual(r['contact_diameter_mm'],46/(1+sqrt(2)))
        self.assertEqual(a['diameter_mm'],20)
        self.assertAlmostEqual(check(row(stop_mm=29,diameter_mm=r['contact_diameter_mm']))
                               ['expected']['stop_gap'],0.)
        audit=review_plan.review({'evidence_checks':[a]})
        self.assertEqual(audit['ai_review']['by_route'],{'evidence':1})
        self.assertIn('stop_clearance',check(row(stop_mm=35))['issues'])

    def test_top_axis_and_bottom_variations_are_distinct(self):
        a=row(diameter_limits_mm=[19.88,20.04])
        del a['diameter_mm']
        r=check(a)
        spread=r['variation_mm']
        self.assertAlmostEqual(spread['axis'],.08*sqrt(2))
        self.assertAlmostEqual(spread['bottom'],.08*(sqrt(2)-1))
        self.assertAlmostEqual(spread['top'],.08*(sqrt(2)+1))
        self.assertAlmostEqual(r['ranges_mm']['bottom'][0],6+9.94*(sqrt(2)-1))

    def test_contact_must_be_on_a_finite_flank(self):
        r=check(row(relief_mm=12,floor_mm=11))
        self.assertIn('floor_not_clear',r['issues'])
        self.assertIn('at_or_inside_relief',check(row(relief_mm=15))['issues'])
        self.assertIn('at_or_beyond_rim',check(row(diameter_mm=24*sqrt(2)))['issues'])
        for changes in [dict(relief_mm=24),dict(floor_mm=4),dict(diameter_mm=-1),
                        dict(angle_deg=180),dict(compare={'imagined':1}),
                        dict(diameter_limits_mm=[19.9,20]),dict(rim_mm=True)]:
            with self.subTest(changes=changes),self.assertRaises(ValueError):check(row(**changes))


def block():
    p=BRepBuilderAPI_MakePolygon()
    for y,z in [(-16,0),(-16,18),(-12,18),(-2,8),(-2,5),(2,5),(2,8),(12,18),(16,18),(16,0)]:
        p.Add(gp_Pnt(0,y,z))
    p.Close()
    return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(p.Wire()).Face(),gp_Vec(38,0,0)).Shape()


def bar(rad=10):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(-4,3,50),gp_Dir(1,0,0)),rad,38).Shape()


def cut(body,tool):
    result,=_objects(BRepAlgoAPI_Cut(body,tool).Shape(),TopAbs_SOLID)
    return result


def check_body(v=None,p=None,other=None,**changes):
    spec=dict(id='fixture',kind='v_seat',axis=[1,0,0],up=[0,0,1],
              block='vee',stock='bar')
    spec.update(changes)
    parts=dict(vee=v if v is not None else block(),bar=p if p is not None else bar())
    if other:parts.update(other)
    return inspect_solids(spec,parts)


@unittest.skipUnless(BRepPrimAPI_MakeBox,'OCP')
class ActualFlanks(unittest.TestCase):
    def test_translation_length_and_external_interference(self):
        q=check_body()
        self.assertTrue(q['trial_available'])
        self.assertAlmostEqual(q['translation_mm'][1],-3)
        self.assertAlmostEqual(q['translation_mm'][2],10*sqrt(2)-44)
        self.assertAlmostEqual(q['angle_deg'],90)
        support=q['line_support']
        self.assertEqual(support['rank'],4)
        self.assertTrue(support['required_met'])
        self.assertEqual(support['free_count'],2)
        more=[dict(id='turn',rotation=[1,0,0]),dict(id='end',normal=[1,0,0],points=[[1,0,0]])]
        result=check(dict(kind='fixture_constraints',id='extra',locators=support['locators'],
                          required=support['required']+more))
        self.assertEqual([t['id'] for t in result['uncontrolled']],['turn','end'])
        for item in q['contacts']:self.assertAlmostEqual(item['length_mm'],34)
        jaw=BRepPrimAPI_MakeBox(gp_Pnt(6,-8,29),15,16,5).Shape()
        r=check_body(other={'jaw':jaw})
        self.assertIn('solid_overlap:jaw',r['issues'])
        self.assertGreater(r['trial_overlap_mm3']['jaw'],0)
        self.assertFalse(r['trial_available'])
        self.assertNotIn('line_support',r)

    def test_one_side_interrupted_by_a_slot(self):
        v=cut(block(),BRepPrimAPI_MakeBox(gp_Pnt(5,4,9),7,6,14).Shape())
        r=check_body(v,axis=[-2,0,0])
        self.assertTrue(r['trial_available'])
        self.assertAlmostEqual(r['contacts'][0]['length_mm'],27.)
        self.assertEqual(len(r['contacts'][0]['spans_mm']),2)
        self.assertEqual(r['line_support']['rank'],4)
        for p,(a,b) in zip(r['line_support']['locators'][0]['points'],r['contacts'][0]['spans_mm']):
            self.assertTrue(a<-p[0]<b)
        self.assertAlmostEqual(r['contacts'][1]['length_mm'],34.)

    def test_missing_cylinder_strip_and_false_infinite_intersection(self):
        flat=cut(bar(),BRepPrimAPI_MakeBox(gp_Pnt(-5,8,33),42,10,35).Shape())
        for changes in [dict(p=flat),dict(p=bar(19)),dict(p=bar(1)),dict(diameter_mm=16),
                        dict(angle_deg=100),dict(origin=[0,0,0]),dict(transverse_mm=7)]:
            with self.subTest(changes=changes):
                r=check_body(**changes)
                self.assertEqual(r['issues'],['no_two_flank_contact'])
                self.assertFalse(r['trial_available'])
        with self.assertRaises(ValueError):check_body(up=[1,0,0])
