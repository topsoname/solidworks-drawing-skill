"""Synthetic line art only. No answer sheet, external crop or part file."""
from importlib.util import find_spec
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless

from projection_rays import filter_for,_probes
from projection_panels import _point,_at


class Rays(TestCase):
    def test_crossing_is_not_evidence_of_visibility(self):
        horizontal=dict(a=(0,0),b=(100,0),visible=False)
        vertical=dict(a=(31.9,-50),b=(31.9,50),visible=True)
        probes=dict(_probes('U',{'F':[horizontal,vertical],'D':[horizontal]},.001))
        self.assertEqual(set(probes),{'F'})
        self.assertEqual(len(probes['F']),3)
        self.assertEqual(sum(not s for p,s in probes['F']),1)

    def test_covered_edge_cannot_supply_a_visible_stroke(self):
        rectangle=[(0.,0.),(32.,0.),(32.,21.),(0.,21.)]
        wall=(((0.,0.),0.),((32.,0.),0.),((32.,0.),25.),((0.,0.),25.))
        back=((0.,21.,10.),(32.,21.,10.))
        front=((0.,0.,10.),(32.,0.,10.))
        for visibility in (True,False):
            stroke=dict(a=(0.,10.),b=(32.,10.),visible=visibility)
            valid=filter_for('U',[rectangle],{'F':[stroke]},.001,_point,_at)
            self.assertEqual(valid({},[wall],{back}),not visibility)
            self.assertEqual(valid({},[wall],{front,back}),visibility)


def ring(points):
    return list(zip(points,points[1:]+points[:1]))


def example():
    return dict(F=dict(visible=ring([(0,0),(56,0),(56,36),(19,36),(19,14),(0,14)]),hidden=[]),
                U=dict(visible=ring([(0,0),(56,0),(56,21),(0,21)])+[((19,0),(19,21))],hidden=[]),
                R=dict(visible=ring([(0,0),(21,0),(21,36),(0,36)]),hidden=[((0,14),(21,14))]))


@skipUnless(all(find_spec(m)for m in ('OCP','PIL','cv2','numpy')),'requires local image and OCP extras')
class Options(TestCase):
    def setUp(self):
        from isometric_options import review
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name)
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'skills/solidworks-drawing/scripts'))
        import recover_views
        self.run_review=lambda job:review(job,self.folder,recover_views._recover)

    def sketch(self):
        from PIL import Image,ImageDraw,ImageOps
        def pt(p):
            x,y,z=p
            return round(150+3.5*(x-y)*math.sqrt(3)),round(550-3.5*(x+y)-7*z)
        page=Image.new('L',(521,578),255)
        pen=ImageDraw.Draw(page)
        front=[(0,0,0),(56,0,0),(56,0,36),(19,0,36),(19,0,14),(0,0,14)]
        pen.line(list(map(pt,front+[front[0]])),0,width=3)
        for p,q in zip(front[2:],front[3:]+front[:1]):
            a,b=(p[0],21,p[2]),(q[0],21,q[2])
            pen.line(list(map(pt,[p,a,b,q])),0,width=3)
        page.save(self.folder/'step.png')
        ImageOps.mirror(page).save(self.folder/'flip.png')
        pen.line([pt((0,0,0)),pt((56,0,36))],0,width=3)
        page.save(self.folder/'extra.png')
        return dict(given=example(),eyes=[[-1,-1,1]],
                    options=dict(reflected='flip.png',crease='extra.png',step='step.png'))

    def test_identifies_real_edge_and_extra_ink_at_locked_pose(self):
        job=self.sketch()
        before=json.dumps(job)
        out=self.run_review(job)
        self.assertEqual(json.dumps(job),before)
        json.dumps(out,allow_nan=False)
        self.assertEqual(out['candidate'],'step',out.get('reason'))
        self.assertFalse(out['complete'])
        self.assertGreater(out['scores']['crease']['unexplained'],.03)
        self.assertTrue(out['scores']['crease']['extra_at'])
        self.assertEqual(out['scores']['step']['eye'],[-1,-1,1])
        self.assertAlmostEqual(out['projection_evidence']['volume_mm3'],(56*36-19*22)*21)

    def test_near_tie_requires_review(self):
        job=self.sketch()
        job['options']['copy']='step.png'
        out=self.run_review(job)
        self.assertIsNone(out['candidate'])
        self.assertEqual(out['state'],'review')
        self.assertEqual(out['lead_margin'],0.)

    def test_no_answer_hint_omitted_hidden_or_invalid_direction(self):
        job=self.sketch()
        for new in (dict(answer='step'),dict(eyes=[[0,1,1]]),dict(options={'a':'step.png'})):
            with self.assertRaises(ValueError):self.run_review(dict(job,**new))
        del job['given']['R']['hidden']
        with self.assertRaises(ValueError):self.run_review(job)
