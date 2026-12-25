"""Synthetic non-square faceted solids. No catalogue answers or CAD files needed."""
import importlib.util
import json
from pathlib import Path
from unittest import TestCase,skipUnless
from projection_shadow import _occluded
from projection_witnesses import options


def ring(points):
    return list(zip(points,points[1:]+points[:1]))


def plate(w,h,up='',down=''):
    t=dict(visible=ring([(0,0),(w,0),(w,h),(0,h)]),hidden=[])
    if up:t[up].append(((0,0),(w,h)))
    if down:t[down].append(((w,0),(0,h)))
    return t


def recover(given,output):
    path=Path(__file__).resolve().parents[2]/'skills/solidworks-drawing/scripts/recover_views.py'
    spec=importlib.util.spec_from_file_location('_faceted_exercise',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.solve(dict(given=given,output=[output]),isometric=True)


class ClipDepth(TestCase):
    def test_half_behind_segment_entirely_inside_one_face(self):
        t=((0,0,3),(8,0,3),(0,10,3))
        a,b=_occluded((1,1,1),(4,1,5),t)
        self.assertEqual(a,0.)
        self.assertAlmostEqual(b,.5,places=5)
        self.assertIsNone(_occluded((1,1,3),(4,1,3),t))

    def test_partial_coverage_is_direction_invariant(self):
        tri=((0,0,2),(12,0,2),(0,12,2))
        self.assertEqual(_occluded((-3,3,0),(12,3,0),tri),(.2,.8))
        self.assertEqual(_occluded((-3,3,0),(12,3,0),tri[::-1]),(.2,.8))

    def test_missing_hidden_is_not_an_empty_list(self):
        f=plate(29,31)
        del f['hidden']
        q=dict(given={'F':f},options={'a':plate(29,13)},direction='U')
        out=options(q)
        self.assertFalse(out['witnessed'])
        self.assertEqual(out['review'],['a'])
        for change in (dict(direction='F'),dict(options={}),dict(answer='a')):
            with self.assertRaises(ValueError):options(dict(q,**change))


@skipUnless(importlib.util.find_spec('OCP'),'requires cadquery-ocp')
class FacetedSolids(TestCase):
    def test_same_two_triangles_allow_more_than_one_base(self):
        def taper(width,height):
            return dict(visible=ring([(-7,height/2),(width,height),(width,0)]),hidden=[])
        f,u=taper(42,16),taper(42,24)
        out,svg=recover({'F':f,'U':u},'R')
        self.assertIsNone(svg)
        self.assertEqual(out['state'],'ambiguous')
        self.assertFalse(out['complete'])
        variants=list(out['candidates'].values())
        self.assertEqual({len(m['vertices']) for m in variants},{4,5})
        self.assertEqual({round(m['proof']['volume_mm3']) for m in variants},{3136,6272})
        self.assertTrue(all(m['discrepancy_mm']==0 for m in variants))
        self.assertTrue(out['inspect'])

    def test_slope_not_interchangeable_with_an_unseen_diagonal(self):
        f=plate(36,20,'visible')
        r=plate(26,20,'visible')
        q=dict(given={'F':f,'R':r},direction='U',
               options={'ridge':plate(36,26,'visible'),
                        'roof':plate(36,26,down='visible'),
                        'notch':plate(36,26,'hidden','hidden'),
                        'stretched':plate(36,31,down='visible')})
        saved=json.dumps(q)
        out=options(q)
        self.assertEqual(saved,json.dumps(q))
        self.assertEqual(set(out['witnessed']),{'ridge','roof','notch'})
        self.assertEqual(out['review'],['stretched'])
        self.assertFalse(out['complete'])
        self.assertIn('relief',out['options']['notch'])
        for k in out['witnessed']:
            proof=out['options'][k]['proof']
            self.assertGreater(proof['volume_mm3'],0)
            self.assertEqual(proof['verified_views'],['F','R','U'])
            self.assertGreater(proof['creases'],5)
        json.dumps(out,allow_nan=False)
        result,svg=recover(q['given'],'U')
        self.assertEqual(result['scope'],'faceted_candidates')
        self.assertEqual(result['state'],'ambiguous')
        self.assertIsNone(svg)

    def test_wrong_wire_clipping_is_held_when_hlr_is_not_enough(self):
        from projection_shadow import independent
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
        from view_envelope import prepare
        rows,_=prepare(dict(F=plate(22,13),U=plate(22,8)),.001)
        block=BRepPrimAPI_MakeBox(22,8,13).Shape()
        self.assertAlmostEqual(independent(block,rows,.001)['volume_mm3'],22*8*13)
        with self.assertRaises(ValueError):
            independent(BRepPrimAPI_MakeCylinder(3,15).Shape(),rows,.001)
        rows['U']['lines']['hidden'].append(((0,0),(22,8)))
        with self.assertRaises(ValueError):independent(block,rows,.001)

    def test_a_visible_and_hidden_crossing_can_be_at_different_depths(self):
        q=dict(given={'F':plate(42,22,'hidden','visible'),
                      'R':plate(18,22,'visible','hidden')},
               direction='U',options={'diagonal':plate(42,18,'visible','hidden')})
        out=options(q)
        self.assertEqual(out['witnessed'],['diagonal'])
        p=out['options']['diagonal']
        self.assertEqual(len(p['vertices']),4)
        self.assertEqual(p['proof']['creases'],6)
        self.assertAlmostEqual(p['proof']['volume_mm3'],42*18*22/3)
