"""Nominal locating geometry, with partial location and deliberately bad setups."""
from copy import deepcopy
from unittest import TestCase

from process_fixture import MOTIONS, restraint, round_diamond
from process_route import review
from .test_process_route import drill, route, op, REAM


def contact(on, xyz, n):
    return dict(on=on, at=list(xyz), normal=list(n))


BASE = [contact('base', pt, (0, 0, 1)) for pt in [(0, 0, 0), (20, 0, 0), (0, 20, 0)]]
SIDE = [contact('side', pt, (0, 1, 0)) for pt in [(0, 0, 0), (20, 0, 0)]]
STOP = [contact('end', (0, 0, 0), (1, 0, 0))]


class FloatingSupportTests(TestCase):
    @staticmethod
    def floating(name, at, normal, key='Q'):
        return dict(contact(name, at, normal), support=key)

    def test_slider_retains_crosswise_location_only(self):
        spec = dict(required=['Ty'], floating={'Q': dict(slide=[1, 0, 0])}, contacts=[
            self.floating('rim', [-4, 4, 0], [1, -1, 0]),
            self.floating('rim', [-4, -4, 0], [2, 2, 0])])
        initial = deepcopy(spec)
        r = restraint(spec, ['rim'])
        self.assertEqual(spec, initial)
        self.assertEqual(r['held'], ['Ty'])
        self.assertEqual(r['rank'], 1)
        self.assertEqual(r['dependent_contacts'], 0)
        spec['required'].append('Tx')
        with self.assertRaisesRegex(ValueError, 'Tx'):
            restraint(spec, ['rim'])
        spec.pop('floating')
        for p in spec['contacts']:
            p.pop('support')
        self.assertEqual(restraint(spec, ['rim'])['held'], ['Tx', 'Ty'])

    def test_slider_limits_rotation_about_another_center(self):
        center = [contact('hole', (4, 0, 0), (1, 0, 0)),
                  contact('hole', (0, 4, 0), (0, 1, 0))]
        jaws = [self.floating('rim', (28, y, 0), (-3, -y, 0)) for y in (-4, 4)]
        data = dict(required=list(MOTIONS), contacts=BASE+center+jaws,
                    floating={'Q': dict(slide=[-2, 0, 0])})
        loc = ['base', 'hole', 'rim']
        r = restraint(data, loc)
        self.assertEqual(r['contact_count'], 7)
        self.assertEqual(r['effective_rows'], 6)
        self.assertEqual(r['rank'], 6)
        self.assertEqual(r['dependent_contacts'], 0)
        data['floating']['Q']['slide'] = [0, 1, 0]
        with self.assertRaisesRegex(ValueError, 'Rz'):
            restraint(data, loc)

    def test_unbalanced_arms_refer_to_pivot_not_midpoint(self):
        q = dict(pivot_mm=[0, 0, -4], axes=[[0, 2, 0]])
        support = [self.floating('base', (x, 0, 0), (0, 0, s))
                   for x, s in [(-6, 1), (12, 3)]]
        data = dict(required=['Tz'], floating={'Q': q}, contacts=support)
        r = restraint(data, ['base'])
        self.assertEqual(r['held'], ['Tz'])
        self.assertEqual(r['floating']['Q']['local_rank'], 1)
        q['pivot_mm'][0] = 3
        with self.assertRaisesRegex(ValueError, 'Tz'):
            restraint(data, ['base'])
        data['contacts'] = support + [BASE[0]]
        data['required'] = ['Tz', 'Ry']
        self.assertEqual(restraint(data, ['base'])['rank'], 2)

    def test_two_axis_pivot_and_independent_slide(self):
        foot = [self.floating('base', (x, y, 0), (0, 0, 1))
                for x, y in [(-3, -4), (3, -4), (0, 6)]]
        jaw = [self.floating('side', (x, -1, 0), (-x, 1, 0), 'J') for x in (-1, 1)]
        moves = dict(Q=dict(pivot_mm=[0, 0, -2], axes=[[1, 1, 0], [-1, 1, 0]]),
                     J=dict(slide=[0, 1, 0]))
        data = dict(required=['Tz', 'Tx'], floating=moves, contacts=foot+jaw)
        r = restraint(data, ['base', 'side'])
        self.assertEqual(r['held'], ['Tx', 'Tz'])
        self.assertEqual(r['effective_rows'], 2)
        self.assertEqual(r['floating']['Q']['free_components'], 2)
        self.assertEqual(r['floating']['J']['local_rank'], 1)
        data['contacts'].reverse()
        self.assertEqual(restraint(data, ['base', 'side']), r)

    def test_route_detects_loss_of_pitch_restraint(self):
        contacts = deepcopy(BASE+SIDE)
        for p in contacts[:2]:
            p.update(support='bar')
        spec = dict(required=['Tz', 'Rx', 'Ry'], contacts=contacts)
        d = route(op('A', drill(), restraint=spec))
        spec['floating'] = dict(bar=dict(pivot_mm=[10, 0, -5], axes=[[0, 1, 0]]))
        r = review(d)
        self.assertEqual(r['status'], 'hold')
        spec['contacts'].append(contact('base', (20, 20, 0), (0, 0, 1)))
        r = review(d)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        self.assertEqual(r['operations'][0]['fixture']['restraint']['rank'], 5)

    def test_fixed_pin_cannot_share_moving_contacts(self):
        cs = BASE + [self.floating('p', (2, y, 0), (2, y, 0)) for y in (-2, 2)]
        cs.append(contact('q', (24, 2, 0), (0, 1, 0)))
        d = route(op('a', drill('p', [0, 0]), drill('q', [24, 0])),
                  op('b', drill('h', [10, 12]),
                     restraint=dict(contacts=cs, required=['Tz'], floating={'Q': dict(slide=[1, 0, 0])})))
        op2 = d['operations'][1]
        op2['locate'] = ['base', 'p', 'q']
        self.assertEqual(review(d)['status'], 'review_only')
        op2['pins'] = dict(round='p', diamond='q', relief=[1, 0])
        r = review(d)
        self.assertEqual(r['status'], 'hold')
        self.assertIn('浮动支承', r['reason'])

    def test_incomplete_floating_mechanism_rejected(self):
        foot = [dict(p, support='Q') for p in BASE]
        for item in [dict(slide=[0, 0, 0]), dict(slide=[1, 0, 0]),
                     dict(pivot_mm=[0, 0, 0], axes=[]),
                     dict(pivot_mm=[0, 0, 0], axes=[[0, 0, 1]]),
                     dict(pivot_mm=[0, 0, 0], axes=[[0, 1, 0], [0, 2, 0]]),
                     dict(slide=[0, 0, 1], axes=[[1, 0, 0]])]:
            with self.assertRaises(ValueError):
                restraint(dict(contacts=foot, required=['Rx'], floating={'Q': item}), ['base'])
        q = dict(slide=[0, 0, 1])
        for contacts, groups in [(foot, {}), (foot, {'wrong': q}), (BASE, {'Q': q}),
                                 (foot[:1], {'Q': q}), (foot[:1]*2, {'Q': q})]:
            with self.assertRaises(ValueError):
                restraint(dict(contacts=contacts, required=['Rx'], floating=groups), ['base'])


class ContactGroupTests(TestCase):
    @staticmethod
    def evaluate(points, required=MOTIONS, **options):
        spec = dict(contacts=points, required=list(required), **options)
        return restraint(spec, sorted({p['on'] for p in points}))

    def test_arbor_shoulder_and_floating_end_locator(self):
        arbor = [contact('arbor', (8*x, 8*y, h), (x, y, 0))
                 for x, y in [(1, 0), (0, 1)] for h in (-10, 18)]
        face = [contact('face', (x, y, 0), (0, 0, 1))
                for x, y in [(12, 0), (-12, 0), (0, -12)]]
        jaw = [dict(contact('rim', (48, 6*y, 8), (1, y, 0)), support='V')
               for y in (-1, 1)]
        moves = dict(V=dict(slide=[1, 0, 0]))
        points = arbor+face+jaw
        r = self.evaluate(points, floating=moves)
        self.assertEqual(r['between_group_dependencies'], 2)
        self.assertEqual(r['within_group_dependencies'], 0)
        self.assertEqual(r['overlaps'], [
            dict(groups=[1, 2], rank=2, shared_components=['Rx', 'Ry'],
                 shared_equations=[{'Rx': '1'}, {'Ry': '1'}])])
        bar, end, vee = r['constraint_groups']
        self.assertEqual(bar['features'], ['arbor'])
        self.assertEqual(bar['held'], ['Tx', 'Ty', 'Rx', 'Ry'])
        self.assertEqual(bar['unique_rank'], 2)
        self.assertEqual(bar['lost_if_removed'], ['Tx', 'Ty', 'Rz'])
        self.assertEqual(end['lost_if_removed'], ['Tz'])
        self.assertEqual(vee['support'], 'V')
        self.assertEqual(vee['held'], [])
        self.assertEqual(vee['lost_if_removed'], ['Rz'])
        self.assertEqual(r, self.evaluate(points[::-1], floating=moves))
        single = self.evaluate(arbor+face[:1]+jaw, floating=moves)
        self.assertEqual(single['between_group_dependencies'], 0)
        self.assertEqual(single['overlaps'], [])

    def test_flat_two_short_pins_and_relief(self):
        pins = [contact(name, (x, 0, 0), n) for name, x in [('a', 0), ('b', 15)]
                for n in [(1, 0, 0), (0, 1, 0)]]
        r = self.evaluate(BASE + pins)
        self.assertEqual(r['overlaps'][0]['shared_components'], ['Tx'])
        relieved = self.evaluate(BASE + pins[:2] + pins[-1:])
        self.assertEqual(relieved['overlaps'], [])
        self.assertEqual(relieved['rank'], 6)
        with self.assertRaisesRegex(ValueError, 'Rz'):
            self.evaluate(BASE + pins[:3])

    def test_extra_samples_are_internal_to_one_group(self):
        r = self.evaluate(BASE + [BASE[1]] * 5, ['Tz'])
        self.assertEqual(r['dependent_contacts'], 5)
        self.assertEqual(r['within_group_dependencies'], 5)
        self.assertEqual(r['between_group_dependencies'], 0)
        self.assertEqual(r['constraint_groups'][0]['local_rank'], 3)
        self.assertEqual(r['overlaps'], [])

    def test_mixed_repeated_relation_does_not_hold_either_component(self):
        points = [contact(k, (0, 0, h), (scale, 0, 0))
                  for k, h, scale in [('one', 3, 2), ('two', 3, -5)]]
        points.append(contact('stop', (0, 0, 0), (0, 1, 0)))
        r = self.evaluate(points, ['Ty'])
        self.assertEqual(r['held'], ['Ty'])
        self.assertEqual(r['overlaps'], [
            dict(groups=[1, 3], rank=1, shared_components=[],
                 shared_equations=[{'Tx': '1', 'Ry': '3'}])])
        points[1]['at'][2] = '3.000000000000000001'
        separate = self.evaluate(points, ['Tx', 'Ty', 'Ry'])
        self.assertEqual(separate['overlaps'], [])

    def test_three_groups_can_be_dependent_without_pair_intersection(self):
        points = [contact(k, (0, 0, 0), n) for k, n in
                  [('a', (1, 0, 0)), ('b', (0, 1, 0)), ('c', (3, 1, 0))]]
        r = self.evaluate(points, ['Tx', 'Ty'])
        self.assertEqual(r['overlaps'], [])
        self.assertEqual(r['between_group_dependencies'], 1)
        for g in r['constraint_groups']:
            self.assertEqual(g['shared_rank'], 1)
            self.assertEqual(g['lost_if_removed'], [])
        self.assertEqual(r['constraint_groups'][2]['shared_equations'],
                         [{'Tx': '1', 'Ty': '1/3'}])

    def test_support_motion_shared_across_two_features(self):
        moving = [dict(contact(k, (x, 0, 0), (0, 0, 1)), support='bar')
                  for k, x in [('left', -8), ('right', 12)]]
        spec = dict(bar=dict(pivot_mm=[0, 0, -8], axes=[[0, 1, 0]]))
        r = self.evaluate(moving + BASE[:1], ['Tz'], floating=spec)
        fixed, bar = r['constraint_groups']
        self.assertEqual(fixed['features'], ['base'])
        self.assertEqual(bar['features'], ['left', 'right'])
        self.assertEqual(bar['effective_rows'], 1)
        self.assertEqual(bar['contacts'], 2)
        self.assertEqual(r['overlaps'][0]['shared_components'], ['Tz'])
        self.assertEqual(r['between_group_dependencies'], 1)
        self.assertEqual(r['within_group_dependencies'], 0)

    def test_multiple_pair_overlaps_cannot_be_added(self):
        r = self.evaluate([dict(STOP[0], on=k) for k in ['x', 'y', 'z']], ['Tx'])
        self.assertEqual(len(r['overlaps']), 3)
        self.assertEqual(r['between_group_dependencies'], 2)
        self.assertEqual(sum(g['unique_rank'] for g in r['constraint_groups']), 0)


class LocatingTests(TestCase):
    def test_closed_contacts_rank_six_not_nine(self):
        result = restraint(dict(contacts=BASE+SIDE+STOP, required=list(MOTIONS)),
                           ['base', 'side', 'end'])
        self.assertEqual(result['rank'], 6)
        self.assertEqual(result['dependent_contacts'], 0)

    def test_support_count_alone_is_insufficient(self):
        contacts = deepcopy(BASE+SIDE+STOP)
        contacts[2]['at'] = [15, 0, 0]
        with self.assertRaisesRegex(ValueError, 'Rx'):
            restraint(dict(contacts=contacts, required=list(MOTIONS)), ['base', 'side', 'end'])

    def test_partial_location_can_be_sufficient(self):
        result = restraint(dict(contacts=BASE+[BASE[0]], required=['Tz', 'Ry']), ['base'])
        self.assertEqual(result['rank'], 3)
        self.assertEqual(result['held'], ['Tz', 'Rx', 'Ry'])
        self.assertEqual(result['dependent_contacts'], 1)

    def test_single_offset_contact_does_not_hold_origin(self):
        with self.assertRaisesRegex(ValueError, 'Tz'):
            restraint(dict(contacts=[BASE[1]], required=['Tz']), ['base'])

    def test_clamps_not_counted_as_locators(self):
        spec = dict(contacts=BASE+SIDE+[contact('tab', (0, 0, 0), (1, 0, 0))],
                    required=list(MOTIONS))
        d = route(op('A', drill(), restraint=spec))
        self.assertEqual(review(d)['status'], 'hold')
        spec.update(contacts=BASE+SIDE, required=['Tz'])
        row = review(d)['operations'][0]
        self.assertEqual(row['fixture']['restraint']['rank'], 5)

    def test_relieved_direction_is_not_the_contact_direction(self):
        d = route(op('a', drill('p', [2, 3]), drill('q', [5, 7])),
                  op('b', drill('h', [2, 8]), pins=dict(round='p', diamond='q', relief=[-6, -8])))
        later = d['operations'][1]
        later['locate'] = ['base', 'p', 'q']
        row = review(d)['operations'][1]
        self.assertFalse(row['fixture']['pins']['clearance_checked'])
        later['pins']['relief'] = [4, -3]
        self.assertEqual(review(d)['status'], 'hold')
        later['pins']['relief'] = [0, 0]
        self.assertEqual(review(d)['status'], 'hold')

    def pin_setup(self):
        holes = {k:dict(kind='hole', diameter=[16, 16.02], end='through', entry='base', xy=p)
                 for k, p in [('p', [0, 0]), ('q', [60, 80])]}
        fit = dict(hole_pitch=[99.96, 100.04], pin_pitch=[99.98, 100.02], land_width=4,
                   round_diameter=[15.98, 15.99], diamond_diameter=[15.91, 15.93])
        return holes, dict(round='p', diamond='q', relief=[3, 4], fit=fit)

    def test_pin_clearance_distinguishes_radial_and_total_motion(self):
        holes, pins = self.pin_setup()
        pins['fit']['max_axis_variation'] = .04
        r = round_diamond(pins, list(holes), holes)
        self.assertTrue(r['clearance_checked'])
        f = r['fit']
        self.assertEqual(f['round_diametral_gap'], ['0.01', '0.04'])
        self.assertEqual(f['diamond_diametral_gap'], ['0.07', '0.11'])
        self.assertEqual(f['round_axis_variation'], '0.04')
        self.assertEqual(f['max_round_axis_offset'], '0.02')
        self.assertEqual(f['max_pitch_mismatch'], '0.06')
        self.assertEqual(f['residual_at_diamond'], '0.055')
        self.assertAlmostEqual(f['one_side_angle_deg_estimate'], .04297183, places=7)
        self.assertAlmostEqual(f['total_angle_deg_estimate'], .08594365, places=7)

    def test_good_nominal_axis_does_not_prove_assembly_at_both_limits(self):
        for change in (dict(round_diameter=[16, 16.01]), dict(land_width=14),
                       dict(land_width=0), dict(hole_pitch=[100.1, 100.2]),
                       dict(pin_pitch=[99.7, 100.3]), dict(max_axis_variation=.03)):
            holes, pins = self.pin_setup()
            pins['fit'].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                round_diamond(pins, list(holes), holes)

    def test_hole_limits_come_from_preceding_work(self):
        _, pins = self.pin_setup()
        p = dict(drill('p', [0, 0]), diameter=[16, 16.02])
        q = dict(drill('q', [60, 80]), diameter=[16, 16.02])
        d = route(op('A', p, q), op('B', drill('h', [15, 10]), pins=pins))
        d['operations'][1]['locate'] = ['base', 'p', 'q']
        result = review(d)
        self.assertEqual(result['status'], 'review_only')
        self.assertTrue(result['operations'][1]['fixture']['pins']['clearance_checked'])
        p['diameter'] = [15.96, 16.02]
        self.assertEqual(review(d)['failed'], 'B')

    def test_partial_cylinders_need_separate_pin_analysis(self):
        for change in (dict(end='blind'), dict(thread={'size':'M18'}), dict(counterbore={})):
            holes, pins = self.pin_setup()
            holes['p'].update(change)
            with self.assertRaises(ValueError):
                round_diamond(pins, list(holes), holes)

    def test_reaming_is_not_a_hole_position_correction(self):
        d = route(op('pilot', drill()), op('correct', dict(REAM, xy=[.02, 0])))
        self.assertIn('铰', review(d)['reason'])
        step = d['operations'][1]['steps'][0]
        step.update(method='bore', max_offset=.01)
        self.assertIn('移心', review(d)['reason'])
        step.update(max_offset=.025)
        row = review(d)['operations'][1]
        self.assertEqual(row['outgoing']['h']['xy'], ['0.02', '0'])
        self.assertFalse(row['changes'][0]['position_verified'])
