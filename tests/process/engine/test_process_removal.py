"""Compare actual one-sided stock with the independently specified center shift."""
from copy import deepcopy
from math import hypot
from unittest import TestCase

from process_compare import compare
from process_route import review
from process_stage import stage
from .test_process_route import REAM
from .test_process_milling import block, case
from .test_process_stage import bore, plan, plate


def cut(x=.05, limit=.05, method='bore'):
    d = plan()
    step = dict(method=method, feature='h', entry='top', diameter=[10, 10.1],
                xy=[x, 0], max_offset=limit)
    d['operations'][1]['steps'] = [step]
    return d


def proof(d, x, y=0):
    end = bore(5.02, x=x)
    end['props'][1] = y
    end['code'][2][1] = y-5.02
    end['code'][2][4] = y+5.02
    return stage(d, 'B', plate(bore(4.87)), plate(end), same_frame=True)


class RemovalTests(TestCase):
    def test_approved_axis_correction_does_not_relax_unplanned_comparison(self):
        d = cut()
        a, b = plate(bore(4.87)), plate(bore(5.02, x=.05))
        old = deepcopy((d, a, b))
        self.assertEqual(compare(a, b, same_frame=True)['status'], 'hold')
        r = stage(d, 'B', a, b, same_frame=True)
        self.assertEqual(r['status'], 'review_only', r.get('reason'))
        self.assertEqual(old, (d, a, b))
        item, = r['geometry']['actual']
        self.assertEqual(item['radial_stock'], ['0.1', '0.2'])
        self.assertEqual(item['radial_offset'], ['0.05', '0.05'])
        self.assertTrue(item['relocated'])
        changes = r['geometry']['cylinders']
        self.assertEqual(changes['added'], [])
        self.assertEqual(changes['changed'][0]['relocated_bore'], 'h')
        self.assertEqual(compare(a, b, same_frame=True)['status'], 'hold')

    def test_no_nearest_hole_or_implicit_shift_by_reaming(self):
        self.assertEqual(proof(cut(), .049)['status'], 'hold')
        self.assertEqual(proof(cut(0, .1), .05)['status'], 'hold')
        d = cut(method='ream')
        self.assertIn('纠偏', review(d)['reason'])
        self.assertEqual(proof(d, .05)['status'], 'hold')

    def test_matching_tolerance_must_not_extend_the_shift_limit(self):
        for method in ('bore', 'ream', 'grind_id'):
            r = proof(cut(0, .00005, method), .0001)
            self.assertIn('实测轴心偏移', r['reason'])
            self.assertNotIn('control', r)
        self.assertEqual(proof(cut(), .0501)['status'], 'hold')
        self.assertEqual(proof(cut(), .05, .0001)['status'], 'hold')

    def test_eccentricity_is_a_vector_and_stock_is_not_diametral(self):
        d = cut(.04, .05)
        d['operations'][1]['steps'][0]['xy'][1] = -.03
        r = proof(d, .04, -.03)
        actual, = r['geometry']['actual']
        self.assertEqual(actual['center_shift'], ['0.04', '-0.03'])
        self.assertEqual(actual['radius_change'], '0.15')
        self.assertEqual(actual['radial_stock'], ['0.1', '0.2'])
        self.assertEqual(proof(d, .04, -.0301)['status'], 'hold')

    def test_irrational_offset_is_rounded_outwards_only_for_display(self):
        d = cut(.03, .05)
        d['operations'][1]['steps'][0]['xy'][1] = .03
        actual, = proof(d, .03, .03)['geometry']['actual']
        lo, hi = map(float, actual['radial_stock'])
        r = hypot(.03, .03)
        self.assertLessEqual(lo, .15-r)
        self.assertGreaterEqual(hi, .15+r)
        self.assertLess(hi-lo-2*r, 1e-11)

    def test_multiple_cuts_are_labeled_as_endpoint_evidence_only(self):
        d = cut(0, .03)
        d['operations'][1]['steps'][0]['diameter'] = [9.89, 9.91]
        d['operations'][1]['steps'].append(dict(REAM, diameter=[10, 10.1]))
        r = proof(d, 0)
        actual, = r['geometry']['actual']
        self.assertEqual(actual['evidence'], 'endpoints_only')
        self.assertEqual(actual['radial_stock'], ['0.15', '0.15'])
        d['operations'][0]['steps'].append(REAM)
        r = stage(d, 'A', plate(), plate(bore(5)), same_frame=True)
        self.assertEqual(r['geometry']['actual'][0]['evidence'], 'no_intermediate_scan')

    def test_two_corrections_do_not_depend_on_enumeration_order(self):
        d = cut()
        clone = deepcopy(d['operations'][0]['steps'][0])
        clone.update(feature='p', xy=[15, 0])
        d['operations'][0]['steps'].append(clone)
        d['operations'][1]['steps'].append(dict(d['operations'][1]['steps'][0], feature='p', xy=[14.96, 0]))
        a = plate(bore(4.87), bore(4.87, x=15))
        b = plate(bore(5.02, x=14.96), bore(5.02, x=.05))
        result = stage(d, 'B', a, b, same_frame=True)
        self.assertEqual(result['status'], 'review_only', result.get('reason'))
        self.assertEqual([r['relocated_bore'] for r in result['geometry']['cylinders']['changed']],
                         ['h', 'p'])
        extra = plate(bore(5.02, x=14.96), bore(5.02, x=.05), bore(5.02, x=20))
        self.assertEqual(stage(d, 'B', a, extra, same_frame=True)['status'], 'hold')

    def test_scan_may_not_claim_shift_when_centers_coincide_or_move_backwards(self):
        for x in [0, -.0001]:
            r = proof(cut(.0001, .0002), x)
            self.assertIn('指定方向', r['reason'])

    def test_face_stock_uses_actual_cut_direction(self):
        for sign in [-1, 1]:
            d = case()
            if sign < 0:
                d['planes'].update(rest='+Z', face='-Z')
            a = block()
            b = block((120, 80, 36.01), (0, 0, 3.99 if sign < 0 else 0))
            r = stage(d, 'mill', a, b, same_frame=True)
            self.assertEqual(r['status'], 'review_only', r.get('reason'))
            self.assertEqual(r['geometry']['actual'][0]['stock'], '3.99')
