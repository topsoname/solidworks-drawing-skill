"""Synthetic contours only. No documents or workstation are needed."""
from unittest import TestCase

from process_rough_contour import trace
from process_turning_scope import inspect, small_step_checks
from rough_profile_cases import solid


def paired(h):
    return trace(solid([(0,27),(12,27),(12,35),(40,35),(40,23),(40+h,23),
                        (40+h,12),(6,12),(6,12+h),(0,12+h),(0,27)]))


class SmallSteps(TestCase):
    def test_side_limit_applies_at_and_below(self):
        for h in (1.5,2,2.0001,2.25,2.3,2.3001,2.6):
            q=paired(h)
            items=list(small_step_checks(q,2.3))
            if h>2.3:
                self.assertEqual(items,[])
                continue
            a,b=sorted(items,key=lambda r:r['kind'])
            self.assertEqual(a['kind'],'shallow_axial_step')
            self.assertAlmostEqual(a['retain_station_mm'],40+h)
            self.assertEqual(b['kind'],'shallow_radial_step')
            self.assertAlmostEqual(b['retain_diameter_mm'],24)
            for r in items:
                self.assertAlmostEqual(r['height_mm'],h)

    def test_flipped_shoulder_and_shallow_outer_diameter(self):
        q=trace(solid([(0,0),(0,15),(2,15),(2,21),(19,21),(19,20),(40,20),(40,0)]))
        a,b=sorted(small_step_checks(q,2.3),key=lambda r:r['kind'])
        self.assertEqual(a['retain_station_mm'],0)
        self.assertEqual(b['retain_diameter_mm'],42)

    def test_clearance_is_distinct_from_stock_and_not_applied_to_thickness_or_groove_width(self):
        for pts in ([(0,0),(0,20),(2,20),(2,0)],
                    [(0,0),(0,20),(9,20),(9,15),(11,15),(11,20),(25,20),(25,0)]):
            self.assertFalse(list(small_step_checks(trace(solid(pts)),2.3)))
        route=dict(outer_mm=[54,70,46])
        self.assertTrue(inspect(paired(2),route,{})['complete'])
        route.update(defer_small_steps_mm=2.3)
        result=inspect(paired(2),route,{})
        self.assertFalse(result['complete'])
        self.assertEqual(len(result['checkpoints']),2)
        clean=trace(solid([(0,27),(12,27),(12,35),(42,35),(42,12),(0,12),(0,27)]))
        self.assertTrue(inspect(clean,dict(outer_mm=[54,70],defer_small_steps_mm=2.3),{})['complete'])
