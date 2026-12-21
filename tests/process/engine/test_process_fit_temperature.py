"""Separately check reference and free operating diameters."""
from copy import deepcopy
from fractions import Fraction
from itertools import product
from unittest import TestCase

from process_chain import pair
from process_diameter_fit import plan, readback
from process_fitting import fit
from process_route import review
from process_sequence import sequence
from .test_process_coating import model, steps


def uniform(h=12, s=12, temperatures=(0, 120), target=None):
    data = dict(model='free_linear', basis='两件均匀、自由变形的算例', reference_c=20,
                temperature_c=temperatures, hole=dict(alpha_um_per_m_k=h), shaft=dict(alpha_um_per_m_k=s))
    if target is not None:
        data['target_mm'] = target
    return data


def separate(h, s, ht, st, target=None):
    data = uniform(h, s, target=target)
    del data['temperature_c']
    data['hole']['temperature_c'] = ht
    data['shaft']['temperature_c'] = st
    return data


def case(data, hole=(40, 40), shaft=('39.98', '39.98'), **kw):
    return dict(method='limits', nominal=40, hole=dict(limits_mm=hole), shaft=dict(limits_mm=shaft),
                thermal=data, **kw)


class TemperatureTests(TestCase):
    def test_shared_temperature_cannot_pair_cold_hole_with_hot_shaft(self):
        target = ['0.019', '0.021']
        spec = case(uniform(target=target))
        old = deepcopy(spec)
        q = fit(spec)
        self.assertEqual(spec, old)
        self.assertEqual(q['status'], 'review_only')
        self.assertEqual(q['gap_um'], ['20', '20'])
        self.assertEqual(q['thermal']['gap_um'], ['19.9952', '20.024'])
        self.assertEqual(q['thermal']['temperatures'], 'shared')
        for end in ['minimum', 'maximum']:
            pt = q['thermal'][end]
            self.assertEqual(pt['hole_c'], pt['shaft_c'])
        independent = separate(12, 12, [0, 120], [0, 120], target)
        q = fit(case(independent))
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['thermal']['kind'], 'transition')
        self.assertEqual(q['thermal']['gap_um'], ['-37.576', '77.5952'])
        self.assertEqual(q['thermal']['minimum']['shaft_c'], '120')
        self.assertIn('指定温度', q['reason'])

    def test_prevent_rounding_away_small_overrun(self):
        data = separate(10, 20, [80, 80], [100, 100], ['-0.03', '0.04'])
        q = fit(case(data, ['40.010', '40.02'], ['39.94', '39.95']))
        self.assertEqual(q['gap_um'], ['60', '80'])
        heat = q['thermal']
        self.assertEqual(heat['gap_um'], ['20.086', '40.108'])
        self.assertEqual(heat['upper_margin_mm'], '-0.000108')
        self.assertFalse(q['feasible'])
        self.assertEqual(heat['permitted_reference_diameter']['shaft']['whole_micron_limits_mm'][0], '39.941')
        self.assertFalse(heat['released'])
        self.assertFalse(q['released'])

    def test_scaling_each_actual_diameter_and_preserving_reference_failure(self):
        spec = case(separate(10, 20, [120, 120], [20, 20], ['.019', '.022']),
                    ['40.001', '40.002'], ['40.021', '40.022'], target_mm=[0, '.05'])
        q = fit(spec)
        self.assertFalse(q['feasible'])
        self.assertEqual(q['kind'], 'interference')
        self.assertEqual(q['thermal']['kind'], 'clearance')
        self.assertEqual(q['thermal']['gap_um'], ['19.001', '21.002'])
        self.assertTrue(q['thermal']['feasible'])
        self.assertIn('超出', q['reason'])

    def test_reference_and_working_evidence_are_distinct(self):
        spec = case(uniform(temperatures=[20, 20]))
        spec['hole'] = dict(deviations_um=[0, 12], table=dict(
            reference='GB/T 1800.2-2020', zone='H7', over=30, through=50))
        q = fit(spec)
        self.assertEqual(q['status'], 'hold')
        self.assertEqual(q['thermal']['gap_um'], q['gap_um'])
        self.assertFalse(q['thermal']['target_checked'])
        self.assertEqual(q['hole']['table']['check'], 'conflict')
        self.assertNotIn('permitted_reference_diameter', q['thermal'])

    def test_envelope_and_inverse_against_explicit_member_combinations(self):
        hole = ['39.995', '40.004']
        shaft = ['39.973', '39.981']
        target = ['-.009', '.057']
        for shared, ah, ax in product((True, False), (-3, 0, 16), (0, 13, 22)):
            temps = [-20, 30, 80]
            tpairs = list(zip(temps, temps) if shared else product(temps, temps))
            factors = [(1+Fraction(ah*(a-20), 1000000), 1+Fraction(ax*(b-20), 1000000))
                       for a, b in tpairs]
            data = (uniform(ah, ax, [-20, 80], target) if shared else
                    separate(ah, ax, [-20, 80], [-20, 80], target))
            q = fit(case(data, hole, shaft))['thermal']
            answers = [Fraction(h)*u - Fraction(s)*v
                       for h, s, (u, v) in product(hole, shaft, factors)]
            self.assertEqual(q['gap_mm'], pair((min(answers), max(answers))))
            for edge, want in (('minimum', min(answers)), ('maximum', max(answers))):
                point = q[edge]
                self.assertEqual(Fraction(point['hole_mm'])-Fraction(point['shaft_mm']), want)
                self.assertIn((int(point['hole_c']), int(point['shaft_c'])), tpairs)
            a, b = map(Fraction, target)
            for role in ['hole', 'shaft']:
                ok = q['permitted_reference_diameter'][role]
                for i in range(39940, 40051, 3):
                    value = Fraction(i, 1000)
                    h, s = ([value], shaft) if role == 'hole' else (hole, [value])
                    direct = all(a <= Fraction(x)*u - Fraction(y)*v <= b
                                 for x, y, (u, v) in product(h, s, factors))
                    test = ok is not None and Fraction(ok['min_mm']) <= value <= Fraction(ok['max_mm'])
                    self.assertEqual(direct, test)

    def test_inverse_grid_is_inward_and_does_not_change_status(self):
        spec = case(uniform(0, 0, target=['0.0192', '0.0194']), shaft=['39.9807', '39.9807'])
        q = fit(spec)
        self.assertEqual(q['status'], 'review_only')
        allowed = q['thermal']['permitted_reference_diameter']
        self.assertEqual(allowed['hole']['whole_micron_limits_mm'], ['40', '40'])
        self.assertIsNone(allowed['shaft']['whole_micron_limits_mm'])
        self.assertEqual(allowed['shaft']['min_mm'], '39.9806')
        self.assertEqual(allowed['shaft']['max_mm'], '39.9808')
        allowed = fit(case(uniform(0, 0, target=[-100, -80])))['thermal']['permitted_reference_diameter']
        self.assertIsNone(allowed['hole'])
        allowed = fit(case(uniform(0, 0, target=[-100, 100])))['thermal']['permitted_reference_diameter']
        self.assertIsNone(allowed['hole']['min_mm'])
        self.assertEqual(allowed['hole']['whole_micron_limits_mm'][0], '0.001')

    def test_bound_to_coating_grinding_and_readback(self):
        data = steps()
        for i, op in enumerate(data['operations']):
            spec = dict(feature=op['steps'][0]['feature'], nominal=65 if i < 2 else 38,
                        thermal=uniform(10, 10, [20, 120], ['-0.1', '0.04']))
            if i < 2:
                spec['hole'] = dict(deviations_um=[40, 50])
            else:
                spec['shaft'] = dict(deviations_um=[-50, -40])
            op['diameter_fits'] = dict(check=spec)
        scans = [model(), model(65.1), model(65.025), model(65.025, 37.9), model(65.025, 37.975)]
        result = sequence(data, scans, same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        for i, row in enumerate(result['operations']):
            out = row['diameter_fits']['check']
            self.assertFalse(out['mate_measured'])
            self.assertEqual(out['model_thermal']['gap_um'], ['-60.06', '-50'] if i%2 == 0 else ['15', '25.025'])
        spec['thermal']['target_mm'][1] = '.03002'
        self.assertEqual(review(data)['status'], 'hold')
        self.assertEqual(sequence(data, scans, same_frame=True)['failed'], 'finish_id')

    def test_full_band_and_measured_part_each_need_a_check(self):
        spec = dict(feature='H', nominal=40, shaft=dict(limits_mm=['39.98', '39.98']),
                    thermal=uniform(10, 10, [20, 120], ['.018', '.022']))
        state = dict(H=dict(kind='hole', diameter=['39.999', '40.001']))
        current = plan(dict(check=spec), state, {'H'})
        with self.assertRaisesRegex(ValueError, '指定温度'):
            readback(current, dict(H=dict(diameter='40.002')))
        spec['hole'] = dict(limits_mm=['39.998', '40.002'])
        with self.assertRaisesRegex(ValueError, '全公差带'):
            plan(dict(check=spec), state, {'H'})
        spec['thermal']['target_mm'][1] = '.023'
        q = plan(dict(check=spec), state, {'H'})['check']
        self.assertEqual(q['declared_thermal']['gap_um'], ['18', '22.022'])
        self.assertEqual(q['thermal']['gap_um'], ['19', '21.021'])

    def test_inconsistent_conditions_do_not_get_defaults(self):
        for row in [dict(model='constrained'), dict(basis=''), dict(reference_c=-274),
                    dict(temperature_c=[120, 50]), dict(temperature_c=['-273.15', 0]),
                    dict(hole=dict(alpha_um_per_m_k=100000, temperature_c=[0, 20])),
                    dict(shaft=dict(alpha_um_per_m_k=100000)), dict(shaft={}), dict(target_mm=[5, 4])]:
            with self.assertRaises(ValueError):
                fit(case(dict(uniform(), **row)))
        mixed = separate(12, 10, [0, 20], [10, 60])
        del mixed['hole']['temperature_c']
        with self.assertRaises(ValueError):
            fit(case(mixed))
