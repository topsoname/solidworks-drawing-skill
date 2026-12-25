from math import pi,radians,dist,sqrt
from unittest import TestCase

from dimension_evidence import check
import review_plan


def net(**kw):
    return check(dict(id='elbow',kind='surface_net',**kw))


class Net(TestCase):
    def test_round_wall_corners_and_apex(self):
        for ends in ([50,0],[20,60],[60,20],[0,50]):
            s=net(height=60,diameters=ends,divisions=12)
            self.assertTrue(s['study_only'])
            self.assertFalse(s['issues'])
            self.assertAlmostEqual(radians(s['sweep_deg'])*max(s['apex_radii']),pi*max(ends))
            a,b=s['stations'][0],s['stations'][-1]
            self.assertEqual(a['lower']['xyz'],b['lower']['xyz'])
            self.assertEqual(a['upper']['xyz'],b['upper']['xyz'])
            self.assertAlmostEqual(a['span'],s['generator'])
            self.assertEqual([a['role'],b['role']],['seam','seam'])

    def test_round_envelope_between_samples(self):
        s=dict(height=50,diameters=[40,40],seam_deg=45,divisions=4,
               upper=dict(z=27,slope=[1,0]))
        a=net(**s)
        self.assertEqual(a['axis_limits'][1],[7,47])
        self.assertGreater(min(p['upper']['xyz'][2] for p in a['stations']),7)
        self.assertAlmostEqual(a['stretch'],40*pi)
        # Neither set of sampled lower points would exceed the upper trace.
        q=net(**s,lower={'z':8})
        self.assertIn('crossing_or_vanishing_strip',q['issues'])
        self.assertNotIn('outline',q)

    def test_true_edges_and_oblique_cut(self):
        s=dict(height=90,sides=4,seam_deg=0,projected_widths=[54,18],
               upper=dict(z=65,slope=[.3,-.2]))
        a=net(**s)
        self.assertAlmostEqual(a['edges'][0],54/sqrt(2))
        for p,q in zip(a['stations'],a['stations'][1:]):
            self.assertAlmostEqual(dist(p['lower']['uv'],q['lower']['uv']),a['edges'][0])
            x,y,z=p['upper']['xyz']
            self.assertAlmostEqual(z,65+.3*x-.2*y)
        b=net(**dict(s,seam_deg=45))
        self.assertAlmostEqual(b['edges'][0],54)
        self.assertNotEqual(a['sweep_deg'],b['sweep_deg'])
        del s['seam_deg']
        with self.assertRaises(ValueError):net(**s)

    def test_finite_prism_fold_or_cut(self):
        s=dict(height=25,sides=6,edges=[18,18],seam_deg=180,
               upper=dict(z=12.5,slope=[1,0]))
        self.assertIn('upper_hits_end',net(**s)['issues'])
        p,=net(**s,clip_ends=True)['patches']
        pts=p['stations']
        self.assertEqual([t['station'] for t in pts if t['role']=='fold'],[1,2,3,4,5])
        self.assertEqual(sum(t['role']=='cut_break' for t in pts),4)
        self.assertAlmostEqual(pts[0]['span'],0)
        self.assertAlmostEqual(pts[-1]['span'],0)
        for t in pts:
            x,y,z=t['upper']['xyz']
            self.assertAlmostEqual(z,min(12.5+x,25))

    def test_cut_window_smaller_than_angular_sampling(self):
        # A narrow cap entirely between the four base stations remains visible.
        a=net(height=30,diameters=[40,40],divisions=4,seam_deg=45,
              upper=dict(z=-19.999,slope=[1,0]),clip_ends=True)
        self.assertFalse(a['issues'])
        p,=a['patches']
        self.assertGreater(len(p['stations']),2)
        self.assertAlmostEqual(max(s['span'] for s in p['stations']),.001)
        self.assertAlmostEqual(p['stations'][0]['span'],0)
        q=net(height=11,diameters=[8,0],lower=dict(z=12),clip_ends=True)
        self.assertEqual(q['issues'],['no_surface_left'])
        self.assertNotIn('patches',q)

    def test_apex_line_cut_with_reversal(self):
        s=dict(height=45,diameters=[30,0],lower=dict(z=0,slope=[3,0]))
        self.assertIn('lower_generator_parallel_or_reversed',net(**s)['issues'])
        p,=net(**s,clip_ends=True)['patches']
        self.assertAlmostEqual(p['stations'][0]['lower']['xyz'][2],22.5)
        self.assertAlmostEqual(p['stations'][len(p['stations'])//2]['lower']['xyz'][2],0)
        q=net(height=45,diameters=[30,0],upper=dict(z=45,slope=[3,0]),clip_ends=True)
        self.assertIn('cut_contains_generator',q['issues'])

    def test_pierced_prism_has_one_or_two_windows(self):
        def pierced(x,angle):
            return net(height=36,sides=4,edges=[18,18],seam_deg=angle,
                       bore=dict(centre=[x,18],diameter=16))
        s=pierced(8,180)
        w,=s['windows']
        self.assertEqual(w['faces'],[1,2])
        self.assertAlmostEqual(w['path'][0][0],18)
        self.assertAlmostEqual(max(x[0] for x in w['path']),54)
        self.assertEqual(len(pierced(0,180)['windows']),2)
        b=pierced(8,0)
        self.assertEqual(b['issues'],['seam_crosses_bore'])
        self.assertNotIn('outline',b)
        self.assertFalse(pierced(8,b['alternate_seam_deg'])['issues'])

    def test_convex_window_and_slope_extreme(self):
        s=dict(height=60,diameters=[44,44],window=[[-11,28],[11,28],[11,38],[-11,38]])
        a=net(**s)
        w1,w2=a['windows']
        self.assertAlmostEqual(w1['bounds'][2]-w1['bounds'][0],22*pi/3)
        self.assertAlmostEqual(w2['bounds'][0]-w1['bounds'][0],22*pi)
        m=net(**s,seam_deg=270)
        self.assertEqual(m['issues'],['seam_crosses_window'])
        self.assertNotIn('outline',m)
        b=net(**s,lower=dict(z=7,slope=[0,1]))
        self.assertIn('lower_hits_end',b['issues'])
        c=net(**dict(s,window=[[-11,42],[11,42],[11,50],[-11,50]]),
              lower=dict(z=22,slope=[0,1]))
        self.assertEqual(c['issues'],['window_crosses_cut'])

    def test_known_sweep_accuracy(self):
        s=dict(height=40,diameters=[60,0])
        self.assertFalse(net(**s,compare=dict(sweep_deg=dict(value=216,step=1)))['issues'])
        q=net(**s,compare=dict(sweep_deg=dict(value=200,step=1)))
        self.assertEqual(q['issues'],['sweep_deg_conflict'])
        self.assertAlmostEqual(q['comparison']['sweep_deg']['arc_error_mm'],radians(-16)*50)
        with self.assertRaises(ValueError):net(**s,compare=dict(stretch=dict(value=20,step=.5)))

    def test_ai_summary_and_input(self):
        data=review_plan.example()
        data['evidence_checks']=[dict(id='a',kind='surface_net',height=42,diameters=[40,0],
                                     compare=dict(sweep_deg=dict(value=117,step=1)))]
        task,=review_plan.review(data)['ai_review']['tasks']
        self.assertIn('展开',task['reason'])
        self.assertNotIn('stations',task['evidence'])
        for bad in [dict(sides=True),dict(divisions=1),dict(edges=[4,2]),dict(clip_ends=1),
                    dict(window=[[1,8],[1,10],[1,9]]),dict(diameters=[0,0])]:
            with self.assertRaises(ValueError):
                net(**dict(dict(height=30,diameters=[34,34]),**bad))
