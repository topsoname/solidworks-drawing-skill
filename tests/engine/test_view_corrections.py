from copy import deepcopy
from math import pi
from unittest import TestCase,skipUnless
import importlib.util
from view_corrections import review,drafts
from step_sight import review as model_review,export
import recover_views


def straight(a,b,visible=True):
    return dict(a=(a,1),b=(b,1),visible=visible)


def stroke(a,b):
    return [[a,1],[b,1]]


def outline(*points):
    return list(zip(points,points[1:]+points[:1]))


class Repair(TestCase):
    def test_interval_changes_and_second_pass(self):
        actual=[straight(0,2),straight(1,9,False),straight(6,8),straight(7,10)]
        draft={'visible':[stroke(0,5),stroke(11,16)],'hidden':[stroke(5,7)]}
        old=deepcopy(draft)
        out=review(actual,draft)
        self.assertEqual(out['status'],'different')
        self.assertEqual(old,draft)
        fix=out['edits']
        self.assertEqual(len(fix['restyle']),2)
        self.assertEqual({tuple(sorted(t[0] for t in p['stroke'])) for p in fix['restyle']},
                         {(2,5),(6,7)})
        self.assertEqual(len(fix['add']),1)
        self.assertEqual(len(fix['remove']),1)
        self.assertEqual(review(actual,out['revised']),{'status':'agrees'})

    def test_partial_arc_and_crossing_zero(self):
        circle=dict(center=[6,7],radius=3)
        actual=[dict(circle,start_rad=0,sweep_rad=2*pi,visible=False),
                dict(circle,start_rad=1.5*pi,sweep_rad=pi,visible=True)]
        d=dict(visible=[dict(circle,start_deg=270,sweep_deg=90)],hidden=[circle])
        r=review(actual,d)
        e,=r['edits']['restyle']
        self.assertEqual((e['observed'],e['required']),('hidden','visible'))
        self.assertAlmostEqual(e['stroke']['sweep_deg'],90.)
        self.assertAlmostEqual(e['stroke']['start_deg'],0.)
        self.assertEqual(review(actual,r['revised'])['status'],'agrees')

    def test_elliptical_arc_and_rotated_frame(self):
        field=dict(center=[2,3],semi_major=5,semi_minor=4)
        actual=[dict(field,start_rad=0,sweep_rad=.5*pi,rotation_rad=pi/6,visible=True)]
        d=dict(visible=[dict(field,rotation_deg=210,start_deg=180,sweep_deg=90)])
        self.assertEqual(review(actual,d)['status'],'agrees')
        d['visible'][0]['sweep_deg']=150
        r=review(actual,d)
        self.assertEqual(len(r['edits']['remove']),1)
        self.assertAlmostEqual(r['edits']['remove'][0]['stroke']['sweep_deg'],60.)
        self.assertEqual(review(actual,r['revised'])['status'],'agrees')

    def test_deliberate_omission_differs_from_missing_lines(self):
        actual=[straight(0,1),straight(1,5,False)]
        d=dict(visible=[stroke(1,0)])
        self.assertEqual(review(actual,d)['status'],'agrees')
        self.assertNotIn('hidden',review(actual,dict(visible=[]))['revised'])
        e=review(actual,dict(d,hidden=[]))['edits']
        self.assertEqual(e['add'][0]['required'],'hidden')
        self.assertFalse(e['remove'] or e['restyle'])

    def test_unknown_curve_or_insufficient_precision_stays_unknown(self):
        d=dict(visible=[])
        self.assertEqual(review([straight(0,5)],d,other=1)['status'],'review')
        self.assertEqual(review([straight(0,5),straight(0,1.e-5)],d,epsilon=.01)['status'],'different')
        self.assertEqual(review([straight(0,.01)],d,epsilon=.01)['status'],'review')
        self.assertEqual(review([],d)['status'],'review')
        for x in [dict(actual=1),dict(visible=[dict(center=[1,2],radius=-2)]),
                  dict(visible=[dict(a=[0,1],b=[1,1])]),dict(visible=[stroke(0,0)])]:
            with self.assertRaises(ValueError):review([straight(0,1)],x)

    def test_candidate_disagreement_and_different_visibility_policy(self):
        def option(x):return dict(visible=[stroke(0,x)],hidden=[])
        job=dict(output=['L'],drafts={'L':dict(one=option(1),two=option(2))})
        data=dict(state='ambiguous',candidates={str(i):dict(views=dict(L=option(i)))for i in (1,2)})
        r=drafts(job,data)['L']
        self.assertEqual(r['status'],'review')
        self.assertNotIn('match',r)
        data['candidates']['1']=data['candidates']['2']
        self.assertEqual(drafts(job,data)['L']['match'],'two')
        del job['drafts']['L']['one']['hidden']
        self.assertEqual(drafts(job,data)['L']['reason'],'mixed_visibility_policy')
        with self.assertRaises(ValueError):drafts(dict(job,output=['U']),data)


@skipUnless(importlib.util.find_spec('OCP'),'optional STEP')
class Model(TestCase):
    def test_independent_views_meet_in_ridge_not_flat(self):
        f=outline((0,0),(60,0),(40,30))+[((8,6),(56,6))]
        r=outline((0,0),(35,0),(35,30),(15,30),(0,6))
        bounds=outline((0,0),(60,0),(60,35),(0,35))
        split=[((8,0),(40,15)),((40,15),(56,0)),((40,15),(40,35))]
        options=dict(fork=dict(visible=bounds+split),flat=dict(visible=bounds+[((8,15),(56,15))]))
        job=dict(given=dict(F=dict(visible=f),R=dict(visible=r)),output=['U'],drafts=dict(U=options))
        a,_=recover_views.solve(job)
        b,_=recover_views.solve(dict(job,drafts={'U':dict(flat=options['flat'])}))
        self.assertEqual(a['candidates'],b['candidates'])
        self.assertEqual(a['drafts']['U']['match'],'fork')
        self.assertEqual(b['drafts']['U']['reason'],'no_exact_option')

    def test_automatic_plan_from_solid_and_queue(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        solid=BRepPrimAPI_MakeBox(28,54,33).Shape()
        out=model_review(solid,{'R':dict(draft={'visible':[]},scan=False)})
        self.assertEqual(len(out['R']['draft']['edits']['add']),4)
        summary=export(out,True)
        self.assertEqual(summary['views']['R']['draft'],'different')
        self.assertTrue(summary['projection_review']['tasks'])
        r=model_review(solid,{'R':dict(draft=out['R']['draft']['revised'],scan=False)})
        self.assertEqual(r['R']['issues'],0)
