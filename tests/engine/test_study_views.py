"""Original model solids only. Rendering is for exercises, never a CAD annotation."""
import json
from math import degrees, dist, hypot, pi, radians, sqrt, tau
import unittest
from xml.etree import ElementTree as ET

from projection_centers import plan, inventory
from study_views import strokes, path, render, _extent
from step_sight import _project


class Priority(unittest.TestCase):
    def test_visible_line_wins_one_continuous_hidden_run(self):
        raw=[dict(a=[x,2],b=[y,2],visible=v)
             for x,y,v in ((0,12,False),(17,6,False),(0,17,False),(13,9,True))]
        r=strokes(raw)
        self.assertEqual([(e['a'][0],e['b'][0],e['visible']) for e in r],
                         [(0.,9.,False),(9.,13.,True),(13.,17.,False)])

    def test_visible_circle_and_seam_hide_every_duplicate(self):
        def arc(a,b,shown):
            return dict(center=[18,29],radius=7,start_rad=radians(a),sweep_rad=radians(b),visible=shown)
        r=strokes([arc(90,360,False),arc(330,45,True),arc(0,20,True),arc(0,180,False)])
        self.assertEqual(len(r),2)
        self.assertEqual(sorted(round(degrees(e['sweep_rad'])) for e in r),[50,310])
        self.assertAlmostEqual(sum(e['sweep_rad'] for e in r),tau)
        circle=strokes([arc(0,360,True),arc(0,360,False)])[0]
        self.assertEqual(path(circle).count('A'),2)
        self.assertTrue(circle['visible'])

    def test_ellipse_half_turn_does_not_swap_sectors(self):
        e=dict(center=[9,10],semi_major=5,semi_minor=3,rotation_rad=pi/4,
               visible=True,start_rad=0,sweep_rad=pi)
        rev=dict(e,rotation_rad=pi*1.25,start_rad=pi,visible=False)
        r=strokes([rev,e])
        self.assertEqual(len(r),1)
        self.assertTrue(r[0]['visible'])
        self.assertIn('-45.00000000',path(r[0]))
        self.assertAlmostEqual(max(p[1] for p in _extent(r[0])),10+sqrt(17))

    def test_dashed_axis_crosses_both_elliptical_rim_and_centre(self):
        from center_pattern import pattern
        rim=dict(center=(0,0),semi_major=12,semi_minor=6,rotation_rad=pi/4,
                 start_rad=0.,sweep_rad=tau,visible=True)
        marks=pattern([dict(strokes=[[(-14,-14),(14,14)]])],1,[rim])[0]
        self.assertGreater(len(marks),1)
        for x in (-12/sqrt(2),0,12/sqrt(2)):
            self.assertTrue(any(a[0]<x<b[0] for a,b in marks))
        self.assertTrue(all(abs(p[0]-p[1])<1.e-8 for span in marks for p in span))

    def test_bad_options_rejected(self):
        for row in (dict(method='first'),dict(method='first',views=['F','F']),
                    dict(method='third',views=['F'],centers=0),dict(views=['F'])):
            with self.assertRaises(ValueError):render(None,row)


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder as Cylinder, BRepPrimAPI_MakeBox as Box
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut as Cut
    from OCP.gp import gp_Pnt as P,gp_Ax2 as Ax,gp_Dir as Dir
except ImportError:
    pass
else:
    class ModelInk(unittest.TestCase):
        def test_aligned_views_share_projectors_with_asymmetric_origin(self):
            body=Box(P(-16,11,-39),P(41,71,2)).Shape()
            for method in ('first','third'):
                svg,meta=render(body,dict(views=list('BULRDF'),method=method,scale=.8))
                root=ET.fromstring(svg)
                self.assertEqual(len(root.findall('.//{http://www.w3.org/2000/svg}g[@id]')),6)
                data=meta['views']
                origins={v:q['origin_mm'] for v,q in data.items()}
                self.assertEqual(origins['L'][1],origins['R'][1])
                self.assertEqual(origins['B'][1],origins['F'][1])
                self.assertEqual(origins['U'][0],origins['F'][0])
                self.assertEqual(origins['D'][0],origins['F'][0])
                boxes={v:[x+origins[v][i%2] for i,x in enumerate(r['bounds'])]
                       for v,r in data.items()}
                self.assertEqual(boxes['F'][2]<boxes['L'][0],method=='first')
                self.assertEqual(boxes['F'][3]<boxes['U'][1],method=='first')
                for v,u in ((v,u) for v in boxes for u in boxes if v<u):
                    a,b=boxes[v],boxes[u]
                    self.assertTrue(any(a[i+2]+17.99<b[i] or b[i+2]+17.99<a[i] for i in (0,1)))
                json.dumps(meta,allow_nan=False)

        def test_tilted_axis_is_clipped_and_round_trips(self):
            tube=Cylinder(Ax(P(4,7,10),Dir(3,0,4)),9,20).Shape()
            inv=inventory(tube)
            self.assertEqual(len(inv['inclined']),1)
            edges,excess=_project(tube,'F')
            self.assertEqual(excess,0)
            args=dict(inclined=True,known=[])
            self.assertFalse(plan(inv,'F',edges,{})['traces'])
            r=plan(inv,'F',edges,args)
            self.assertEqual(len(r['add']),1)
            a,b=r['add'][0]
            self.assertAlmostEqual(dist(a,b),26)
            self.assertAlmostEqual(b[1]-a[1],20.8)
            args['known']=[[b,a]]
            self.assertEqual(plan(inv,'F',edges,args)['status'],'agrees')
            cut=edges+[dict(a=[7,14],b=[10,18],visible=True)]
            r=plan(inv,'F',cut,args)
            self.assertEqual(len(r['traces'][0]['strokes']),2)
            self.assertFalse(r['add'])
            self.assertFalse(r['recheck'])
            p=_project(tube,'U')[0]
            self.assertEqual(sum('inclined_rim' in t['sources'] for t in
                                 plan(inv,'U',p,dict(inclined=True))['traces']),1)

        def test_no_dash_over_visible_when_blind_hole_shown_from_back(self):
            b=Box(P(0,0,0),P(24,20,17)).Shape()
            drill=Cylinder(Ax(P(11,9,5),Dir(0,0,1)),3,16).Shape()
            m=Cut(b,drill).Shape()
            for hidden in (True,False):
                svg,meta=render(m,dict(method='third',views=['F','U','D'],hidden=hidden))
                self.assertEqual(meta['views']['D']['hidden'],int(hidden))
                self.assertEqual(meta['views']['U']['hidden'],0)
                self.assertEqual('class="hidden"' in svg,hidden)

        def test_recovered_sheet_only_after_unique_solution(self):
            from recover_views import solve
            def side(a,b):
                points=[(0,0),(a,0),(a,b),(0,b)]
                return dict(visible=list(zip(points,points[1:]+points[:1])),hidden=[])
            job=dict(method='first',given=dict(F=side(35,12),U=side(35,9)),output=['R'])
            # Two plain rectangles can describe a wedge. A block is unique
            # only within the explicitly constrained rectangular grid.
            meta,svg=solve(job,orthographic=True)
            self.assertEqual(meta['state'],'ambiguous')
            self.assertGreater(len(meta['candidates']),1)
            self.assertIsNone(svg)
            meta,svg=solve(dict(job,cross_sections=False),orthographic=True)
            self.assertEqual(meta['state'],'unique_on_grid')
            self.assertTrue(svg)
            self.assertEqual(set(meta['orthographic']['views']),{'F','R','U'})
            q=[(0,0),(20,0),(20,10),(10,10),(10,20),(0,20)]
            q=list(zip(q,q[1:]+q[:1]))
            job['given']=dict(F=dict(visible=q),U=dict(visible=q+[((10,0),(10,10))]))
            meta,svg=solve(job,orthographic=True)
            self.assertEqual(meta['state'],'ambiguous')
            self.assertIsNone(svg)
