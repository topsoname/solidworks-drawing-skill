"""A local diameter, an axis error and a full-length effective size are distinct."""
from copy import deepcopy
from itertools import product
from unittest import TestCase

from process_recheck import recheck


def example():
    scope = dict(feature='J7', origin='end-1', span=[3, 27])
    readings = dict(**scope, coverage='complete',
                    local={'front': [35.97, 35.98], 'back': [35.99, 36]},
                    overall=dict(kind='circumscribed', alignment='coaxial',
                                 datum='axis-X', diameter=[36.01, 36.02]))
    return dict(method='cylinder', units='mm', basis='plan-2', role='shaft',
                rule='maximum_material', limits=[35.96, 36], **scope,
                axis=dict(control='coaxiality', diameter=.02, datum='axis-X'),
                readings=readings)


class Cylinder(TestCase):
    def test_no_extra_bonus_on_a_reported_effective_size(self):
        data = example()
        saved = deepcopy(data)
        row = recheck(data)
        self.assertEqual(data, saved)
        self.assertEqual(row['required'], dict(kind='circumscribed', alignment='coaxial',
                                               datum='axis-X', diameter='36.02', sense='at_most'))
        self.assertEqual(row['local_limits'], ['35.96', '36'])
        self.assertEqual(row['overall']['margin'], ['0', '0.01'])
        self.assertEqual(row['status'], 'review_only')
        self.assertFalse(row['released'] or row['reciprocal'])
        data['readings']['overall']['diameter'] = ['36.020000000000001', 36.03]
        self.assertEqual(recheck(data)['finding'], 'outside_target')

    def test_independent_does_not_gain_from_departure(self):
        data = example()
        data['rule'] = 'independent'
        measured = data['readings']['overall']
        self.assertEqual(recheck(data)['finding'], 'mismatch')
        measured.update(kind='axis_zone', diameter=[.021, .025])
        self.assertEqual(recheck(data)['finding'], 'outside_target')
        measured['diameter'] = [0, .02]
        self.assertEqual(recheck(data)['finding'], 'within_target')
        data['readings']['local']['back'] = [36.01, 36.02]
        row = recheck(data)
        self.assertEqual(row['finding'], 'outside_target')
        self.assertEqual(row['overall']['finding'], 'within_target')

    def test_envelope_is_unconstrained_and_still_requires_local_size(self):
        data = example()
        del data['axis']
        data.update(rule='envelope', role='hole')
        readings = data['readings']
        readings['overall'] = dict(kind='inscribed', alignment='free', diameter=[35.96, 35.97])
        row = recheck(data)
        self.assertEqual(row['required']['diameter'], '35.96')
        self.assertEqual(row['overall']['margin'], ['0', '0.01'])
        self.assertEqual(row['status'], 'review_only')
        readings['overall']['diameter'] = [35.94, 35.95]
        self.assertEqual(recheck(data)['finding'], 'outside_target')
        readings['overall']['diameter'] = [35.96, 35.96]
        readings['local'] = {'far': [36.1, 36.1]}
        self.assertEqual(recheck(data)['finding'], 'outside_target')
        data['role'] = 'shaft'
        readings['local'] = {'far': [36, 36]}
        readings['overall'] = dict(kind='circumscribed', alignment='free', diameter=[36, 36])
        self.assertEqual(recheck(data)['finding'], 'within_target')
        readings['overall'].update(alignment='normal', datum='A')
        self.assertEqual(recheck(data)['finding'], 'mismatch')

    def test_each_material_boundary_with_and_without_reciprocity(self):
        for rule, role, kind, bound, inside, limits in (
                ('maximum_material', 'shaft', 'circumscribed', 36.02, 36.01, ['35.96', '36.02']),
                ('maximum_material', 'hole', 'inscribed', 35.94, 35.95, ['35.94', '36']),
                ('least_material', 'shaft', 'inscribed', 35.94, 35.95, ['35.94', '36']),
                ('least_material', 'hole', 'circumscribed', 36.02, 36.01, ['35.96', '36.02'])):
            data = example()
            data.update(rule=rule, role=role)
            readings = data['readings']
            readings['local']['back'] = [inside, inside]
            readings['overall'].update(kind=kind, diameter=[bound, bound])
            row = recheck(data)
            self.assertEqual(row['finding'], 'outside_target')
            self.assertEqual(row['overall']['finding'], 'within_target')
            data['reciprocal'] = True
            row = recheck(data)
            self.assertEqual(row['finding'], 'within_target')
            self.assertEqual(row['local_limits'], limits)
            self.assertEqual(row['required']['diameter'], str(bound))
            worse = 36.03 if kind == 'circumscribed' else 35.93
            readings['overall']['diameter'] = [worse, worse]
            self.assertEqual(recheck(data)['finding'], 'outside_target')

    def test_free_and_normal_and_fixed_position_are_not_substitutes(self):
        data = example()
        readings = data['readings']
        data['axis'] = dict(control='straightness', diameter=.02)
        self.assertEqual(recheck(data)['finding'], 'mismatch')
        del readings['overall']['datum']
        readings['overall']['alignment'] = 'free'
        self.assertEqual(recheck(data)['finding'], 'within_target')
        data['axis'].update(control='perpendicularity', datum='A')
        self.assertEqual(recheck(data)['finding'], 'mismatch')
        readings['overall'].update(alignment='normal', datum='A')
        self.assertEqual(recheck(data)['finding'], 'within_target')
        data['axis'].update(control='position', zone='S01')
        self.assertEqual(recheck(data)['finding'], 'mismatch')
        readings['overall'].update(alignment='located', zone='S02')
        self.assertEqual(recheck(data)['finding'], 'mismatch')
        readings['overall']['zone'] = 'S01'
        self.assertEqual(recheck(data)['finding'], 'within_target')

    def test_zero_position_tolerance_preserves_the_constraint(self):
        data = example()
        data.update(role='hole', rule='least_material', limits=[11.95, 12.3],
                    axis=dict(control='position', diameter=0, datum='A', zone='H'))
        r = data['readings']
        r['local'] = {'at1': [12.1, 12.1]}
        r['overall'].update(alignment='located', zone='H', datum='A', diameter=[12.2, 12.3])
        row = recheck(data)
        self.assertEqual(row['required']['diameter'], '12.3')
        self.assertEqual(row['status'], 'review_only')
        r['overall']['datum'] = 'B'
        self.assertEqual(recheck(data)['finding'], 'mismatch')
        data['rule'] = 'independent'
        with self.assertRaises(ValueError):
            recheck(data)

    def test_missing_or_partial_evidence_is_not_accepted(self):
        for omit_local, omit_overall, sampled in product((False, True), repeat=3):
            data = example()
            r = data['readings']
            if omit_local:
                del r['local']
            if omit_overall:
                del r['overall']
            if sampled:
                r['coverage'] = 'sampled'
            row = recheck(data)
            if omit_local or omit_overall or sampled:
                self.assertEqual(row['finding'], 'incomplete')
                self.assertEqual(row['status'], 'hold')
            else:
                self.assertEqual(row['finding'], 'within_target')
        r['local'] = {'one': [35.92, 35.93]}
        self.assertEqual(recheck(data)['finding'], 'outside_target')

    def test_same_length_shifted_region_and_wrong_surface(self):
        for key, value in [('feature', 'J2'), ('origin', 'end-2'), ('span', [4, 28]),
                           ('span', [3, 26]), ('span', [2, 27])]:
            data = example()
            data['readings'][key] = value
            row = recheck(data)
            self.assertEqual(row['finding'], 'mismatch')
            self.assertNotIn('overall', row)
            self.assertEqual(row['status'], 'hold')

    def test_borders_require_remeasurement_without_clipping(self):
        data = example()
        data['readings']['overall']['diameter'] = [36.02, 36.03]
        row = recheck(data)
        self.assertEqual(row['overall']['margin'], ['-0.01', '0'])
        self.assertEqual(row['finding'], 'remeasure')
        data['readings']['overall']['diameter'] = [36.02, 36.02]
        data['readings']['local']['front'] = [35.95, 35.96]
        self.assertEqual(recheck(data)['finding'], 'remeasure')
        data['role'] = 'hole'
        data['readings']['overall'].update(kind='inscribed', diameter=[35.93, 35.94])
        self.assertEqual(recheck(data)['overall']['finding'], 'remeasure')

    def test_inner_and_outer_effective_measurements_are_not_interchangeable(self):
        for role, kind in [('shaft', 'inscribed'), ('hole', 'circumscribed')]:
            data = example()
            data['role'] = role
            data['readings']['overall']['kind'] = kind
            row = recheck(data)
            self.assertEqual(row['finding'], 'mismatch')
            self.assertEqual(row['status'], 'hold')
            self.assertNotIn('margin', row['overall'])

    def test_impossible_transverse_spans_are_reported(self):
        data = example()
        data['readings']['overall']['diameter'] = [35.98, 35.98]
        row = recheck(data)
        self.assertEqual(row['finding'], 'inconsistent_readings')
        self.assertEqual(row['conflicts'], ['back'])
        data['role'] = 'hole'
        data['readings']['overall'].update(kind='inscribed', diameter=[35.99, 35.99])
        self.assertEqual(recheck(data)['conflicts'], ['front'])

    def test_strict_shapes_and_units(self):
        for where, field, value in [
                ('data', 'role', 'pin'), ('data', 'units', 'um'), ('data', 'basis', ''),
                ('data', 'rule', 'default'), ('data', 'rule', 'envelope'),
                ('data', 'reciprocal', 1), ('data', 'limits', [36, 35]),
                ('axis', 'diameter', -1), ('axis', 'datum', ' '), ('axis', 'zone', 'G'),
                ('axis', 'control', 'straightness'), ('axis', 'control', 'position'),
                ('axis', 'control', 'runout'), ('axis', 'radius', .01),
                ('readings', 'coverage', True), ('readings', 'span', [1, 1]),
                ('readings', 'local', []), ('readings', 'local', {'A': [0, 1]}),
                ('overall', 'diameter', ['NaN', 1]), ('overall', 'radius', [0, 1]),
                ('overall', 'alignment', 'free'), ('overall', 'kind', 'axis_offset')]:
            data = example()
            target = dict(data=data, axis=data['axis'], readings=data['readings'],
                          overall=data['readings']['overall'])[where]
            target[field] = value
            with self.subTest(where=where, field=field), self.assertRaises(ValueError):
                recheck(data)
        data = example()
        data['role'] = 'hole'
        data['axis']['diameter'] = 35.96
        with self.assertRaises(ValueError):
            recheck(data)
        data.update(rule='independent', reciprocal=True)
        with self.assertRaises(ValueError):
            recheck(data)
