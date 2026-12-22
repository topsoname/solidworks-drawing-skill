"""The two corners of a slotting insert must clear the exit, even when its center can."""
from copy import deepcopy
from unittest import TestCase

from process_access import access
from process_chain import bounds


def ring():
    return dict(method='keyway_exit', units='mm', basis='example',
                slot=dict(bore_diameter=[20, 20], width=[10, 10], across_bore=[22, 22]),
                exit=dict(kind='annular', diameter=[26.6, 26.6], width=[3, 3], max_offset=0,
                          near_radius=[.5, .5], far_radius=[.5, .5], shoulder_diameter=[20, 20]),
                envelope=dict(at=[1.45, 1.55], back=1.15, forward=1.15),
                side_gap=.2, radial_gap=.1)


def opening():
    return dict(ring(), exit=dict(kind='open_bore', diameter=[26.6, 26.6],
                                  near_radius=[.5, .5], max_offset=0))


class KeywayExitTests(TestCase):
    def test_both_root_gaps_at_the_limit(self):
        spec = ring()
        old = deepcopy(spec)
        out = access(spec)
        self.assertEqual(out['status'], 'review_only')
        self.assertEqual(out['slot']['corner_radius'], ['13', '13'])
        self.assertEqual(out['slot']['depth'], ['2', '2'])
        self.assertEqual(out['slot']['axis_to_floor'], ['12', '12'])
        self.assertEqual(out['radial_clearance'], ['0.3', '0.3'])
        self.assertEqual(out['terminal_span'], ['0.3', '2.7'])
        self.assertEqual(out['flat_width'], ['2', '2'])
        for side in ('near', 'far'):
            self.assertEqual(out[side]['wall_gap_lower'], '0.3')
            self.assertEqual(out[side]['gap_lower'], '0.2')
        self.assertFalse(any(out[k] for k in ('approved', 'applied', 'released')))
        self.assertEqual(out, access(spec))
        self.assertEqual(old, spec)

    def test_floor_can_fit_while_both_corners_foul(self):
        spec = opening()
        spec['exit']['diameter'] = [25, 25]
        out = access(spec)
        self.assertEqual(out['center_clearance_lower'], '0.5')
        self.assertEqual(out['radial_clearance'], ['-0.5', '-0.5'])
        self.assertEqual(out['issues'], ['insufficient_corner_clearance'])
        self.assertFalse(out['near']['checked'])
        self.assertFalse(out['feasible'])

    def test_tangency_is_not_clearance(self):
        spec = opening()
        spec.update(radial_gap=0, side_gap=0)
        spec['exit'].update(diameter=[26, 26], near_radius=[0, 0])
        self.assertEqual(access(spec)['status'], 'hold')
        spec['exit']['diameter'] = ['26.0000000000001']*2
        self.assertEqual(access(spec)['status'], 'review_only')
        spec['envelope']['back'] = 1.45
        self.assertEqual(access(spec)['issues'], ['near_wall'])

    def test_root_may_be_the_only_obstruction(self):
        spec = ring()
        spec['exit']['diameter'] = [26.2, 26.2]
        self.assertEqual(access(spec)['issues'], ['near_root', 'far_root'])
        for side in ('near', 'far'):
            spec = ring()
            spec['exit'][side+'_radius'] = [.5, .50001]
            self.assertEqual(access(spec)['issues'], [side+'_root'])

    def test_clearance_depends_on_sweep_at_the_end(self):
        spec = ring()
        spec['envelope']['forward'] = 1.36
        self.assertEqual(access(spec)['issues'], ['far_wall'])
        shared = dict(opening(), envelope=spec['envelope'])
        self.assertNotIn('far', access(shared))
        self.assertEqual(access(shared)['status'], 'review_only')
        spec['envelope'].update(at=[1.4499, 1.55], forward=1.15)
        self.assertEqual(access(spec)['issues'], ['near_root'])

    def test_whole_band_of_floor_and_width(self):
        spec = opening()
        spec['slot'].update(width=[9.99, 10], bore_diameter=[20, 20.1], across_bore=[21.9, 22])
        row = access(spec)['slot']
        self.assertEqual(row['axis_to_floor'], ['11.85', '12'])
        self.assertEqual(row['depth'], ['1.8', '2'])
        lo, hi = bounds(row['corner_radius'])
        self.assertLessEqual(lo*lo, bounds(['11.85', 12])[0]**2+bounds(['4.995', 5])[0]**2)
        self.assertEqual(hi, 13)
        spec['slot']['width'][1] = 10.001
        self.assertEqual(access(spec)['issues'], ['near_root'])

    def test_three_ways_to_locate_the_floor(self):
        for basis, value in (('axis_to_floor', 12), ('depth', 2), ('across_bore', 22)):
            request = opening()
            request['slot'] = dict(width=[10, 10], bore_diameter=[20, 20], **{basis: [value]*2})
            self.assertEqual(access(request)['slot']['corner_radius'], ['13', '13'])
        request['slot'] = dict(width=[10, 10], bore_diameter=[19.9, 20], depth=[2, 2])
        self.assertEqual(access(request)['slot']['axis_to_floor'], ['11.95', '12'])
        self.assertEqual(access(request)['slot']['depth'], ['2', '2'])

    def test_offset_is_charged_once(self):
        spec = ring()
        spec['exit'].update(diameter=[26.8, 26.8], max_offset=.1)
        out = access(spec)
        self.assertEqual(out['radial_clearance'], ['0.3', '0.5'])
        self.assertEqual(out['status'], 'review_only')
        spec['exit']['max_offset'] = .31
        self.assertEqual(access(spec)['issues'], ['insufficient_corner_clearance'])

    def test_inadequate_groove_section(self):
        for name, value, error in [('width', [1, 3], 'no_flat_bottom'),
                                   ('shoulder_diameter', [25, 26], 'invalid_far_wall'),
                                   ('near_radius', [1, 4], 'invalid_near_wall')]:
            request = ring()
            request['exit'][name] = value
            report = access(request)
            self.assertIn(error, report['issues'])
            self.assertFalse(report['near']['checked'])
            self.assertEqual(report['status'], 'hold')

    def test_schema_and_unsupported_profiles(self):
        for section, name, value in [('slot', 'width', [19, 20]), ('slot', 'across_bore', [20, 20]),
                                     ('slot', 'depth', [2, 2]), ('exit', 'kind', 'drill'),
                                     ('exit', 'max_offset', -1), ('exit', 'near_radius', [-1, 0]),
                                     ('envelope', 'back', -1), ('envelope', 'at', [3, 2])]:
            request = ring()
            request[section][name] = value
            with self.subTest(name=name), self.assertRaises(ValueError):
                access(request)
        for invalid in (dict(ring(), basis=''), dict(ring(), units='inch'),
                        dict(ring(), radial_gap=-1), dict(ring(), side_gap=True)):
            with self.assertRaises(ValueError):
                access(invalid)
