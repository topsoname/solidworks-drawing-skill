"""Independent limits and the current manufacturing diameter are distinct evidence."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_chain import pair
from process_fitting import fit
from process_route import review
from process_sequence import sequence
from .test_process_coating import model, steps


def bands(h, s, **kw):
    return dict(method='limits', nominal=36, hole=dict(deviations_um=h),
                shaft=dict(deviations_um=s), **kw)


def provenance(zone):
    return dict(reference='dimensioned example, revision 3', zone=zone, over=30, through=36)


class FitTests(TestCase):
    def test_signed_endpoints_tolerances_and_material_limits(self):
        data = bands([2, 17], [-12, 0], reported_gap_mm=[.002, .029])
        original = deepcopy(data)
        q = fit(data)
        self.assertEqual(data, original)
        self.assertEqual(q['kind'], 'clearance')
        self.assertEqual(q['gap_um'], ['2', '29'])
        self.assertEqual(q['hole']['limits_mm'], ['36.002', '36.017'])
        self.assertEqual(q['hole']['maximum_material_mm'], '36.002')
        self.assertEqual(q['shaft']['maximum_material_mm'], '36')
        self.assertEqual(q['shaft']['least_material_mm'], '35.988')
        self.assertEqual(q['shaft']['tolerance_um'], '12')
        self.assertEqual(q['width_mm'], '0.027')
        self.assertEqual(q['status'], 'review_only')
        self.assertFalse(q['released'])
        data['reported_gap_mm'][0] = .02
        self.assertEqual(fit(data)['status'], 'hold')

    def test_the_same_width_does_not_mean_the_same_fit(self):
        expected = [([-32, -12], 'clearance'), ([-3, 17], 'transition'),
                    ([24, 44], 'interference'), ([-20, 0], 'clearance'),
                    ([20, 40], 'interference')]
        for s, kind in expected:
            q = fit(bands([0, 20], s))
            self.assertEqual(q['kind'], kind)
            self.assertEqual(q['width_mm'], '0.04')
        self.assertEqual(fit(bands([0, 0], [0, 0]))['kind'], 'line_to_line')

    def test_adequate_total_tolerance_fails_at_either_end(self):
        for shaft, margin in [([46, 66], 'lower_margin_mm'), ([23, 43], 'upper_margin_mm')]:
            q = fit(bands([0, 20], shaft, target_mm=[-.061, -.008]))
            self.assertEqual(q['width_budget_mm'], '0.013')
            self.assertEqual(q[margin], '-0.005')
            self.assertFalse(q['feasible'])
            self.assertEqual(q['permitted_lower_deviations_um']['shaft'], ['28', '41'])
        q = fit(bands([0, 20], [31, 51], target_mm=[-.05, -.02]))
        self.assertIsNone(q['permitted_lower_deviations_um'])

    def test_table_range_case_and_units_do_not_imply_table_authentication(self):
        data = bands([0, 25], [-25, 0])
        data['hole'].update(limits_mm=[36, 36.025], table=provenance('H7'))
        data['shaft'].update(limits_mm=[35.975, 36], table=provenance('h7'))
        q = fit(data)
        self.assertFalse(q['hole']['table']['table_values_verified'])
        self.assertEqual(q['shaft']['table']['zone'], 'h7')
        for key, spec in [('hole', dict(limits_mm=[36, 36.25])),
                          ('shaft', dict(table=provenance('H7'))),
                          ('shaft', dict(table=dict(provenance('h7'), over=36, through=40))),
                          ('hole', dict(table=dict(provenance('H7'), through=35.999))),
                          ('hole', dict(table=provenance('Hg7'))),
                          ('shaft', dict(deviations_um=[-25, 1], limits_mm=[35.975, 36.001])),
                          ('shaft', dict(table=provenance('g7')))]:
            trial = deepcopy(data)
            trial[key].update(spec)
            with self.subTest(key=key, spec=spec), self.assertRaises(ValueError):
                fit(trial)

    def test_compare_all_corners_and_inverted_offsets(self):
        for h0, s0, dh, ds in product([-13, 0, 17], [-21, 0, 11], [0, 15, 33], [0, 19]):
            hole, shaft = [h0, h0+dh], [s0, s0+ds]
            q = fit(bands(hole, shaft, target_mm=[-.022, .025]))
            gaps = [a-b for a, b in product(hole, shaft)]
            self.assertEqual(q['gap_um'], pair((min(gaps), max(gaps))))
            self.assertEqual(q['feasible'], all(-22 <= x <= 25 for x in gaps))
            for key in ['hole', 'shaft']:
                allowed = q['permitted_lower_deviations_um']
                for position in range(-75, 76):
                    h = [position, position+dh] if key == 'hole' else hole
                    s = [position, position+ds] if key == 'shaft' else shaft
                    expected = all(-22 <= a-b <= 25 for a, b in product(h, s))
                    actual = allowed is not None and int(allowed[key][0]) <= position <= int(allowed[key][1])
                    self.assertEqual(actual, expected)

    def test_coating_and_grinding_bind_the_current_side_and_keep_mate_range(self):
        d = steps()
        for i, op in enumerate(d['operations']):
            name = op['steps'][0]['feature']
            spec = dict(feature=name, nominal=65 if i < 2 else 38,
                        target_mm=[-.08, .01] if i%2 == 0 else [.01, .03])
            if i < 2:
                spec['hole'] = dict(deviations_um=[40, 50])
            else:
                spec['shaft'] = dict(deviations_um=[-50, -40])
            op['diameter_fits'] = dict(support=spec)
        scans = [model(), model(65.1), model(65.025), model(65.025, 37.9), model(65.025, 37.975)]
        r = sequence(d, scans, same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        for i, row in enumerate(r['operations']):
            p = row['diameter_fits']['support']
            self.assertEqual(p['work_role'], 'shaft' if i < 2 else 'hole')
            self.assertEqual(p['model_fit']['gap_um'], ['-60', '-50'] if i%2 == 0 else ['15', '25'])
            self.assertEqual(p['result']['gap_um'], ['-80', '10'] if i%2 == 0 else ['10', '30'])
            self.assertEqual(p['permitted_work_mm'], p['work_limits_mm'])
            self.assertFalse(p['mate_measured'])
        d['operations'][-1]['diameter_fits']['support']['target_mm'][0] = .011
        failed = sequence(d, scans, same_frame=True)
        self.assertEqual(failed['failed'], 'finish_id')
        self.assertEqual(len(failed['operations']), 3)

    def test_single_member_cannot_rescue_an_unacceptable_design_band(self):
        d = steps()
        spec = dict(feature='shaft', nominal=65, hole=dict(limits_mm=[65.04, 65.05]),
                    shaft=dict(limits_mm=[65.019, 65.031]), target_mm=[.01, .03])
        d['operations'][1]['diameter_fits'] = dict(drive=spec)
        self.assertIn('全公差带', review(d)['reason'])
        spec['shaft']['limits_mm'] = [65.02, 65.029]
        self.assertIn('工序直径', review(d)['reason'])
        spec['shaft']['limits_mm'] = [65.02, 65.03]
        q = review(d)['operations'][1]['fixture']['diameter_fits']['drive']
        self.assertEqual(q['declared_fit']['kind'], 'clearance')
        del spec['hole']
        self.assertIn('配对件', review(d)['reason'])
        spec.update(feature='h')
        self.assertIn('本序加工', review(d)['reason'])

    def test_unlabelled_or_malformed_size_data_is_rejected(self):
        for extra in [dict(hole={}), dict(shaft=dict(limits_mm=[-1, 1])),
                      dict(nominal=0), dict(target_mm=[.03, .02]),
                      dict(hole=dict(deviations_um=[-36000, 0])), dict(units='inch')]:
            with self.assertRaises(ValueError):
                fit(dict(bands([0, 10], [-10, 0]), **extra))

    def test_inverted_reported_gap_is_preserved_for_investigation(self):
        r = fit(bands([0, 20], [-15, -4], reported_gap_mm=[.04, .035]))
        self.assertEqual(r['reported_gap_mm'], ['0.04', '0.035'])
        self.assertEqual(r['gap_mm'], ['0.004', '0.035'])
        self.assertEqual(r['status'], 'hold')
        self.assertIn('大于最大值', r['reason'])
