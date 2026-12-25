import json
import unittest

from dimension_evidence import check
from hole_evidence import parse
import review_plan


def run(text,measure,**etc):
    return check(dict(id='slot-Z',kind='hole_callout',measure=measure,callout=text,**etc))


class HoleEvidence(unittest.TestCase):
    def test_layers_do_not_supply_each_others_depth(self):
        s='3-M10×1-6H-LH<HOLE-DEPTH>8\n<MOD-DIAM>9贯穿\n<HOLE-SPOT><MOD-DIAM>18<HOLE-DEPTH>2.5'
        a=run(s,'thread',compare='M10×1-LH')
        self.assertFalse(a['issues'])
        self.assertEqual(a['read'],dict(count=3,thread='M10x1-LH',thread_grade='6H',
             thread_depth=8,pilot_diameter=9,pilot_through=True,spot_diameter=18,spot_depth=2.5))
        self.assertEqual(run(s,'pilot_depth')['issues'],['missing_quantity'])
        self.assertEqual(run(s,'thread_through')['issues'],['missing_quantity'])
        self.assertEqual(run('2-M6攻通','thread_through')['expected'],True)
        self.assertEqual(run('Ø5↧8 通孔','pilot_through')['issues'],['pilot_through_with_depth'])
        self.assertEqual(run('M5↧3攻通','thread_depth')['issues'],['thread_through_with_depth'])
        self.assertEqual(run('M12','count')['issues'],['missing_quantity'])

    def test_one_hole_identity_and_unscaled_nominal(self):
        shaky=[dict(origin='scale',feature='slot-Z',values=dict(spot_depth=9.3)),
               dict(origin='convention',feature='slot-Z',values=dict(spot_depth=10)),
               dict(origin='print',feature='adjacent',callout='Ø30 x 9 spotface')]
        a=run("Ø25 x 6 S'FACE",'spot_depth',sources=shaky,compare=6)
        self.assertFalse(a['issues'])
        self.assertEqual(a['expected'],6)
        self.assertEqual([x.get('ignored') for x in a['readings']],
                         [None,'non_nominal','non_nominal','different_feature'])
        a=run('6 x Ø25 spot faces','spot_depth',sources=shaky)
        self.assertNotIn('expected',a)
        shaky.extend([dict(origin='model',feature='slot-Z',values=dict(spot_depth=7)),
                      dict(origin='native',feature='slot-Z',callout='⌴⌀25深6')])
        a=run("Ø25 x 6 S’FACE",'spot_depth',sources=shaky,compare=6)
        self.assertEqual(a['issues'],['source_conflict'])
        self.assertNotIn('expected',a)
        self.assertIn('spot_depth',a['conflicts'])

    def test_callout_is_not_a_schematic_thread_width(self):
        r=run('M14','thread',compare=1.4)
        self.assertEqual(r['issues'],['quantity_type_mismatch'])
        self.assertEqual(r['expected'],'M14')
        self.assertEqual(run('4×Rc1/4','thread',compare='G1/4')['issues'],['reference_conflict'])
        self.assertEqual(run('3-1/4 NPT','thread')['expected'],'1/4 NPT')
        self.assertEqual(run('G1/2↧12','thread_depth')['issues'],['missing_quantity'])
        self.assertEqual(run('M10×1.5','thread',compare='M10')['issues'],['reference_conflict'])
        self.assertEqual(parse('9 HOLES\nDRILL Ø4.2'),dict(count=9,pilot_diameter=4.2))

    def test_countersink_is_not_a_spotface(self):
        s='2 HOLES CSK 4 at 82°'
        self.assertIn('ambiguous_callout',run(s,'sink_depth')['issues'])
        self.assertEqual(run(s,'sink_depth',compare=4,axial_at=True)['expected'],4)
        self.assertEqual(run(s,'sink_diameter',axial_at=True)['issues'],['missing_quantity'])
        for t in ['CSK Ø14 AT 100°','⌵Φ14×100°','<HOLE-SINK><MOD-DIAM>14×100<MOD-DEG>']:
            self.assertEqual(parse(t),dict(sink_diameter=14,sink_angle=100))
        self.assertEqual(parse('CSK ↧1.2 AT 118°'),dict(sink_depth=1.2,sink_angle=118))
        self.assertEqual(run('5-Ø6通⌴Ø5深1','spot_depth')['issues'],['invalid_spot_diameter'])

    def test_recompute_only_if_true_intersection(self):
        s='⌀9贯穿\n⌵⌀16×90°'
        self.assertIn('missing_quantity',run(s,'sink_depth')['issues'])
        ans=run(s,'sink_depth',straight_intersection=True,compare=3.5)
        self.assertFalse(ans['issues'])
        self.assertNotIn('sink_depth',ans['read'])
        self.assertAlmostEqual(ans['derived']['sink_depth'],3.5)
        self.assertAlmostEqual(run('Ø6 CSK ↧2.5 AT 90°','sink_diameter',straight_intersection=True)['expected'],11)
        src=[dict(origin='model',feature='slot-Z',values=dict(sink_depth=3))]
        self.assertIn('sink_geometry_conflict',run(s,'sink_depth',sources=src,straight_intersection=True)['issues'])
        self.assertAlmostEqual(run('Ø4⌵Ø10','sink_angle',sources=src,straight_intersection=True)['expected'],90)
        self.assertAlmostEqual(run('⌵Ø10×90°','pilot_diameter',sources=src,straight_intersection=True)['expected'],4)
        self.assertIn('invalid_sink_geometry',run('⌵Ø4×90°','pilot_diameter',sources=src,straight_intersection=True)['issues'])

    def test_unconfirmed_reading_remains_open(self):
        for txt in ['Φ12×4','Ø12 Ø14','M8×45','Ø10深3.5±0.2','Ø10 ±0.2','2-Φ15⌵Φ18×180°',
                    'CSK 4×90°','M6↧6.8×4', 'M16-LH-2','3 HOLES','M8<HOLE-DEPTH>9.2X']:
            with self.subTest(text=txt):self.assertIn('ambiguous_callout',run(txt,'count',axial_at=True)['issues'])
        with self.assertRaises(ValueError):run('Ø8','pilot_depth',primarily=True)
        with self.assertRaises(ValueError):run('Ø8','pilot_depth',straight_intersection='no')
        with self.assertRaises(ValueError):run('Ø8','pilot_depth',sources=[dict(origin='key',feature='a',callout='Ø8')])

    def test_routes_only_doubts(self):
        data=review_plan.example()
        data['evidence_checks']=[dict(kind='hole_callout',id='ax',measure='thread',callout='M18',compare=1.8),
                                 dict(kind='hole_callout',id='et',measure='pilot_diameter',callout='Ø7通')]
        report=review_plan.review(data)
        self.assertEqual(report['ai_review']['by_route'],{'evidence':1})
        self.assertEqual(report['ai_review']['tasks'][0]['evidence']['id'],'ax')
        self.assertFalse(report['manufacturing_approved'])
        json.dumps(report,allow_nan=False)
