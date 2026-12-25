from math import pi
from unittest import TestCase
from dimension_evidence import check


def gear(**extra):
    return dict(dict(id='slide',kind='rack_pinion',profile='standard_spur_rack_20',
                     teeth=20,module_mm=2.5),**extra)


def mounted(**extra):
    return gear(axis=[0,0,1],radial=[0,1,0],travel_dir=[1,0,0],**extra)


class Rack(TestCase):
    def test_magnitude_example_and_reverse(self):
        a=check(gear(travel_mm=900))
        self.assertFalse(a['issues'])
        self.assertFalse(a['direction_known'])
        self.assertAlmostEqual(a['turns'],5.7295779513)
        b=check(gear(rotation_deg=a['rotation_deg']))
        self.assertAlmostEqual(b['travel_mm'],900)
        self.assertRaises(ValueError,check,gear(travel_mm=-7))

    def test_count_and_tip_define_reference_not_contact_on_outside(self):
        x=gear(teeth=52,tip_diameter_mm=108,travel_mm=1307)
        del x['module_mm']
        r=check(x)
        self.assertEqual((r['module_mm'],r['pitch_diameter_mm']),(2,104))
        self.assertAlmostEqual(r['turns'],4.000298281)
        self.assertIn('rack_tip_conflict',check(dict(x,module_mm=3))['issues'])

    def test_moving_to_other_flank_and_cumulative_rotation(self):
        x=mounted(rotation_deg=810,rpm=2)
        a,b=check(x),check(dict(x,radial=[0,-2,0]))
        self.assertEqual(a['turns'],2.25)
        self.assertAlmostEqual(a['travel_mm'],-112.5*pi)
        self.assertAlmostEqual(b['travel_mm'],112.5*pi)
        self.assertAlmostEqual(a['speed_mm_min'],-100*pi)
        self.assertRaises(ValueError,check,dict(x,radial=[1,0,0]))
        self.assertIn('rolling_motion_conflict',check(dict(x,travel_mm=7))['issues'])

    def test_reindex_is_not_a_drive_motion(self):
        x=mounted(lever=dict(change_deg=90,clamp='reset'))
        self.assertNotIn('travel_mm',check(x))
        r=check(dict(x,travel_mm=2.5*pi))
        self.assertAlmostEqual(r['rotation_deg'],-18)
        self.assertAlmostEqual(r['lever_reindex_deg'],108)
        x['lever']['clamp']='locked'
        self.assertIn('locked_lever_conflict',check(dict(x,travel_mm=2.5*pi))['issues'])
        x['lever']['clamp']='unknown'
        self.assertIn('clamp_state_unknown',check(x)['issues'])
        self.assertNotIn('travel_mm',check(x))

    def test_limits_and_start(self):
        x=mounted(lever=dict(change_deg=180,clamp='locked'),
                  limits=dict(start_mm=24,low_mm=10,high_mm=32))
        a=check(x)
        self.assertIn('rack_end_outside',a['issues'])
        self.assertAlmostEqual(a['end_mm'],24-25*pi)
        x['lever']['change_deg']=a['available_rotation_deg'][1]
        b=check(x)
        self.assertFalse(b['issues'])
        self.assertAlmostEqual(b['end_mm'],10)
        x['limits']['start_mm']=35
        self.assertIn('rack_start_outside',check(x)['issues'])

    def test_annotation_uses_unrounded_pitch_and_intervals(self):
        x=gear(module_mm=1,spacing=dict(intervals=25,pitch_mm=3.14,
                     span_mm=78.50,display_step_mm=.01,centers=26))
        a=check(x)
        self.assertEqual(a['issues'],['repeated_rounded_pitch'])
        self.assertAlmostEqual(a['span_mm'],25*pi)
        x['spacing'].update(span_mm=78.54)
        self.assertFalse(check(x)['issues'])
        x['spacing'].update(span_mm=80,centers=25,pitch_mm=3.2)
        self.assertEqual(check(x)['issues'],
                         ['rack_interval_count','rack_pitch_mismatch','rack_span_mismatch'])

    def test_small_pinion_remains_as_given(self):
        r=check(mounted(module_mm=2,teeth=12,height_to_pitch_mm=10))
        self.assertIn('gear_review_undercut',r['issues'])
        self.assertEqual([r[k] for k in ('pitch_diameter_mm','tip_diameter_mm',
                                         'root_diameter_mm','center_height_mm')],[24,28,19,22])
        self.assertNotIn('per_turn_mm',check(gear(profile='unknown')))
