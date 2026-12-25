"""A bushing belongs to the specific cut, not every operation on the same opening."""
from copy import deepcopy
from fractions import Fraction
from unittest import TestCase

from process_route import review
from .test_process_route import drill, op, route, FACE

# Diametral limits in mm. These are deliberately synthetic manufacturing inputs.
GUIDE = dict(bushing_id=[9.813, 9.828], guided_diameter=[9.778, 9.8],
             bearing_length=[16, 16], stand_off=[6, 6])


def guided(step=None, height=(20, 20)):
    step = step or drill()
    step['guide'] = deepcopy(GUIDE)
    data = route(op('guide', step))
    data['stock']['top']['size'] = list(height)
    data['planes'] = dict(top='+Z', base='-Z')
    return data


def details(d):
    row = review(d)
    if row['status'] != 'review_only':
        raise AssertionError(row.get('reason'))
    return row['operations'][-1]['changes'][-1]['guide']


class GuideTests(TestCase):
    def test_uses_exit_not_midpoint_and_preserves_diametral_clearance(self):
        d = guided()
        saved = deepcopy(d)
        data = details(d)
        self.assertEqual(data['diametral_clearance'], ['0.013', '0.05'])
        self.assertEqual(data['radial_offset'], dict(entry='0.04375', midpoint='0.075', end='0.10625'))
        self.assertEqual(data['end_reversal_span'], '0.2125')
        self.assertEqual(data['axis_drift'], '0.0625')
        self.assertEqual(data['max_slope'], '0.003125')
        self.assertEqual(data['end_at'], 'exit')
        self.assertEqual(d, saved)

    def test_reaming_uses_its_own_tool_and_effective_guide_length(self):
        d = guided(height=(18, 18))
        ream = dict(method='ream', feature='h', entry='top', diameter=[10, 10.02], max_offset=.02,
                    guide=dict(bushing_id=[10.015, 10.03], guided_diameter=[10.002, 10.013],
                               bearing_length=[48, 48], stand_off=[12, 12]))
        d['operations'][0]['steps'].append(ream)
        steps = review(d)['operations'][0]['changes']
        self.assertEqual(steps[0]['guide']['radial_offset']['end'], '0.1')
        self.assertEqual(steps[1]['guide']['radial_offset'],
                         dict(entry='0.021', midpoint='0.02625', end='0.0315'))
        self.assertEqual(steps[1]['guide']['axis_drift'], '0.0105')
        self.assertEqual(steps[1]['guide']['max_slope'], '7/12000')

    def test_blind_uses_full_diameter_not_apex_or_opposite_face(self):
        data = guided(drill(end='blind', depth=[5.95, 6], point_angle=[118, 119]))
        del data['planes']
        result = details(data)
        self.assertEqual(result['end_at'], 'full_diameter')
        self.assertEqual(result['axial_span'], ['5.95', '6'])
        self.assertEqual(result['radial_offset']['end'], '0.0625')

    def test_uses_current_thickness_and_largest_chip_gap(self):
        d = guided(height=(31, 31.2))
        spec = d['operations'][0]['steps'][0]['guide']
        spec.update(bearing_length=[16, 17], stand_off=[5.2, 6])
        d['operations'].insert(0, op('face', FACE))
        guide = details(d)
        self.assertEqual(guide['axial_span'], ['30', '30.05'])
        self.assertEqual(guide['radial_offset']['end'], '0.13765625')

    def test_limiting_length_is_maximum_of_both_constraints(self):
        d = guided()
        spec = d['operations'][0]['steps'][0]['guide']
        spec.update(max_end_offset=.10625, max_axis_drift=.07)
        self.assertEqual(details(d)['limits']['required_bearing_length'], '16')
        spec['max_axis_drift'] = .05
        self.assertIn('20 mm', review(d)['reason'])
        spec.update(bearing_length=[20, 21])
        self.assertEqual(details(d)['limits']['required_bearing_length'], '20')
        spec.update(max_end_offset=.025)
        self.assertIn('无法满足', review(d)['reason'])

    def test_sweep_boundary_by_measuring_a_line_through_both_end_clearances(self):
        # Independent construction. Extend the actual line between the two contact points.
        for bearing in (8, 16, 24, 35):
            for stand in (0, 6, 12):
                for extent in (8, 20, 25):
                    d = guided(height=(extent, extent))
                    spec = d['operations'][0]['steps'][0]['guide']
                    spec.update(stand_off=[0, stand], bearing_length=[bearing, bearing+1])
                    result = details(d)
                    radius = Fraction(1, 40)
                    upper, lower = -(bearing+stand), -stand
                    far = -radius + (extent-upper)*2*radius/(lower-upper)
                    self.assertEqual(Fraction(result['radial_offset']['end']), far)

    def test_unconfirmed_interference_wrong_method_and_incomplete_inputs(self):
        for change in (dict(stand_off=[-1, 4]), dict(bearing_length=[0, 12]),
                       dict(guided_diameter=[9.8, 9.813]), dict(stand_off=4),
                       dict(bushing_id=[9.7, 9.9]), dict(max_end_offset=True),
                       dict(max_axis_drift=0), dict(overtravel=5)):
            d = guided()
            d['operations'][0]['steps'][0]['guide'].update(change)
            self.assertEqual(review(d)['status'], 'hold', change)
        d = guided()
        del d['planes']
        self.assertIn('背面距离', review(d)['reason'])
        d = guided()
        d['operations'][0]['steps'][0] = dict(FACE, guide=GUIDE, size=[19, 19])
        self.assertIn('仅钻孔与铰孔', review(d)['reason'])
