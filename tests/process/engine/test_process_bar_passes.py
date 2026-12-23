"""Relative cut depths, diametral changes and absolute diameters have different limits."""
from copy import deepcopy
from unittest import TestCase

from process_recheck import recheck


def step(feature, source, shoulder, size, diameter):
    return dict(method='turn_step', feature=feature, source=source, shoulder=shoulder,
                end='R', size=[size, size], diameter=diameter, max_offset=0, **{'from': 'R'})


def bar():
    stock = dict(s=dict(kind='bar', axis='X', xy=[0, 0], ends=['L', 'R'],
                        length=[75, 75], diameter=[38, 38]))
    op = dict(id='T', locate=['L'], clamp=['s'], inspect_from=['R'],
              steps=[step('body', 's', 'A', 40, [31, 31]), step('end', 'body', 'B', 22, [25, 25])])
    return dict(units='mm', stock=stock, operations=[op])


def sleeve():
    route = bar()
    route['stock']['s']['bore'] = dict(feature='i', diameter=[10, 10])
    route['operations'][0]['steps'] = [
        dict(method='bore', feature='i', entry='R', diameter=[14, 14], max_offset=0),
        dict(method='bore', feature='i', entry='R', diameter=[15.98, 16.02], max_offset=.02)]
    return route


def check(*groups, plan=None, feature='end', index=2):
    return dict(method='bar_passes', basis='record', operation='T', step=index,
                feature=feature, groups=list(groups), route=bar() if plan is None else plan)


def cut(n, size):
    return dict(count=n, radial_mm=[size, size])


class BarPassTests(TestCase):
    def test_local_input_after_prior_step(self):
        request = check(cut(4, .7), cut(1, .2))
        original = deepcopy(request)
        result = recheck(request)
        self.assertEqual(result['before_mm'], ['31', '31'])
        self.assertEqual(result['groups'][0]['after_mm'], ['25.4', '25.4'])
        self.assertEqual(result['after_mm'], ['25', '25'])
        self.assertEqual(result['pass_count'], 5)
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result, recheck(request))
        self.assertEqual(request, original)
        self.assertFalse(any(result[k] for k in ('released', 'approved', 'applied')))

    def test_final_partial_pass_checks_removal_sign(self):
        for size, expected, issue in ((.25, '24.9', 'overcut'), (.1, '25.2', 'excess_stock')):
            result = recheck(check(cut(4, .7), cut(1, size)))
            self.assertEqual(result['status'], 'hold')
            self.assertEqual(result['issues'], [issue])
            self.assertEqual(result['after_mm'], [expected, expected])
        swept = recheck(check(dict(count=1, radial_mm=[2.9, 3.1])))
        self.assertCountEqual(swept['issues'], ['overcut', 'excess_stock'])

    def test_diameter_change_is_positive_magnitude(self):
        result = recheck(check(dict(count=4, diameter_change_mm=[1.4, 1.4]), cut(1, .2)))
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['groups'][0]['first_radial_mm'], ['0.7', '0.7'])
        self.assertEqual(result['radial_removed_mm'], ['3', '3'])
        other = recheck(check(cut(4, 1.4), cut(1, .2)))
        self.assertEqual(other['issues'], ['overcut'])

    def test_do_not_double_count_the_initial_tolerance(self):
        plan = bar()
        plan['stock']['s']['diameter'] = [37.9, 38.1]
        plan['operations'][0]['steps'][0].update(diameter=[30.88, 31.12], max_offset=.05)
        result = recheck(check(dict(count=5, radial_mm=[.698, .702], pass_limits_mm=[.648, .752]),
                               plan=plan, feature='body', index=1))
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['after_mm'], ['30.88', '31.12'])
        self.assertEqual(result['radial_removed_mm'], ['3.44', '3.56'])
        self.assertEqual(result['groups'][0]['first_radial_mm'], ['0.648', '0.752'])
        self.assertEqual(result['groups'][0]['following_radial_mm'], ['0.698', '0.702'])

    def test_absolute_target_resets_prior_tolerance_once(self):
        plan = bar()
        plan['operations'][0]['steps'][0].update(diameter=[30.96, 31.04])
        plan['operations'][0]['steps'][1].update(max_offset=.05)
        result = recheck(check(dict(count=3, radial_mm=[.69, .71]),
                               dict(count=1, to_diameter_mm=[25.4, 25.4]), cut(1, .2), plan=plan))
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['groups'][1]['first_radial_mm'], ['0.65', '0.75'])
        self.assertEqual(result['radial_removed_mm'], ['2.93', '3.07'])

    def test_matching_end_does_not_erase_a_missed_cut(self):
        plan = bar()
        plan['operations'][0]['steps'][1]['max_offset'] = .1
        result = recheck(check(cut(1, .1), dict(count=1, to_diameter_mm=[25, 25]), plan=plan))
        self.assertEqual(result['issues'], [])
        self.assertEqual(result['unresolved'], [1])
        self.assertEqual(result['groups'][0]['issues'], ['no_positive_cut'])
        self.assertEqual(result['status'], 'hold')
        other = recheck(check(cut(1, 3.1), dict(count=1, to_diameter_mm=[25, 25])))
        self.assertEqual(other['unresolved'], [2])

    def test_intermediate_limits_do_not_clip_the_computed_band(self):
        first = dict(count=2, radial_mm=[.9, 1.1], pass_limits_mm=[.91, 1.1],
                     after_limits_mm=[26.61, 27.4])
        result = recheck(check(first, dict(count=1, to_diameter_mm=[25, 25])))
        self.assertEqual(result['status'], 'hold')
        self.assertEqual(result['groups'][0]['issues'],
                         ['pass_outside_limits', 'intermediate_diameter_mismatch'])
        self.assertEqual(result['groups'][1]['first_radial_mm'], ['0.8', '1.2'])
        self.assertEqual(result['unresolved'], [1])

    def test_bore_starts_at_diameter_of_immediately_preceding_bore(self):
        plan = sleeve()
        result = recheck(check(dict(count=1, to_diameter_mm=[15.98, 16.02]),
                               plan=plan, feature='i'))
        self.assertEqual(result['status'], 'review_only')
        self.assertEqual(result['surface'], 'inner')
        self.assertEqual(result['before_mm'], ['14', '14'])
        self.assertEqual(result['radial_removed_mm'], ['0.97', '1.03'])
        for size, issue in ((.9, 'excess_stock'), (1.1, 'overcut')):
            bad = recheck(check(cut(1, size), plan=plan, feature='i'))
            self.assertEqual(bad['issues'], [issue])

    def test_second_turn_of_a_retained_journal(self):
        plan = bar()
        plan['operations'].append(dict(id='F', locate=['L'], clamp=['s'], inspect_from=['R'],
                                       steps=[dict(method='turn', feature='body',
                                                   diameter=[30, 30], max_offset=0)]))
        request = check(cut(1, .5), plan=plan, feature='body', index=1)
        request['operation'] = 'F'
        self.assertEqual(recheck(request)['status'], 'review_only')

    def test_impossible_diameter_and_large_count(self):
        result = recheck(check(cut(2, 8)))
        self.assertEqual(result['groups'][0]['issues'], ['nonpositive_diameter'])
        self.assertEqual(result['status'], 'hold')
        many = recheck(check(cut(3000000, '.000001')))
        self.assertEqual(len(many['groups']), 1)
        self.assertEqual(many['pass_count'], 3000000)
        self.assertEqual(many['after_mm'], ['25', '25'])

    def test_invalid_route_or_unsupported_cut(self):
        plan = bar()
        plan['operations'][0]['steps'][1]['diameter'] = [40, 40]
        result = recheck(check(cut(1, 3), plan=plan))
        self.assertEqual((result['status'], result['failed']), ('hold', 'T'))
        plan['operations'][0]['steps'][1] = dict(method='drill', feature='i', diameter=[5, 5],
                                                max_offset=0, entry='R', end='through')
        with self.assertRaises(ValueError):
            recheck(check(cut(1, 3), plan=plan, feature='i'))

    def test_explicit_basis_target_and_units(self):
        for wrong in (None, {}, cut(1, 0), cut(-1, 1), cut(True, 2), cut(2.5, 1),
                      dict(count=2, to_diameter_mm=[25, 25]), dict(count=1, depth=3),
                      dict(cut(1, 3), diameter_change_mm=[6, 6])):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                recheck(check(wrong))
        for field, invalid in (('basis', ''), ('groups', []), ('step', 0), ('step', True),
                               ('step', 3), ('feature', 'body'), ('operation', 'F')):
            with self.assertRaises(ValueError):
                recheck(dict(check(cut(1, 3)), **{field: invalid}))


def bores():
    route = dict(
        units='mm', planes={'F': '+Z', 'R': '-Z'},
        stock={'F': dict(kind='plane'), 'R': {'kind': 'plane', 'from': 'F', 'size': [30, 30]},
               'h': dict(kind='hole', entry='F', end='through', diameter=[24, 24])},
        operations=[dict(id='B', locate=['R'], clamp=['F'], inspect_from=['R'], steps=[
            dict(method='bore', feature='h', entry='F', diameter=[30, 30], max_offset=0),
            dict(method='counterbore', feature='h', entry='F', diameter=[40, 40], depth=[8, 8])])])
    return dict(method='bore_passes', basis='setup B', operation='B', feature='h', route=route,
                schedule=[dict(step=1, groups=[cut(1, 2), cut(1, .7), cut(1, .3)]),
                          dict(step=2, max_offset_mm=0, groups=[cut(1, 4), cut(1, 1)])])


class BorePassTests(TestCase):
    def test_two_layers_from_the_same_hole(self):
        data = bores()
        original = deepcopy(data)
        report = recheck(data)
        self.assertEqual(report['status'], 'review_only')
        self.assertEqual(report['pilot_mm'], ['30', '30'])
        self.assertEqual(report['counterbore_mm'], ['40', '40'])
        self.assertEqual(report['steps'][1]['before_mm'], ['30', '30'])
        self.assertEqual(report['steps'][1]['depth_mm'], ['8', '8'])
        self.assertEqual(report, recheck(data))
        self.assertEqual(original, data)
        self.assertFalse(any(report[k] for k in ('released', 'applied', 'approved')))

    def test_missing_stock_removal_propagates(self):
        data = bores()
        data['schedule'][0]['groups'][0] = cut(1, 1)
        report = recheck(data)
        self.assertEqual(report['status'], 'hold')
        self.assertEqual(report['unresolved'], [1, 2])
        self.assertEqual(report['pilot_mm'], ['28', '28'])
        self.assertEqual(report['counterbore_mm'], ['38', '38'])
        self.assertEqual(report['steps'][1]['before_mm'], ['28', '28'])
        self.assertEqual(report['steps'][1]['pending_upstream'], [1])
        for step in report['steps']:
            self.assertEqual(step['issues'], ['excess_stock'])

    def test_absolute_reset_cannot_repair_a_small_pilot(self):
        data = bores()
        data['schedule'][0]['groups'][0] = cut(1, 1)
        data['schedule'][1]['groups'] = [dict(count=1, to_diameter_mm=[40, 40])]
        report = recheck(data)
        self.assertEqual(report['status'], 'hold')
        self.assertEqual(report['unresolved'], [1])
        self.assertEqual(report['counterbore_mm'], ['40', '40'])
        step = report['steps'][1]
        self.assertEqual(step['pending_upstream'], [1])
        self.assertEqual(step['radial_removed_mm'], ['6', '6'])

    def test_interleaving_other_holes_keeps_original_numbers(self):
        data = bores()
        operation = data['route']['operations'][0]
        operation['steps'].insert(1, dict(method='drill', feature='k', entry='F',
                                          diameter=[7, 7], end='through'))
        with self.assertRaises(ValueError):
            recheck(data)
        data['schedule'][1]['step'] = 3
        report = recheck(data)
        self.assertEqual([r['step'] for r in report['steps']], [1, 3])
        self.assertEqual(report['status'], 'review_only')

    def test_drilled_input_and_per_step_axis_error(self):
        data = bores()
        route = data['route']
        hole = route['stock'].pop('h')
        del hole['kind']
        steps = route['operations'][0]['steps']
        steps.insert(0, dict(hole, method='drill', feature='h'))
        steps[1]['max_offset'] = .3
        first, last = data['schedule']
        first['step'], last['step'] = 2, 3
        last['max_offset_mm'] = .6
        report = recheck(data)
        self.assertEqual(report['status'], 'review_only')
        a, b = report['steps']
        self.assertEqual(a['groups'][0]['first_radial_mm'], ['1.7', '2.3'])
        self.assertEqual(b['groups'][0]['first_radial_mm'], ['3.4', '4.6'])
        self.assertEqual(b['groups'][1]['first_radial_mm'], ['1', '1'])
        last['max_offset_mm'] = 4
        report = recheck(data)
        self.assertEqual(report['unresolved'], [3])
        self.assertEqual(report['steps'][1]['groups'][0]['issues'], ['no_positive_cut'])

    def test_previous_operation_supplies_actual_input(self):
        data = bores()
        operation = data['route']['operations'][0]
        data['route']['operations'].insert(0, dict(operation, id='A', steps=[
            dict(operation['steps'][0], diameter=[25.95, 26.05])]))
        operation['steps'][0]['diameter'] = [29.95, 30.05]
        operation['steps'][1]['diameter'] = [39.95, 40.05]
        data['schedule'][0]['groups'][0] = cut(1, 1)
        report = recheck(data)
        self.assertEqual(report['status'], 'review_only')
        self.assertEqual(report['counterbore_mm'], ['39.95', '40.05'])
        self.assertEqual(report['steps'][1]['radial_removed_mm'], ['5', '5'])

    def test_standalone_counterbore_and_back_height(self):
        data = bores()
        steps = data['route']['operations'][0]['steps']
        steps.pop(0)
        steps[0].update({'from': 'R', 'back_height': [22, 22]})
        data['schedule'] = [dict(step=1, max_offset_mm=0, groups=[cut(2, 4)])]
        report = recheck(data)
        self.assertEqual(report['status'], 'review_only')
        self.assertEqual(report['pilot_mm'], ['24', '24'])
        self.assertEqual(report['steps'][0]['depth_mm'], ['8', '8'])

    def test_multiple_bores_then_no_counterbore(self):
        data = bores()
        steps = data['route']['operations'][0]['steps']
        steps[1] = dict(steps[0], diameter=[40, 40])
        del data['schedule'][1]['max_offset_mm']
        report = recheck(data)
        self.assertNotIn('counterbore_mm', report)
        self.assertEqual(report['pilot_mm'], ['40', '40'])

    def test_schedule_order_is_not_guessed(self):
        for bad in (None, [], [{}], bores()['schedule'][::-1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                recheck(dict(bores(), schedule=bad))
        for idx, field, value in ((0, 'step', True), (1, 'step', 3), (1, 'groups', []),
                                  (0, 'max_offset_mm', .1), (1, 'max_offset_mm', -1)):
            data = bores()
            data['schedule'][idx][field] = value
            with self.assertRaises(ValueError):
                recheck(data)
        data = bores()
        del data['schedule'][1]['max_offset_mm']
        with self.assertRaises(ValueError):
            recheck(data)

    def test_route_must_be_identified_and_valid(self):
        for key, value in (('basis', ''), ('operation', 'A'), ('feature', 'f'),
                           ('route', bar()), ('feature', 'F')):
            with self.assertRaises(ValueError):
                recheck(dict(bores(), **{key: value}))
        data = bores()
        data['route']['operations'][0]['steps'][1]['entry'] = 'R'
        report = recheck(data)
        self.assertEqual((report['status'], report['failed']), ('hold', 'B'))
        self.assertNotIn('steps', report)

    def test_reject_blind_or_reamed_bore(self):
        data = bores()
        data['route']['stock']['h'].update(end='blind', depth=[20, 20])
        with self.assertRaises(ValueError):
            recheck(data)
        data = bores()
        data['route']['operations'][0]['steps'][0]['method'] = 'ream'
        with self.assertRaises(ValueError):
            recheck(data)
