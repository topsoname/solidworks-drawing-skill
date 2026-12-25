import math,unittest
from xml.etree import ElementTree as ET
from plane_projection import evaluate,diagram,_direction
from dimension_evidence import check


def p(x,y,z):
    return dict(front=[x,z],plan=[x,y])


def vertical():
    return dict(id='tilt',kind='plane_projection',plane=['C','D','E'],
                points=dict(A=p(2,-1,8),C=p(9,-15,8),D=p(9,4,8),E=p(9,-2,0)),
                angle=dict(start='A',missing='B',front=[10,8],degrees=45))


def mirror():
    return dict(id='beam',kind='plane_projection',plane=['O','U','V','W'],
        points=dict(O=p(0,0,0),U=p(14,0,0),V=p(14,8,0),W=p(0,8,0),
                    S=p(2,4,6),D=p(4,4,4),M=p(11,4,3)),
        ray=dict(origin='S',through='D',target='M',at_target='height'))


class Angle(unittest.TestCase):
    def test_keep_two_signs_even_when_answer_convention_would_select_one(self):
        job=vertical()
        r=check(job)
        self.assertEqual(r['issues'],['ambiguous_side'])
        self.assertEqual([v['region']for v in r['candidates']],['I','II'])
        self.assertAlmostEqual(r['candidates'][0]['projectors']['plan'][1],-9)
        ET.fromstring(diagram(job,r))
        job['angle']['quadrant']='II'
        r=evaluate(job)
        self.assertEqual(r['accepted'],[1])
        self.assertFalse(r['issues'])
        self.assertEqual(len(r['candidates']),2)

    def test_plan_known_rotated_axis_and_both_extremes(self):
        q=vertical()
        q['angle'].update(plan=[10,-1],degrees=90)
        del q['angle']['front']
        q.update(axis=[[5,2],[5,5]],y_down=True)
        for rec in [*q['points'].values(),q['angle']]:
            for key in ('front','plan'):
                if key in rec:
                    x,y=rec[key]
                    rec[key]=[y+5,x+2]
        r=evaluate(q)
        self.assertEqual(r['accepted'],[0])
        self.assertEqual(r['candidates'][0]['projectors']['front'],[13,12])
        q['angle']['degrees']=0
        self.assertIn('infeasible',evaluate(q)['issues'])
        q['angle']['plan']=[10,4]
        self.assertIn('unrestricted',evaluate(q)['issues'])

    def test_no_fabricated_length_or_angle(self):
        q=vertical()
        q['angle']['front']=[2,8]
        self.assertIn('end_on_projection',evaluate(q)['issues'])
        q['angle']['answer']=11
        with self.assertRaises(ValueError):evaluate(q)
        q=vertical()
        q['points']['C']['front'][0]+=1
        self.assertNotIn('candidates',evaluate(q))
        q=vertical()
        q['plane'].append('A')
        self.assertIn('nonplanar',evaluate(q)['issues'])

    def test_oblique_plane_keeps_asymmetric_analytic_solutions(self):
        # Generate an observed projection from a known ray and recover it.
        for j in (1,2):
            for dst in ([2,4,6],[-2,2,-8],[1,-2,3],[5,7,9]):
                for normal in ([2,-1,2],[1,2,4],[0,0,2]):
                    n=[i/math.hypot(*normal) for i in normal]
                    angle=math.degrees(math.asin(min(1,abs(sum(x*y for x,y in zip(n,dst)))/math.hypot(*dst))))
                    raw=dst.copy();raw[j]=0
                    ts,why=_direction(raw,n,j,angle)
                    if why=='unrestricted':continue
                    self.assertTrue(any(abs(math.hypot(*raw)*math.tan(t)-dst[j])<1.e-6 for t in ts))


class Reflection(unittest.TestCase):
    def test_hit_same_height_and_reversed_face_order(self):
        q=mirror()
        for _ in range(2):
            r=check(q)
            self.assertTrue(r['target_reached'])
            self.assertAlmostEqual(r['incidence_deg'],45)
            self.assertAlmostEqual(r['section_gap_mm'],0)
            self.assertAlmostEqual(r['hit_mm'][0],8)
            ET.fromstring(diagram(q,r))
            q['plane'].reverse()
        # A target directly behind the hit but collinear with the reflected
        # carrier is missed. Negative ray travel cannot be used.
        q['points']['M']=p(5,4,-3)
        r=evaluate(q)
        self.assertFalse(r['target_reached'])
        self.assertIn('section_behind_hit',r['issues'])

    def test_side_miss_is_not_the_offset_at_a_different_height(self):
        q=mirror()
        q['points']['M']=p(9,4,3)
        r=evaluate(q)
        self.assertFalse(r['target_reached'])
        self.assertAlmostEqual(r['section_gap_mm'],2)
        self.assertAlmostEqual(r['miss_mm'],math.sqrt(2))

    def test_finite_concave_face_and_ray_domain(self):
        q=mirror()
        q['plane']=['O','U','X','Y','Z','W']
        q['points'].update(X=p(14,2,0),Y=p(6,2,0),Z=p(6,8,0))
        self.assertIn('ray_outside',evaluate(q)['issues'])
        q['points'].update(Y=p(8,2,0),Z=p(8,8,0))
        self.assertIn('ray_boundary',evaluate(q)['issues'])
        q['points']['D']=p(6,3,6)
        self.assertIn('ray_grazing',evaluate(q)['issues'])
        q['points']['D']=p(6,3,8)
        self.assertIn('intersection_behind_or_at_source',evaluate(q)['issues'])
