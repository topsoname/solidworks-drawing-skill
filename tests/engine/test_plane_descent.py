"""Read point glyphs by their centres and keep the first finite edge."""
import copy
import unittest
from math import dist, sqrt
from dimension_evidence import check
from plane_projection import evaluate,diagram


def mark(x,y):
    return dict(rim=[[x+1,y],[x,y-1],[x-1,y],[x,y+1]],tip=[x,y+1],error=.03)


def ramp(loop=None,point=(4,2,12)):
    def pair(x,y,z):return dict(front=[x,z],plan=[x,y])
    if loop is None:loop=[(0,0),(10,0),(10,8),(0,8)]
    pts={chr(65+i):pair(x,y,8-y)for i,(x,y)in enumerate(loop)}
    return dict(kind='plane_projection',id='roll',plane=list(pts),
                points=dict(pts,Q=pair(*point)),descent=dict(origin='Q'))


class Roll(unittest.TestCase):
    def test_tips_are_not_points(self):
        data=ramp()
        data['points']['Q']=dict(front=mark(4,12),plan=mark(4,2))
        job=copy.deepcopy(data)
        r=check(job)
        self.assertEqual(r['issues'],[])
        self.assertEqual(r['markers']['Q']['plan']['used'],'rim_center')
        self.assertEqual(job,data)
        self.assertLess(dist(r['hit_mm'],(4,2,6)),1.e-8)
        self.assertLess(dist(r['end_mm'],(4,8,0)),1.e-8)
        self.assertAlmostEqual(r['travel_mm'],6*sqrt(2))
        self.assertEqual(r['exit_edge'],['C','D'])
        self.assertEqual(r['end_domain'],'boundary')
        self.assertIn('Q1',diagram(job,r))

    def test_horizontal_target_inside_slope(self):
        job=ramp()
        job['descent']['target_z_mm']=2.
        r=evaluate(job)
        self.assertEqual(r['end_domain'],'inside')
        self.assertAlmostEqual(r['end_projection']['plan'][1],6.)
        self.assertAlmostEqual(r['slope_deg'],45.)
        job['plane'].reverse()
        self.assertLess(dist(r['end_mm'],evaluate(job)['end_mm']),1.e-8)

    def test_concavity_masks_a_lower_landing(self):
        job=ramp([(0,0),(10,0),(10,3),(1,3),(1,6),(10,6),(10,8),(0,8)])
        r=evaluate(job)
        self.assertIn('side_before_target',r['issues'])
        self.assertEqual(r['exit_edge'],['C','D'])
        self.assertNotIn('end_mm',r)
        self.assertIsNone(diagram(job,r))

    def test_not_a_complete_circle_or_projector(self):
        job=ramp()
        for glyph,why in [(dict(mark(4,12),tip=[5,12]),'oblique_tip'),
                          (dict(mark(4,12),tip=[4,14]),'unrelated_tip'),
                          (dict(mark(4,12),error=.33),'unresolved_circle'),
                          (dict(mark(4,12),rim=[[1,3],[1,4],[1,5],[1,6]]),'incomplete_rim')]:
            job['points']['Q']['front']=glyph
            r=evaluate(job)
            self.assertIn('Q:front:'+why,r['issues'])
            self.assertNotIn('hit_mm',r)
            self.assertIsNone(diagram(job,r))

    def test_rotated_mark_and_projector(self):
        v=mark(8,7)
        v['tip']=[9,7]
        job=dict(kind='projectors',id='base',axis=[[0,0],[0,1]],y_down=True,
                 mm_per_unit=2,points={'H':dict(front=v,plan=[-3,7])})
        self.assertEqual(check(job)['points']['H']['xyz_mm'],[14,-6,16])

    def test_boundaries_and_drop_direction(self):
        for pt,why in [((4,2,3),'no_vertical_drop'),((0,4,9),'drop_boundary'),((12,4,8),'drop_outside')]:
            self.assertIn(why,evaluate(ramp(point=pt))['issues'])
        job=ramp()
        for name in job['plane']:job['points'][name]['front'][1]=1
        self.assertIn('horizontal_plane',evaluate(job)['issues'])
