"""Cross-check a planned operation against scans, before invoking a native worker."""
from unittest import TestCase

from process_stage import stage
from process_route import review
from .test_process_compare import report, plane, bore, keyway
from .test_process_route import op, drill, route


def plate(*walls):
    sides = []
    for x in (-32, 32):
        sides.append(plane([1, 0, 0], [x, -24, 0, x, 24, 10], 480))
    for y in (-24, 24):
        sides.append(plane([0, 1, 0], [-32, y, 0, 32, y, 10], 640))
    return report(*sides, *walls)


def plan():
    data = route(op('A', drill()), op('B', drill('p', [14, 0])))
    data['stock']['top']['size'] = [9.98, 10.02]
    data['planes'] = dict(top='+Z', base='-Z', tab='+X', side='-X')
    return data


def sleeve():
    stock = dict(top={'kind': 'plane'}, base={'kind': 'plane'},
                 shaft=dict(kind='shaft', diameter=[39.9, 40.1], axis='Z', xy=[0, 0]),
                 h=dict(kind='hole', entry='top', diameter=[15.98, 16.02], xy=[0, 0], end='through'))
    slot = dict(method='keyseat', feature='K', bore='h', direction='+Y',
                width=[3.9, 4.1], across_bore=[18.98, 19.02])
    enlarge = dict(method='bore', feature='h', entry='top', max_offset=.01, diameter=[16.3, 16.5])
    ops = [dict(id=k, locate=['base', 'shaft'], clamp=['top'], inspect_from=['h'], steps=[step])
           for k, step in [('slot', slot), ('finish', enlarge)]]
    return dict(planes=dict(top='+Z', base='-Z'), stock=stock, units='mm', operations=ops)


class StageTests(TestCase):
    def test_incidental_cylindrical_opening_never_proves_tool_entry(self):
        r = stage(plan(), 'A', plate(), plate(bore(4.87)), same_frame=True)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['outgoing']['h']['entry_evidence'], 'route_only')
        self.assertNotIn('p', r['outgoing'])
        self.assertFalse(r['released'])

    def test_identical_plan_and_model_mismatch_at_an_earlier_stage(self):
        wrong = [plate(bore(4.88), bore(4.88, x=14)), plate(bore(5.1)), plate(bore(4.9, x=1)),
                 plate(bore(4.9, end=9)), plate(bore(4.88), plane([1, 0, 0], [0, 0, 0, 0, 1, 1], 1))]
        for part in wrong:
            r = stage(plan(), 'A', plate(), part, same_frame=True)
            self.assertEqual(r['status'], 'hold')
            self.assertNotIn('control', r)

    def test_missing_operation_or_unregistered_coordinates(self):
        for name, same in (('other', True), ('A', False)):
            r = stage(plan(), name, plate(), plate(bore(4.87)), same_frame=same)
            self.assertEqual(r['status'], 'hold')
        d = plan()
        del d['planes']
        self.assertEqual(stage(d, 'A', plate(), plate(bore(4.87)), same_frame=True)['status'], 'hold')

    def test_geometry_uses_measured_group_centers(self):
        d = plan()
        d['operations'][1]['steps'] = [drill('p', [14, 0]), drill('q', [-14, 0])]
        d['operations'][1]['groups'] = [dict(members=['p', 'q'], axis='h', tolerance=.001)]
        old = plate(bore(4.87))
        new = plate(bore(4.87), bore(4.87, x=14.0001), bore(4.87, x=-14.0001))
        r = stage(d, 'B', old, new, same_frame=True)
        self.assertAlmostEqual(r['groups'][0]['circle']['diameter'], 28.0002)

    def test_entry_does_not_depend_on_cylindrical_face_orientation(self):
        d = plan()
        d['operations'][0]['steps'][0]['entry'] = 'base'
        d['operations'][0]['locate'] = ['top', 'side']
        r = stage(d, 'A', plate(), plate(bore(4.87)), same_frame=True)
        self.assertEqual(r['view_from'], {'h': '-Z'})
        self.assertEqual(r['outgoing']['h']['entry_evidence'], 'route_only')

    def test_entry_evidence_must_point_into_the_part(self):
        record = dict(entry=[0, 0, 10], axis=[0, 0, -1], diameter=9.74, bore_through=True, kind='plain')
        after = dict(plate(bore(4.87)), holes=[record])
        got = stage(plan(), 'A', plate(), after, same_frame=True)
        self.assertEqual(got['outgoing']['h']['entry_evidence'], 'record')
        for change in (dict(axis=[0, 0, 1]), dict(entry=[0, 0, 0]), dict(bore_through=False),
                       dict(diameter=9.9), dict(kind='tap')):
            bad = dict(after, holes=[dict(record, **change)])
            self.assertEqual(stage(plan(), 'A', plate(), bad, same_frame=True)['status'], 'hold')

    def test_keyway_remains_after_enlargement(self):
        outer = dict(bore(20.), rev=False)
        a, b, c = report(outer, bore()), report(outer, *keyway()), report(outer, *keyway(8.2))
        slot = stage(sleeve(), 'slot', a, b, same_frame=True)
        result = stage(sleeve(), 'finish', b, c, same_frame=True)
        self.assertEqual(slot['status'], 'review_only')
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['control'], {'h': ['bore']})
        self.assertEqual(result['outgoing']['K']['across_bore'], 19.2)
        self.assertIn('K', result['context_only'])
        bad = report(outer, *keyway(8.2, base=12.2))
        self.assertEqual(stage(sleeve(), 'finish', b, bad, same_frame=True)['status'], 'hold')

    def test_inverted_hub_floor_or_wall_blocks_both_cut_and_following_finish(self):
        outer = dict(bore(20.), rev=False)
        for i in (1, 2, 3):
            for op, radius, blank in [('slot', 8, [bore()]), ('finish', 8.2, keyway())]:
                rows = keyway(radius)
                rows[i]['props'] = [-v for v in rows[i]['props']]
                result = stage(sleeve(), op, report(outer, *blank), report(outer, *rows),
                               same_frame=True)
                with self.subTest(face=i, op=op):
                    self.assertEqual(result['status'], 'hold')

    def test_tolerance_does_not_authorize_an_unplanned_slot_recut(self):
        outer = dict(bore(20.), rev=False)
        old = report(outer, *keyway())
        for changed in [keyway(8.2, base=11.01), keyway(8.2, w=4.05)]:
            r = stage(sleeve(), 'finish', old, report(outer, *changed), same_frame=True)
            self.assertEqual(r['status'], 'hold')
            self.assertIn('槽底', r['reason'])

    def test_outer_diameter_finish_changes_only_the_radial_envelope(self):
        d = sleeve()
        d['operations'] = [dict(id='turn', locate=['base', 'h'], clamp=['top'], inspect_from=['h'],
                                steps=[dict(method='turn', feature='shaft',
                                            diameter=[38.9, 39.1], max_offset=.02)])]

        def blank(radius, wrong=False):
            scan = report(dict(bore(radius), rev=False), bore())
            if not wrong:
                for face in scan['faces'][:2]:
                    box = face['code'][2]
                    box[:2] = [-radius, -radius]
                    box[3:5] = [radius, radius]
            return scan

        r = stage(d, 'turn', blank(20), blank(19.5), same_frame=True)
        self.assertEqual(r['status'], 'review_only')
        self.assertEqual(r['changes'][0]['radial_stock'], ['0.38', '0.62'])
        for before, after in [(blank(20), blank(19.5, True)), (blank(20, True), blank(19.5, True))]:
            self.assertEqual(stage(d, 'turn', before, after, same_frame=True)['status'], 'hold')

    def test_no_double_charge_of_intermediate_bore_tolerance(self):
        d = sleeve()
        finish = d['operations'][-1]
        finish['steps'].append(dict(finish['steps'][0], diameter=[16.8, 16.9]))
        row = review(d)['operations'][-1]
        self.assertEqual(row['outgoing']['K']['across_bore'], ['19.35', '19.5'])
