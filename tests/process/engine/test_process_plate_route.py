"""Change only the operation card and the stage solid, never the finished shape."""
from copy import deepcopy
from math import pi
from unittest import TestCase

from process_blank_check import compare_outline, sheet
from process_open_slots import openings
from process_slot_scheme import dimension_scheme
from test_process_open_slots import match
from test_process_plate_chain import datums, model


class PlateRoute(TestCase):
    def setUp(self):
        self.holes = [(18.,24.,4.),(18.,32.,4.),(29.,24.,4.),(29.,32.,4.),(8.,11.,3.)]
        self.source = model(h=5.,digest='b',holes=self.holes)
        self.active = [(18.,24.,4.),(29.,24.,2.),(8.,11.,3.)]
        self.pilot = dict(rough_diameter_mm=2.,max_offset_mm=.25)
        self.actions = self.on(self.source)

    def on(self, part, normal='+Z', point=lambda x,y: (x,y)):
        key = {tuple(v['center'].values()):v['key'] for v in sheet(part,normal)['holes']}
        decisions = ['keep','defer',self.pilot,'defer','keep']
        return {key[point(x,y)]:a for (x,y,_),a in zip(self.holes,decisions)}

    def compare(self, holes, route=None, **kw):
        registration = dict(match(),openings=self.actions if route is None else route)
        return compare_outline(model(holes=holes,**kw),self.source,registration,'+Z')

    def test_preserve_the_source_and_locate_only_real_piercings(self):
        original = deepcopy(self.source)
        stage,report = self.compare(self.active)
        self.assertEqual(report['through_holes'],3)
        self.assertAlmostEqual(report['retained_area_mm2'],11*pi,places=5)
        pilot, = [o for o in report['openings'] if o['method']=='pilot']
        self.assertEqual(pilot['radial_mm'],['0.75','1.25'])
        self.assertEqual(pilot['measured_mm'],2.)
        self.assertEqual({o['stage_key'] for o in report['openings'] if 'stage_key' in o},
                         {h['key'] for h in stage['holes']})
        plan = dimension_scheme(stage,openings(stage),datums())
        self.assertEqual(sorted((q['quantity'],q['value_mm']) for q in plan['controls']
                                if q['role']=='bore'),[(1,2.),(1,3.),(1,4.)])
        self.assertEqual(self.source,original)

    def test_whole_plate_policies_and_unchanged_legacy_contract(self):
        for route,holes in [('defer_all',[]),('keep_all',self.holes)]:
            stage,r = self.compare(holes,route)
            self.assertEqual(r['through_holes'],len(holes))
            self.assertEqual(len(r['openings']),5)
            self.assertEqual([p['key'] for p in stage['holes']],
                             [p['key'] for p in sheet(model(holes=holes),'+Z')['holes']])
        compare_outline(model(holes=self.holes),self.source,match(),'+Z')
        with self.assertRaises(ValueError):
            compare_outline(model(holes=[]),self.source,match(),'+Z')

    def test_cut_too_soon_or_omitted_or_displaced_or_wrong_diameter(self):
        for holes,reason in [(self.active+self.holes[1:2],'提前切除'),(self.active[1:],'缺失'),
                             (self.active+[(5.,18.,2.)],'多出'),
                             (self.active[::2]+[(29.,24.,4.)],'直径不符'),
                             (self.active[::2]+[(29.1,24.,2.)],'定位改变')]:
            with self.subTest(holes=holes), self.assertRaisesRegex(ValueError,reason):
                self.compare(holes)
        with self.assertRaisesRegex(ValueError,'提前切除'):
            self.compare([self.holes[-1]],'defer_all')
        with self.assertRaisesRegex(ValueError,'轮廓'):
            self.compare(self.active,short=4.)

    def test_no_unregistered_decision_or_zero_wall(self):
        for route in [{},'skip',dict(self.actions,other='defer')]:
            with self.assertRaises(ValueError):
                self.compare(self.active,route)
        for deviation in (-.1,1.,1.1):
            self.pilot['max_offset_mm'] = deviation
            with self.assertRaisesRegex(ValueError,'整圈留量'):
                self.compare(self.active)

    def test_pair_by_registered_position_not_index_or_face_number(self):
        # Rotate the stage around Z and express its Z axis along source Y.
        tr = [0,0,-1, 1,0,0, 0,-1,0, 0,.001,0]
        source = model(h=5.,digest='b',holes=self.holes[::-1],transform=lambda p:[p[1],-p[2],-p[0]])
        route = self.on(source,'-Y',lambda x,y:(y,-x))
        reg = dict(match(),openings=route,transform=tr)
        stage,r = compare_outline(model(holes=self.active),source,reg,'+Z')
        self.assertEqual(r['through_holes'],3)
        self.assertEqual(r['to_model_mm'],[1.,1.])
        self.assertEqual(len(stage['holes']),3)
