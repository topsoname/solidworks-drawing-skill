from math import sqrt, dist
from pathlib import Path
from unittest import TestCase
from xml.etree import ElementTree
import json
import subprocess
import sys
import tempfile
from dimension_evidence import check
import review_plan
import draw_motion


def crank(point='A',pivot='O',start=0.,r=12,rotation='ccw',**kw):
    return dict(point=point,pivot=pivot,start_deg=start,radius_mm=r,rotation=rotation,**kw)


def linkage(*joints,cranks=None,fixed=None,trace=None,**kw):
    return dict(kind='linkage',id='motion',fixed=fixed or {'O':[0,0],'H':[25,0]},
                cranks=cranks or [crank()],joints=list(joints),trace=trace or ['B'],**kw)


def slot(branch=1,**kw):
    return dict(kind='slider',point='B',center='A',guide=['O','H'],branch=branch,
                length_mm=kw.get('length',30))


def rocker(p='H',branch=1,r=35):
    return dict(kind='rocker',point='B',centers=['A',p],lengths_mm=[r,r],branch=branch)


def at(result,t,k):
    return next(r['points'][k] for r in result['stations'] if r['at_deg']==t)


class Planar(TestCase):
    def test_slider_and_midpoint_in_the_local_and_fixed_frames(self):
        m=linkage(slot(),dict(kind='along',point='C',line=['A','B'],fraction=.5,normal_mm=2),
                  dict(kind='translate',origin='C',delta_mm=[2,-12],point='D'),trace=['B','C','D'])
        d=check(m)
        self.assertFalse(d['issues'])
        self.assertEqual(at(d,0,'B'),[42,0])
        self.assertEqual(at(d,0,'C'),[27,2])
        self.assertEqual(at(d,0,'D'),[29,-10])
        for row in d['stations']:
            p=row['points']
            self.assertAlmostEqual(dist(p['A'],p['B']),30)
            self.assertAlmostEqual(p['B'][1],0)
            self.assertAlmostEqual(p['D'][0]-p['C'][0],2)
            self.assertAlmostEqual(p['D'][1]-p['C'][1],-12)
        self.assertEqual(d['trace']['B']['closure_mm'],0)
        self.assertEqual(at(check(linkage(slot(-1))),0,'B'),[-18,0])

    def test_off_axis_and_partial_motion(self):
        m=linkage(slot(),fixed=dict(O=[0,0],H=[20,20]),sweep_deg=57,step_deg=20,
                  compare=[dict(at_deg=45,point='B',xy_mm=[42/sqrt(2)]*2)])
        d=check(m)
        self.assertFalse(d['issues'])
        self.assertFalse(d['complete_cycle'])
        self.assertNotIn('closure_mm',d['trace']['B'])
        self.assertEqual(d['stations'][-1]['at_deg'],57)
        self.assertIn('incomplete_cycle',check(dict(m,closed_cycle=True))['issues'])
        m['compare'][0]['xy_mm']=[45,0]
        self.assertIn('B@45:position_conflict',check(m)['issues'])

    def test_mirror_branches_and_centres(self):
        for s in (1,-1):
            t=check(linkage(rocker(branch=s)))
            self.assertFalse(t['issues'])
            x,y=at(t,0,'B')
            self.assertAlmostEqual(x,18.5)
            self.assertAlmostEqual(y,s*sqrt(35**2-6.5**2))

    def test_the_return_leg_of_one_driver_can_be_new(self):
        first=crank(start=35,r=14,oscillate_deg=180)
        second=crank('X','H',-40,r=10,rotation='cw')
        m=linkage(rocker('X'),cranks=[first,second],closed_cycle=True,step_deg=45)
        t=check(m)
        self.assertTrue(t['complete_cycle'])
        self.assertFalse(t['issues'])
        self.assertEqual(at(t,45,'A'),at(t,315,'A'))
        self.assertGreater(dist(at(t,45,'B'),at(t,315,'B')),5)
        self.assertEqual(t['trace']['B']['closure_mm'],0)
        second['oscillate_deg']=180
        t=check(m)
        self.assertEqual(at(t,45,'B'),at(t,315,'B'))
        first['oscillate_deg']=second['oscillate_deg']=77
        t=check(dict(m,sweep_deg=154))
        self.assertTrue(t['complete_cycle'])
        self.assertEqual([r['at_deg'] for r in t['stations'] if r.get('reversal')],[77])

    def test_intermediate_failures_are_reported_before_plotting(self):
        m=linkage(slot(length=11.99),step_deg=180,cranks=[crank(start=10)])
        self.assertIn('B:guide_unreachable',check(m)['issues'])
        self.assertIn('B:toggle',check(linkage(slot(length=12)))['issues'])
        # Two opposed cranks are furthest apart at 160, not a graph division.
        cranks=[crank(start=20),crank('X','H',160,rotation='cw')]
        m=linkage(rocker('X',r=24.499),cranks=cranks,step_deg=90,resolution_mm=.0001)
        d=check(m)
        self.assertIn('B:circles_disjoint',d['issues'])
        self.assertTrue(any(r.get('analysis_only') and abs(r['at_deg']-160)<1.e-6
                            and 'unresolved' in r for r in d['stations']))
        with self.assertRaises(ValueError):draw_motion.render(m)

    def test_slotted_arm_length_and_ambiguity(self):
        arm=dict(kind='along',line=['A','H'],distance_mm=36,point='B',guide_inside=True)
        m=linkage(arm,step_deg=85,cranks=[crank(start=20)],resolution_mm=.0001)
        self.assertIn('B:guide_outside',check(m)['issues'])
        arm['distance_mm']=39
        self.assertFalse(check(m)['issues'])
        self.assertAlmostEqual(dist(at(check(m),85,'B'),at(check(m),85,'A')),39)
        m['fixed']['H']=[12,0]
        out=review_plan.review({'evidence_checks':[m]})
        self.assertIn('B:axis_ambiguous',out['evidence'][0]['issues'])
        self.assertIn('折返',out['ai_review']['tasks'][0]['reason'])

    def test_broken_question_is_not_guessed(self):
        j=slot()
        for m in [linkage(dict(j,branch=True)),linkage(dict(j,branch=0)),linkage(j,j),
                  linkage(dict(j,guide=['O','A'])),linkage(j,trace=['O']),
                  linkage(j,trace=['B','B']),linkage(j,step_deg=0),
                  linkage(j,cranks=[crank(oscillate_deg=0)]),linkage(j,closed_cycle=1),
                  linkage(j,compare=[dict(at_deg=0,point='B',xy_mm=[1,2])]*2)]:
            with self.assertRaises(ValueError):check(m)

    def test_svg_is_standalone_and_excludes_keys(self):
        m=linkage(slot())
        s=draw_motion.render(m)
        self.assertTrue(ElementTree.fromstring(s).get('width').endswith('mm'))
        m['compare']=[]
        with self.assertRaises(ValueError):draw_motion.render(m)
        c=dict(id='cam',kind='cam',phases=[[90,5,'parabolic'],[270,-5,'harmonic']])
        axis_graph=draw_motion.render(c,per_30_mm=8.75)
        self.assertIn('Displacement   1:1',axis_graph)
        self.assertIn('30° = 8.75 mm',axis_graph)
        self.assertIn('360° = 105 mm',axis_graph)
        with self.assertRaises(ValueError):draw_motion.render(c,stem=[62,6,5])
        c['geometry']=dict(start_deg=45,rotation='cw',base_mm=22,roller_mm=0)
        s=draw_motion.render(c,stem=[62,6,5],shaft_diameter_mm=10,pivot_label='P&Q')
        self.assertIn('P&amp;Q',s)
        c['geometry']['roller_mm']=4
        with self.assertRaises(ValueError):draw_motion.render(c,stem=[float('nan'),6,0])
        s=draw_motion.render(c,stem=[70,6,0])
        self.assertIn('270°',s)
        ElementTree.fromstring(s)

    def test_command_keeps_the_first_drawing(self):
        with tempfile.TemporaryDirectory() as tmp:
            q=Path(tmp)/'q.json'
            dest=q.with_suffix('.svg')
            q.write_text(json.dumps({'evidence_checks':[linkage(slot())]}),encoding='utf8')
            cmd=[sys.executable,'-B',draw_motion.__file__,'--input',str(q),'--id','motion',
                 '--output',str(dest)]
            self.assertEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            first=dest.read_bytes()
            self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
            self.assertEqual(dest.read_bytes(),first)
