import unittest
from copy import deepcopy

from process_access import access


def example():
    return dict(method='thread_relief', units='mm', side='external',
                land_diameter=[30, 30], shoulder_diameter=[36, 36],
                groove=dict(diameter=[25.98, 26.02], width=[3.9, 4.1],
                            far_wall=[22.9, 23.1], required_depth=[1.98, 2.02],
                            near_radius=[0.4, 0.5], far_radius=[0.6, 0.8]),
                envelope=dict(origin='far_wall', at=[-1.55, -1.45],
                              diameter=[26.6, 26.7], back=0.8, forward=0.6),
                side_gap=0.2, radial_gap=0.1,
                full_thread=dict(entry_loss=[1, 1.1], end_loss=[0.2, 0.3], minimum=17.4))


class ThreadReliefTest(unittest.TestCase):
    def test_land_depth_bottom_clearance_and_complete_length(self):
        spec = example()
        before = deepcopy(spec)
        out = access(spec)
        self.assertEqual(spec, before)
        self.assertTrue(out['feasible'])
        self.assertEqual(out['status'], 'review_only')
        for flag in ('applied', 'approved', 'released'):
            self.assertFalse(out[flag])
        self.assertEqual(out['depth'], ['1.99', '2.01'])
        self.assertEqual(out['shoulder_depth'], ['4.99', '5.01'])
        self.assertEqual(out['radial_clearance'], ['0.29', '0.36'])
        self.assertEqual(out['flat_width'], ['2.6', '3.1'])
        self.assertEqual(out['near_wall'], ['18.8', '19.2'])
        self.assertEqual(out['full_thread']['available'], ['17.4', '18'])
        self.assertEqual(out['near']['distance'], ['2.35', '2.65'])
        self.assertEqual(out['far']['distance'], ['1.45', '1.55'])
        self.assertEqual(out['far']['wall_gap_lower'], '0.85')
        self.assertTrue(0.567 < float(out['far']['gap_lower']) < 0.568)

    def test_bore_reverses_the_diametral_differences(self):
        spec = example()
        outside = access(spec)
        spec.update(side='internal', shoulder_diameter=[24, 24])
        spec['groove']['diameter'] = [33.98, 34.02]
        spec['envelope']['diameter'] = [33.3, 33.4]
        inside = access(spec)
        self.assertTrue(inside['feasible'])
        for k in ('depth', 'shoulder_depth', 'radial_clearance', 'near', 'far'):
            self.assertEqual(inside[k], outside[k])
        spec['side'] = 'external'
        self.assertFalse(access(spec)['feasible'])

    def test_near_wall_reference_cancels_actual_wall_position(self):
        spec = example()
        g = spec['groove']
        g['near_wall'] = [18.8, 19.2]
        g.pop('far_wall')
        spec['envelope'].update(origin='near_wall', at=[2.35, 2.65])
        row = access(spec)
        self.assertEqual(row['far_wall'], ['22.7', '23.3'])
        self.assertEqual(row['near']['distance'], ['2.35', '2.65'])
        self.assertEqual(row['far']['distance'], ['1.25', '1.75'])
        spec['envelope'].update(origin='entry', at=[21.15, 21.85])
        row = access(spec)
        self.assertEqual(row['near']['distance'], ['1.95', '3.05'])
        self.assertEqual(row['far']['distance'], ['0.85', '2.15'])
        self.assertTrue(row['far']['wall_clear'])
        self.assertFalse(row['far']['clear'])

    def test_padded_quadrant_exact_tangency(self):
        spec = example()
        spec['envelope'].update(origin='near_wall', at=[1.1, 1.1], diameter=[26.62, 26.62])
        out = access(spec)
        self.assertTrue(out['feasible'])
        self.assertEqual(out['near']['gap_lower'], '0.2')
        for change in (dict(back='0.800000000000000001'),
                       dict(diameter=['26.619999999999999999', 26.62])):
            cp = deepcopy(spec)
            cp['envelope'].update(change)
            fail = access(cp)
            self.assertTrue(fail['near']['wall_clear'])
            self.assertFalse(fail['near']['clear'])
            self.assertEqual(fail['status'], 'hold')
            self.assertIn('近壁', fail['reason'])

    def test_zero_requested_gap_still_rejects_contact(self):
        spec = example()
        spec.update(side_gap=0, radial_gap=0)
        spec['envelope'].update(origin='near_wall', at=[0.9, 0.9], diameter=[26.42, 26.42])
        self.assertFalse(access(spec)['near']['clear'])
        spec['groove']['near_radius'] = [0, 0]
        self.assertTrue(access(spec)['feasible'])
        spec['envelope']['back'] = 0.9
        self.assertFalse(access(spec)['near']['clear'])
        spec['envelope'].update(back=0, diameter=[26.02, 26.02])
        self.assertIn('径向', access(spec)['reason'])

    def test_diameter_conflict_and_axial_overrun_are_both_reported(self):
        spec = example()
        spec['groove']['diameter'] = [29, 29]
        spec['envelope']['at'] = [0, 0]
        result = access(spec)
        self.assertFalse(result['depth_within'])
        self.assertEqual(result['depth'], ['0.5', '0.5'])
        self.assertFalse(result['far']['checked'])
        self.assertFalse(result['far']['wall_clear'])
        for issue in ('单边槽深', '径向净距', '远壁'):
            self.assertIn(issue, result['reason'])

    def test_required_profile_and_complete_length_are_independent(self):
        spec = example()
        spec['full_thread']['minimum'] = '17.40000001'
        out = access(spec)
        self.assertIn('完整牙', out['reason'])
        self.assertTrue(out['depth_within'])
        spec['full_thread']['entry_loss'] = [23, 24]
        self.assertEqual(access(spec)['full_thread']['available'], ['0', '0'])
        spec.pop('full_thread')
        spec['groove'].pop('required_depth')
        out = access(spec)
        self.assertTrue(out['feasible'])
        self.assertNotIn('full_thread', out)
        self.assertNotIn('depth_within', out)
        spec['envelope']['diameter'] = [29, 30]
        self.assertIn('切入', access(spec)['reason'])

    def test_impossible_section(self):
        for change in (dict(near_radius=[1, 2]), dict(far_radius=[0, 5]),
                       dict(width=[1.3, 4.1])):
            spec = example()
            spec['groove'].update(change)
            self.assertIn('槽根圆角', access(spec)['reason'])

    def test_reject_ambiguous_inputs(self):
        for key, values in (
                (None, dict(side='taper')), (None, dict(units='in')),
                (None, dict(side_gap=-0.1)), ('groove', dict(near_wall=[19, 19])),
                ('groove', dict(far_wall=[4, 19])), ('groove', dict(near_radius=[-1, 0])),
                ('groove', dict(width=[4, 3])), ('envelope', dict(origin='nominal')),
                ('envelope', dict(forward=True)), ('envelope', dict(back=-0.01)),
                ('full_thread', dict(minimum=0)), ('full_thread', dict(entry_loss=[-1, 0])),
                (None, dict(default_depth=1)), (None, dict(approved=True))):
            spec = example()
            (spec if key is None else spec[key]).update(values)
            with self.subTest(values=values), self.assertRaises(ValueError):
                access(spec)
        spec = example()
        spec['groove'].pop('far_wall')
        with self.assertRaises(ValueError):
            access(spec)
