"""Transverse deviations from two real locating axes in one fixed drilling setup."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from process_chain import bounds
from process_pin_offsets import _geometry, _projection
from process_route import review
from .test_process_route import drill, op, route


def setup():
    centers = {'left': [-10, 15], 'right': [90, 15], 'below': [-10, -15], 'inside': [40, 15]}
    fit = dict(hole_pitch=[79.97, 80.03], pin_pitch=[79.99, 80.01], land_width=3,
               round_diameter=[9.98, 9.99], diamond_diameter=[9.91, 9.94])
    coords = dict(origin='a', positive_x={'toward': 'b'}, mode='absolute', max_radial_error=0,
                  points=[dict(feature=k, xy=list(v)) for k, v in centers.items()])
    checks = [dict(to=k, limits=[y-.1, y+.1]) for k, (_, y) in centers.items()]
    checks += [{'from': 'below', 'to': 'left', 'limits': [29.99998, 30]},
               {'from': 'left', 'to': 'right', 'limits': [-.1, .1]}]
    action = op('work', *(dict(drill(k, v), diameter=[5, 5.1]) for k, v in centers.items()),
                pins=dict(round='a', diamond='b', relief=[1, 0], fit=fit), hole_coordinates=coords,
                pin_offsets=dict(setting='fixed_guides', checks=checks))
    action.update(locate=['base', 'a', 'b'], inspect_from=['a', 'b'])
    data = dict(route(action), planes=dict(top='+Z', base='-Z'))
    for name, x in [('a', 0), ('b', 80)]:
        data['stock'][name] = dict(kind='hole', diameter=[10, 10.02], end='through',
                                   entry='top', xy=[x, 0])
    return data


class PinOffsetTests(TestCase):
    def run_setup(self, data):
        result = review(data)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertFalse(result['released'])
        offsets = result['operations'][0]['fixture']['pin_offsets']
        self.assertEqual(offsets['baseline'], ['a', 'b'])
        self.assertFalse(offsets['released'])
        return offsets['checks']

    def test_overhang_and_cancellation_across_both_sides(self):
        data = setup()
        saved = deepcopy(data)
        left, right, below, inside, vertical, horizontal = self.run_setup(data)
        self.assertEqual(data, saved)
        self.assertEqual(bounds(below['transverse_mm']),
                         tuple(-x for x in reversed(bounds(left['transverse_mm']))))
        self.assertFalse(left['translation_cancelled'])
        widths = [float(row['variation_upper_mm']) for row in (left, inside, right)]
        self.assertTrue(.058 < widths[0] < .060 < .074 < widths[1] < .076 < .128 < widths[2] < .130)
        self.assertTrue(vertical['translation_cancelled'])
        self.assertEqual(vertical['setting_delta'], ['0', '30'])
        self.assertEqual(vertical['transverse_mm'][1], '30')
        self.assertTrue(0 < float(vertical['variation_upper_mm']) < .000014)
        low, high = bounds(horizontal['transverse_mm'])
        self.assertEqual(low, -high)
        self.assertTrue(.093 < high < .095)

    def test_rotated_entry_and_incremental_coordinates(self):
        data = setup()
        expected = self.run_setup(data)
        action = data['operations'][0]
        data['planes'].update(top='-Z', base='+Z')
        data['stock']['a']['xy'] = [5, 7]
        data['stock']['b']['xy'] = [53, 71]
        action['pins']['relief'] = [-3, -4]
        coords = action['hole_coordinates']
        coords['mode'] = 'incremental'
        last = [0, 0]
        for row, step in zip(coords['points'], action['steps']):
            x, y = step['xy']
            step['xy'] = [5+(3*x+4*y)/5, 7+(4*x-3*y)/5]
            row['xy'] = [x-last[0], y-last[1]]
            last = [x, y]
        self.assertEqual(self.run_setup(data), expected)
        data['planes'].update(top='+Z', base='-Z')
        self.assertIn('径向差超限', review(data)['reason'])

    def test_no_clearance_exact_limits_and_signed_reversal(self):
        data = setup()
        action = data['operations'][0]
        for k in ('a', 'b'):
            data['stock'][k]['diameter'] = [10, 10]
        action['pins']['fit'].update(hole_pitch=[80, 80], pin_pitch=[80, 80],
                                     round_diameter=[10, 10], diamond_diameter=[10, 10])
        checks = [{'to': 'below', 'limits': [-15, -15]},
                  {'from': 'left', 'to': 'below', 'limits': [-30, -30]}]
        action['pin_offsets']['checks'] = checks
        a, b = self.run_setup(data)
        self.assertEqual(a['variation_upper_mm'], '0')
        self.assertEqual(b['transverse_mm'], ['-30', '-30'])
        checks[0]['limits'] = ['-14.999999999999999999', 1]
        self.assertEqual(review(data)['status'], 'hold')

    def test_bounds_enclose_finite_rotations_and_shared_translation(self):
        fit = setup()['operations'][0]['pins']['fit']
        geometry = _geometry(fit, (Fraction('10.02'),)*2)
        L = 80
        for u in map(Fraction, ['-0.0004', '0', '0.0004']):
            c, s = (1-u*u)/(1+u*u), 2*u/(1+u*u)
            ax, ay = Fraction('.001'), -42*u
            # Each chosen position fits even an unrelieved second pin.
            self.assertLess(ax*ax+ay*ay, Fraction('.02')**2)
            self.assertLess((ax+L*c-L)**2+(ay+L*s)**2, Fraction('.055')**2)
            for x, y in [(-27, -4), (0, 25), (16, 0), (80, -30), (140, 8)]:
                for relative in (False, True):
                    lo, hi = _projection(x, y, relative, geometry)
                    value = y*c-x*s
                    if not relative:
                        value -= ay*c-ax*s
                    self.assertLessEqual(lo, value)
                    self.assertGreaterEqual(hi, value)

    def test_upper_and_lower_failures_preserve_the_prior_stage(self):
        for i, limits in [(0, [14.98, 16]), (1, [14, 15.06]), (4, [30, 31]), (5, [-.1, .093])]:
            data = setup()
            action = data['operations'][0]
            action['pin_offsets']['checks'][i]['limits'] = limits
            incoming = op('incoming', drill('extra', [-40, -40]))
            data['operations'] = [incoming, action, op('next', drill('next_h'))]
            result = review(data)
            self.assertEqual(result.get('failed'), 'work', result)
            self.assertEqual(result['pending'], ['next'])
            self.assertEqual([r['id'] for r in result['operations']], ['incoming'])
            self.assertIn('横向尺寸包络', result['reason'])

    def test_must_use_validated_pin_fit_and_correct_coordinate_axes(self):
        for edit in (lambda op: op.pop('pins'), lambda op: op['pins'].pop('fit'),
                     lambda op: op.pop('hole_coordinates'),
                     lambda op: op['hole_coordinates'].update(positive_x='+X'),
                     lambda op: op['pin_offsets'].update(setting='refind_each_time'),
                     lambda op: op['pins'].update(relief=[0, 1])):
            data = setup()
            edit(data['operations'][0])
            self.assertEqual(review(data)['status'], 'hold')

    def test_contact_and_hole_limits(self):
        for diameter, reason in [(19.9, '最大轮廓'), (25, '最大轮廓')]:
            data = setup()
            data['operations'][0]['steps'][0]['diameter'] = [diameter+7, diameter+7]
            self.assertIn(reason, review(data)['reason'])
        for x, y in [(0, 7.57), (80, 7.60)]:
            data = setup()
            action = data['operations'][0]
            action['steps'][0]['xy'] = [x, y]
            action['hole_coordinates']['points'][0]['xy'] = [x, y]
            self.assertIn('轮廓分离', review(data)['reason'])
        data = setup()
        action = data['operations'][0]
        action['steps'][1]['xy'] = [-5, 15]
        action['hole_coordinates']['points'][1]['xy'] = [-5, 15]
        self.assertIn('名义孔口', review(data)['reason'])

    def test_non_drilling_duplicate_and_wrong_identifiers(self):
        for checks in (None, [], [{'to': 'a', 'limits': [0, 1]}],
                       [{'to': 'left', 'limits': [-20, 20]}]*2,
                       [{'from': 'right', 'to': 'left', 'limits': [-1, 1]},
                        {'from': 'left', 'to': 'right', 'limits': [-1, 1]}],
                       [{'to': 'right', 'from': 'right', 'limits': [-1, 1]}],
                       [{'to': 'left', 'limits': [10, 20], 'free_end': True}],
                       [{'to': 'left', 'limits': [1, 0]}]):
            data = setup()
            data['operations'][0]['pin_offsets']['checks'] = checks
            self.assertEqual(review(data)['status'], 'hold')
        data = setup()
        data['operations'][0]['steps'].append(
            dict(method='ream', feature='left', entry='top', diameter=[5.2, 5.3], max_offset=.01))
        self.assertIn('单独钻制', review(data)['reason'])

    def test_tiny_land_interference_reports_geometrical_boundary(self):
        data = setup()
        fit = data['operations'][0]['pins']['fit']
        # residual = .035, width = 3, limiting diameter squared = 99.5751.
        fit['diamond_diameter'] = [9.91, 9.979]
        why = review(data)['reason']
        self.assertIn('0.035 mm', why)
        self.assertIn('理想相切直径', why)
        fit['diamond_diameter'] = [9.91, 9.978]
        self.run_setup(data)
