"""Independent checks of tangent readings for two parallel holes (synthetic, mm)."""
from copy import deepcopy
from itertools import combinations
from unittest import TestCase

from process_recheck import recheck


def direct(**readings):
    return dict(method='hole_spacing', features=['a', 'b'], direction='centerline', units='mm',
                diameters={'a': [8, 8], 'b': [14, 14]}, readings=readings, target=[44.98, 45.02])


def loose(**readings):
    obj = direct(**readings)
    return dict(obj, diameters={'a': [8.012]*2, 'b': [14.016]*2}, pins=obj['diameters'], seating='unchanged')


class HoleSpacingTests(TestCase):
    def test_two_unequal_diameters_from_different_sides(self):
        # Tangent coordinates along the measurement axis are -4, 4, 38, 52.
        readings = dict(outside=[56]*2, inside=[34]*2, negative_edges=[42]*2, positive_edges=[48]*2)
        for n in range(1, 5):
            for selection in combinations(readings, n):
                a = direct(**{k: readings[k] for k in selection})
                copy = deepcopy(a)
                out = recheck(a)
                self.assertEqual(out['closed'], ['45', '45'])
                self.assertEqual(out['status'], 'review_only')
                self.assertFalse(out['released'] or out['contact_verified'])
                self.assertEqual(copy, a)

    def test_two_spans_need_no_guessed_individual_diameters(self):
        p = direct(outside=[55.998, 56.004], inside=[33.998, 34.006])
        del p['diameters']
        out = recheck(p)
        self.assertEqual(out['diameter_sum'], ['21.992', '22.006'])
        self.assertEqual(out['closed'], ['44.998', '45.005'])
        self.assertNotIn('diameters', out)
        with self.assertRaises(ValueError):
            recheck(dict(p, readings={'outside': [56, 56]}))
        with self.assertRaises(ValueError):
            recheck(dict(p, readings={'outside': [31, 35], 'inside': [32, 33]}))

    def test_target_is_never_used_as_a_reading(self):
        p = direct(outside=[56.02, 56.02])
        self.assertEqual(recheck(p)['finding'], 'within_target')
        partial = recheck(direct(outside=[56.02, 56.03]))
        self.assertEqual(partial['closed'], ['45.02', '45.03'])
        self.assertEqual(partial['finding'], 'remeasure')
        self.assertEqual(partial['status'], 'hold')
        far = recheck(direct(outside=['56.020000000000000001', 56.03]))
        self.assertEqual(far['finding'], 'outside_target')
        self.assertEqual(far['status'], 'hold')

    def test_differences_share_one_set_of_edges(self):
        p = direct(outside=[56]*2, inside=[34]*2)
        p['diameters'] = {'a': [7, 9], 'b': [13, 15]}
        self.assertEqual(recheck(p)['closed'], ['45', '45'])
        # Same-side readings agree with one another, but require a different sum.
        p['readings'].update(positive_edges=[48, 48], negative_edges=[42.1, 42.1])
        r = recheck(p)
        self.assertEqual(r['finding'], 'inconsistent_readings')
        self.assertNotIn('closed', r)
        self.assertEqual(r['status'], 'hold')

    def test_individual_diameters_must_match_all_spans(self):
        p = direct(positive_edges=[48.1]*2, negative_edges=[41.9]*2)
        self.assertEqual(recheck(p)['finding'], 'inconsistent_readings')
        p['diameters'] = dict(a=[7.9, 8], b=[14, 14.1])
        self.assertEqual(recheck(p)['closed'], ['45', '45'])

    def test_measured_pin_spacing_does_not_imply_hole_spacing(self):
        p = loose(outside=[56, 56])
        p['target'] = [44.99, 45.01]
        r = recheck(p)
        self.assertEqual(r['measurements']['joint']['pin_spacing'], ['45', '45'])
        self.assertEqual(r['radial_play_upper'], dict(a='0.006', b='0.008'))
        self.assertEqual(r['closed'], ['44.986', '45.014'])
        self.assertEqual(r['finding'], 'remeasure')
        p['pins'] = dict(a=[8.01]*2, b=[14.01]*2)
        p['readings'] = dict(outside=[56.01]*2)
        self.assertEqual(recheck(p)['closed'], ['44.996', '45.004'])
        self.assertEqual(recheck(p)['finding'], 'within_target')

    def test_shared_pin_diameter_cancels_in_one_limit_only(self):
        p = loose(outside=[56]*2)
        p['pins'] = dict(a=[7.99, 8], b=[13.99, 14])
        p['diameters'] = dict(a=[8, 8.02], b=[14, 14.02])
        self.assertEqual(recheck(p)['closed'], ['44.98', '45.04'])
        p['readings'] = dict(inside=[34]*2)
        self.assertEqual(recheck(p)['closed'], ['44.96', '45.02'])
        p['readings']['outside'] = [56]*2
        self.assertEqual(recheck(p)['closed'], ['44.98', '45.02'])
        self.assertEqual(recheck(p)['status'], 'review_only')

    def test_repositioned_pins_do_not_imply_identical_centers(self):
        p = loose(outside=[55.998, 56.002], inside=[34.02]*2)
        self.assertEqual(recheck(p)['finding'], 'inconsistent_readings')
        p['seating'] = 'repositioned'
        r = recheck(p)
        self.assertEqual(r['closed'], ['45.006', '45.016'])
        self.assertEqual(set(r['measurements']), {'outside', 'inside'})
        self.assertEqual(r['measurements']['inside']['pin_spacing'], ['45.02']*2)
        p['readings']['inside'] = [34.04]*2
        self.assertEqual(recheck(p)['finding'], 'inconsistent_readings')

    def test_direction_and_feature_order_are_explicit(self):
        p = direct(negative_edges=[42, 42])
        p['direction'] = '-Y'
        r = recheck(p)
        self.assertEqual(r['direction'], '-Y')
        self.assertEqual(r['closed'], ['45', '45'])
        p['features'].reverse()
        self.assertEqual(recheck(p)['closed'], ['39', '39'])

    def test_unverified_separation_cannot_pass(self):
        for f in (direct, loose):
            p = f(outside=[21.95, 22.04])
            p['target'] = [10, 12]
            self.assertEqual(recheck(p)['status'], 'hold')
            self.assertEqual(recheck(p)['finding'], 'remeasure')

    def test_schema_and_fit_are_verified(self):
        p = loose(outside=[56, 56])
        for key in list(p):
            with self.subTest(key=key), self.assertRaises(ValueError):
                recheck({k: v for k, v in p.items() if k != key})
        for patch in [dict(units='in'), dict(direction='X'), dict(features=['a','a']),
                      dict(features=['b', []]), dict(seating='centered'), dict(readings={}),
                      dict(diameters=dict(a=[8, 8])), dict(pins=dict(a=[8, 8.013], b=[14]*2)),
                      dict(pins={'a': [8]*2, 'c': [14]*2}), dict(readings=dict(same=[45, 45])),
                      dict(readings=dict(inside=[0, 1])), dict(target=[43, 42]), dict(dummy=True)]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                recheck({**p, **patch})
