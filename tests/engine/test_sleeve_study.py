from unittest import TestCase
from dimension_evidence import check


def exercise(**kwargs):
    return dict(dict(kind='sleeve_study',id='coupling',exercise=True,
                     shaft_mm=18,joint='butt'),**kwargs)


class Sleeve(TestCase):
    def test_unknown_course_does_not_pick_the_answer(self):
        r=check(exercise(compare=dict(od_mm=45)))
        self.assertEqual(r['issues'],['sleeve_proportion_basis'])
        self.assertEqual([(p['od_mm'],p['length_mm']) for p in r['options']],
                         [(45,54),(49,63)])
        self.assertNotIn('od_mm',r)

    def test_match_complete_pair_of_rules(self):
        r=check(exercise(style='length_3',key_run_mm=55,
                         compare=dict(od_mm=45,length_mm=63,key='sunk')))
        self.assertEqual(r['issues'],['sleeve_mismatch:length_mm'])
        self.assertAlmostEqual(r['key_rise_mm'],.55)
        self.assertEqual(r['engagement_mm'],27)
        other=check(exercise(style='length_3_5',key_run_mm=54))
        self.assertEqual(other['issues'],['key_slope_not_given'])

    def test_shoulder_and_saddle_are_distinct(self):
        r=check(exercise(joint='half_lap',compare=dict(key='sunk',bore_mm=18)))
        self.assertEqual(r['issues'],['wrong_key_seat','sleeve_mismatch:bore_mm'])
        self.assertEqual(r['engagement_mm']*2+r['overlap_mm'],r['length_mm'])
        self.assertAlmostEqual(r['bore_mm'],25.2)
        self.assertTrue(r['study_only'])
        self.assertEqual(check(exercise(exercise=False))['issues'],['study_only'])

    def test_do_not_suggest_an_impossible_seat(self):
        r=check(exercise(joint='half_lap',key_height_mm=13,key_width_mm=26))
        self.assertIn('key_width_outside_bore',r['issues'])
        self.assertIn('saddle_key_exceeds_wall',r['issues'])
        self.assertIn('sleeve_joint_profile',check(exercise(style='half_lap'))['issues'])
