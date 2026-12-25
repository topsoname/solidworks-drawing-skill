"""Independent observations for ambiguous rectangular and inclined parts."""
from importlib.util import find_spec,spec_from_file_location,module_from_spec
import json
from pathlib import Path
from unittest import TestCase,skipUnless


def module():
    p=Path(__file__).resolve().parents[2]/'skills/solidworks-drawing/scripts/recover_views.py'
    spec=spec_from_file_location('_paired',p)
    api=module_from_spec(spec)
    spec.loader.exec_module(api)
    return api


def border(*p):
    return list(zip(p,p[1:]+p[:1]))


def rectangle(a,b):
    return border((0,0),(a,0),(a,b),(0,b))


def crosses():
    def cross(d):
        return dict(visible=rectangle(70,d)+[((0,d/2),(70,d/2)),((29,0),(29,d))],hidden=[])
    return dict(given=dict(F=cross(40),U=cross(-62)),output=['L'],cross_sections=True)


@skipUnless(find_spec('OCP'),'requires cadquery-ocp')
class ProfileChoices(TestCase):
    def test_two_complete_views_search_beyond_rectangular_cells_by_default(self):
        api=module()
        def pair(length,width,depth,mid,height):
            def record(t,u):
                return dict(visible=rectangle(length,t)+[((0,u),(length,u))],hidden=[])
            return dict(given={'F':record(depth,height),'U':record(width,mid)},
                        output=['L'],method='first')
        # Equal ink in both views permits either a ledge or an incline.
        job=pair(46,39,33,14,8)
        r,svg=api.solve(job,orthographic=True)
        self.assertEqual(r['initial']['state'],'unique_on_grid')
        self.assertEqual(r['state'],'ambiguous')
        self.assertFalse(svg)
        self.assertTrue(r['inspect'])
        self.assertEqual({t['view'] for t in r['inspect']},{'L'})
        self.assertGreater(len(r['candidates']),1)
        self.assertTrue(all(m['discrepancy_mm']==0 for m in r['candidates'].values()))
        base,ink=api.solve(dict(job,cross_sections=False),orthographic=True)
        self.assertEqual(base['state'],'unique_on_grid')
        self.assertTrue(ink)
        self.assertNotIn('profile_search',base)
        del job['given']['F']['hidden']
        self.assertNotIn('profile_search',api.solve(job)[0])

    def test_full_vertical_seams_may_have_inclined_floors(self):
        def record(d):
            return dict(visible=rectangle(52,d)+[((x,0),(x,d))for x in (16,28)],hidden=[])
        job=dict(given={'F':record(41),'U':record(32)},output=['L'])
        r,svg=module().solve(job,isometric=True)
        self.assertEqual(r['initial']['state'],'conflict')
        self.assertEqual(r['state'],'ambiguous')
        self.assertFalse(svg)
        self.assertTrue(r['inspect'])
        self.assertGreater(len(r['candidates']),1)

    def test_two_crosses_demand_independent_evidence(self):
        r,iso=module().solve(crosses(),isometric=True)
        self.assertEqual(r['state'],'ambiguous')
        self.assertIsNone(iso)
        self.assertFalse(r['complete'])
        self.assertEqual(r['profile_search'],'bounded')
        self.assertGreaterEqual(len(r['candidates']),2)
        self.assertTrue(r['inspect'])
        self.assertEqual({p['view']for p in r['inspect']},{'L'})
        self.assertFalse(r['unseparated'])
        for model in r['candidates'].values():
            self.assertEqual(model['discrepancy_mm'],0)
            self.assertEqual(set(model['checks']),{'F','U'})
        json.dumps(r,allow_nan=False)

    def test_three_intersections_do_not_prove_a_circle(self):
        # Every contact lies on R50 about (70,70). A conic also fits.
        f=border((0,0),(80,0),(80,56),(60,56),(60,30),(16,30),(16,56),(0,56))
        f.append(((0,22),(80,22)))
        u=rectangle(80,-56)
        u.extend([((0,-22),(16,-22)),((16,0),(16,-40)),((16,-40),(60,-40)),
                  ((60,-40),(60,0)),((60,-22),(80,-22))])
        common=dict(U=dict(visible=u,hidden=[]),F=dict(visible=f,hidden=[]))
        r,iso=module().solve(dict(given=common,output=['L','U'],cross_sections=True),
                             isometric=True)
        self.assertEqual(r['evidence_required'],'profile_curvature')
        self.assertEqual(r['state'],'ambiguous')
        self.assertIsNone(iso)
        self.assertTrue(r['inspect'])
        self.assertEqual(r['unseparated'],[])
        rows=list(r['candidates'].values())
        self.assertAlmostEqual(rows[0]['views']['L']['curves'][0]['radius'],50)
        self.assertTrue(any('semi_major' in arc for row in rows for arc in row['views']['L']['curves']))
        for row in rows:
            self.assertEqual(row['discrepancy_mm'],0.)
            self.assertNotIn('curves',row['views']['U'])
            self.assertEqual(len(row['views']['L']['curves']),1)

    def test_linear_or_folded_path_cannot_be_smoothed_into_a_ramp(self):
        from ledge_ramps import _curve
        self.assertIsNone(_curve([(8,42),(20,30),(30,20)],1,.01))
        self.assertIsNone(_curve([(8,42),(20,21),(30,20)],1,.01))

    def test_empty_hidden_and_omitted_hidden_are_different(self):
        job=crosses()
        del job['given']['U']['hidden']
        a=module()
        self.assertNotIn('profile_search',a.solve(job)[0])
        job['cross_sections']='yes'
        with self.assertRaises(ValueError):a.solve(job)

    def test_runners_below_inclined_body(self):
        f=border((0,0),(90,0),(90,47),(57,47),(32,25),(0,25))
        u=rectangle(90,-58)+[((x,0),(x,-58))for x in (32,57)]
        obs=dict(F=dict(visible=f+[((0,12),(90,12))],hidden=[]),
                 U=dict(visible=u,hidden=[((0,-d),(90,-d))for d in (5,14,44,51)]))
        a=module()
        r,iso=a.solve(dict(given=obs,output=['L'],cross_sections=True),isometric=True)
        self.assertEqual(r['state'],'ambiguous')
        self.assertGreaterEqual(len(r['candidates']),3)
        self.assertFalse(iso)
        self.assertTrue(r['inspect'])
        self.assertEqual(sum('feet' in c for c in r['candidates'].values()),2)
        self.assertEqual({c['discrepancy_mm'] for c in r['candidates'].values()},{0.})

    def test_ramp_join_preserves_original_readings(self):
        def input_data(x,eps):
            f=border((0,0),(45,0),(45,30),(10,30),(10,18),(0,18))
            f.extend([((10,18),(25,18)),((25,18),(25,6)),((25,6),(45,6))])
            u=rectangle(45,-28)
            u.extend([((10,0),(10,-x)),((10,-6),(45,-6)),((10,-x),(25,-x)),
                      ((25,-x),(25,-28)),((25,-22),(45,-22))])
            return dict(given=dict(F=dict(visible=f,hidden=[]),U=dict(visible=u,hidden=[])),
                        epsilon=eps,cross_sections=True,output=['L'])
        job=input_data(13.8,.3)
        s=json.dumps(job)
        api=module()
        result=api.solve(job)[0]
        self.assertEqual(json.dumps(job),s)
        self.assertTrue(result['candidates']['1']['ramp_join'])
        self.assertEqual(result['candidates']['1']['discrepancy_mm'],0.)
        self.assertFalse(any(m.get('ramp_join') for m in
                             api.solve(input_data(13.8,.03))[0]['candidates'].values()))


@skipUnless(all(find_spec(m) for m in ('cv2','numpy')),'optional image dependencies')
class PairReading(TestCase):
    def test_explicit_pair_and_hidden_runs(self):
        import numpy as np
        import cv2
        from sketch_scan import review
        page=np.full((470,340),255,dtype='uint8')
        for y in (16,241):cv2.rectangle(page,(20,y),(310,y+200),0,2)
        for y in (281,381):
            for x in range(20,311,20):cv2.line(page,(x,y),(min(310,x+10),y),0,1)
        self.assertEqual(review(page)['state'],'review')
        self.assertEqual(review(page,pair='FL')['state'],'review')
        data=review(page,pair='FU')
        self.assertEqual(data['state'],'traced')
        self.assertEqual(len(data['observations']['given']['U']['hidden']),2)
        self.assertEqual(data['observations']['output'],['L'])
        self.assertEqual(review(page.T.copy(),pair='FL')['observations']['output'],['U'])

    @skipUnless(find_spec('OCP'),'requires cadquery-ocp')
    def test_unscaled_probe_lengths_and_all_targets(self):
        import numpy as np
        import cv2
        from sketch_scan import review
        page=np.full((455,300),255,dtype='uint8')
        for y in (30,250):
            cv2.rectangle(page,(18,y),(258,y+160),0,2)
            cv2.line(page,(18,y+80),(258,y+80),0,2)
            cv2.line(page,(138,y),(138,y+160),0,2)
        r=review(page,module()._recover,pair='FU')
        self.assertEqual(r['state'],'review')
        self.assertEqual(r['trial']['state'],'ambiguous')
        self.assertIn('span_px',r['trial']['inspect'][0])
        self.assertNotIn('_mm',json.dumps(r,allow_nan=False))
        self.assertEqual({c['target']['view']for c in r['trial']['candidates']},{'L'})
