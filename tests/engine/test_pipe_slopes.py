from itertools import permutations
from math import dist
from unittest import TestCase
from xml.etree import ElementTree
from draw_projectors import solve
from pipe_routes import evaluate
from pipe_slopes import lattice,collision
from test_pipe_routes import picture


def job(path,**kw):
    return dict(kind='pipe_route',given=picture(path),ends=[path[0],path[-1]],**kw)


class Inclined(TestCase):
    def test_oblique_plane_and_reversed_depth_axes(self):
        path=[(4,9,2),(13,9,8),(13,-3,8),(18,-3,17)]
        q=job(path,style='cabinet')
        out,svg=solve(q)
        self.assertTrue(out['complete'])
        self.assertEqual(out['issues'],[])
        self.assertTrue(out['sloped'])
        self.assertEqual(out['candidates'][0]['path'],path)
        self.assertAlmostEqual(out['candidates'][0]['centerline_mm'],
                               sum(dist(a,b)for a,b in zip(path,path[1:])))
        ElementTree.fromstring(svg)
        self.assertEqual(evaluate(dict(q,via=[(7,9,4)]))['issues'],[])
        self.assertTrue(evaluate(dict(q,avoid=[(7,9,4)]))['unsupported'])
        with self.assertRaises(ValueError):evaluate(dict(q,eye=[1,-1,1]))
        del q['given']['L']
        with self.assertRaises(ValueError):evaluate(q)

    def test_true_skew_and_physical_intersection_off_the_grid(self):
        a,b=(0,0,0),(3,4,5)
        c,d=(3,0,0),(0,4,5)
        self.assertTrue(collision(a,b,c,d))
        self.assertFalse(collision(a,b,c,(0,4,5.1)))
        q=job([a,b,c,d])
        self.assertNotIn([a,b,c,d],[r['path']for r in evaluate(q)['candidates']])
        p=[a,b,c,(0,4,8)]
        self.assertIn(p,[r['path']for r in evaluate(job(p))['candidates']])

    def test_triangle_and_no_axis_aligned_assumption(self):
        path=[(6,2,7),(3,9,2),(1,2,3),(6,2,7)]
        q=dict(kind='pipe_route',closed=True,given=picture(path))
        data=evaluate(q)
        self.assertTrue(data['complete'])
        self.assertEqual(len(data['candidates']),1)
        got=data['candidates'][0]
        self.assertEqual(set(got['path']),set(path))
        self.assertAlmostEqual(got['centerline_mm'],sum(dist(a,b)for a,b in zip(path,path[1:])))

    def test_end_on_run_keeps_evidence_but_rejects_degenerate_picture(self):
        path=[(4,4,0),(0,0,4)]
        q=job(path)
        fixed,svg=solve(dict(q,eye=[-1,-1,1]))
        self.assertIsNone(svg)
        self.assertEqual(fixed['issues'],['end_on_run'])
        self.assertEqual(fixed['candidates'][0]['path'],path)
        free,svg=solve(q)
        self.assertEqual(free['issues'],[])
        self.assertNotEqual(free['eye'],[-1,-1,1])
        ElementTree.fromstring(svg)

    def test_a_station_on_one_axis_must_not_invent_a_bend(self):
        grid=[[0,1,2,3],[0,6],[0,5,10,15]]
        self.assertEqual(lattice((3,6,15),(0,0,0),grid),[(0,0,0),(3,6,15)])
        grid[1].insert(1,2)
        self.assertEqual(lattice((3,6,15),(0,0,0),grid),[(0,0,0),(1,2,5),(3,6,15)])
        p=[(0,0,0),(3,6,15)]
        opts=evaluate(job(p,stations={'X':[1,2],'Y':[2],'Z':[5,10]}))
        self.assertEqual([t['path']for t in opts['candidates']],[p])

    def test_three_unequal_axis_increments_and_reversed_runs(self):
        for a,b,c in permutations([3,7,11]):
            path=[(-a,b,c),(a,-b,4*c),(a,-b,0)]
            q=job(path)
            for k,v in q['given'].items():q['given'][k]=[(t,s)for s,t in reversed(v)]
            row=evaluate(q)
            self.assertTrue(row['complete'])
            self.assertIn(path,[t['path']for t in row['candidates']])
