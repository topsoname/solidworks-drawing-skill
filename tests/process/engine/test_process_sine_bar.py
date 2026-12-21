"""Independent sine-bar fixtures. No source problem dimensions are needed."""
from fractions import Fraction
from unittest import TestCase

from process_fitting import fit


def setting(ref, **kw):
    return dict(method='sine_bar', reference=ref, roller_spacing_mm=[130, 130], **kw)


class SineBarTests(TestCase):
    def test_same_ratio_is_three_different_settings(self):
        g = fit(setting('cone_generator', taper_ratio=[2, 5]))
        self.assertEqual(g['height_difference_mm'], ['50', '50'])
        self.assertEqual(g['diameter_taper'], ['0.4', '0.4'])
        self.assertFalse(g['contact_verified'] or g['released'])
        self.assertNotIn('within_height_budget', g)
        a = fit(setting('cone_axis', taper_ratio=[2, 5]))
        p = fit(setting('plane_slope', slope_ratio=[2, 5]))
        self.assertEqual(a['height_difference_mm'], ['25.495097567963', '25.495097567964'])
        self.assertEqual(p['height_difference_mm'], ['48.280787926033', '48.280787926034'])

    def test_diameters_use_extremes_and_axial_length(self):
        data = setting('cone_generator', large_diameter_mm=[39, 40], small_diameter_mm=[16, 17],
                       axial_length_mm=[60, 66])
        data['roller_spacing_mm'] = [111, 130]
        result = fit(data)
        self.assertEqual(result['diameter_taper'], ['1/3', '0.4'])
        self.assertEqual(result['height_difference_mm'], ['36', '50'])
        data.update(stack_difference_mm=[43, 43], max_error_mm=7)
        self.assertTrue(fit(data)['within_height_budget'])
        data['max_error_mm'] = '6.999999999999999999'
        self.assertEqual(fit(data)['status'], 'hold')

    def test_supports_are_compared_by_signed_difference(self):
        data = setting('plane_slope', slope_ratio=[3, 4], stack_difference_mm=[77.995, 78.002])
        result = fit(data)
        self.assertEqual(result['height_difference_mm'], ['78', '78'])
        self.assertEqual(result['stack_error_mm'], ['-0.005', '0.002'])
        self.assertNotIn('within_height_budget', result)
        self.assertTrue(fit(dict(data, max_error_mm=.005))['within_height_budget'])
        self.assertFalse(fit(dict(data, max_error_mm=.004))['within_height_budget'])

    def test_rounded_boundary_does_not_decide(self):
        data = setting('cone_generator', taper_ratio=[2, 7], stack_difference_mm=[35, 35])
        # sin(2 atan(1/7)) = 7/25, giving exactly 36.4 mm.
        self.assertTrue(fit(dict(data, max_error_mm='1.4'))['within_height_budget'])
        self.assertEqual(fit(dict(data, max_error_mm='1.399999999999999999'))['status'], 'hold')
        data.update(taper_ratio=[2, 3], stack_difference_mm=[78, 78], max_error_mm=0)
        self.assertEqual(fit(data)['status'], 'review_only')
        data.update(taper_ratio=[2, 6], stack_difference_mm=['42.162162162162']*2)
        self.assertEqual(fit(data)['status'], 'hold')
        data.update(stack_difference_mm=['42.162162162163']*2)
        self.assertEqual(fit(data)['status'], 'hold')

    def test_setting_in_degrees_uses_sine_and_independent_limits(self):
        data = setting('setting_angle', angle_deg=[30, 30], stack_difference_mm=[65, 65], max_error_mm=0)
        self.assertTrue(fit(data)['within_height_budget'])
        data.update(angle_deg=[0, 30], roller_spacing_mm=[129, 132])
        self.assertEqual(fit(data)['height_difference_mm'], ['0', '66'])
        self.assertEqual(fit(data)['stack_error_mm'], ['-1', '65'])
        self.assertEqual(fit(data)['status'], 'hold')

    def test_non_cardinal_setting_and_near_vertical(self):
        data = setting('setting_angle', angle_deg=[37, 37])
        self.assertEqual(fit(data)['height_difference_mm'], ['78.235953009766', '78.235953009767'])
        data.update(angle_deg=['89.999999999999999999']*2)
        lo, hi = map(Fraction, fit(data)['height_difference_mm'])
        self.assertLess(lo, 130)
        self.assertEqual(hi, 130)

    def test_no_guessing_reference_support_or_convention(self):
        base = setting('cone_axis', taper_ratio=[2, 5])
        for change in (dict(reference=None), dict(reference='vee_block'), dict(reference='plane_slope'),
                       dict(angle_deg=[1, 2]), dict(large_diameter_mm=[8, 8]), dict(taper_ratio=[1, 0]),
                       dict(roller_spacing_mm=[0, 1]), dict(stack_difference_mm=[-1, 5]),
                       dict(stack_difference_mm=[1, 130]), dict(max_error_mm=.1),
                       dict(stack_difference_mm=[1, 1], max_error_mm=-1), dict(taper_ratio=[True, 5])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                fit(dict(base, **change))
        del base['reference']
        with self.assertRaises(ValueError):
            fit(base)

    def test_range_depends_on_actual_setting_not_axial_half_angle(self):
        for a in ([90, 90], [10, 2], [-2, 2]):
            with self.assertRaises(ValueError):
                fit(setting('setting_angle', angle_deg=a))
        with self.assertRaises(ValueError):
            fit(setting('cone_generator', taper_ratio=[2, 1]))
        self.assertEqual(fit(setting('cone_axis', taper_ratio=[2, 1]))['height_difference_mm'],
                         fit(setting('setting_angle', angle_deg=[45, 45]))['height_difference_mm'])
        with self.assertRaises(ValueError):
            fit(setting('cone_axis', large_diameter_mm=[20, 25], small_diameter_mm=[19, 20],
                        axial_length_mm=[10, 10]))
