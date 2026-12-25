"""Coordinates here describe generated primitives and are not a question bank."""
from copy import deepcopy
from importlib.util import find_spec
from math import dist,sqrt
from unittest import TestCase,skipUnless
from xml.etree import ElementTree
from projection_axon import _change,solve
from projection_support import carriers,diagnose,inspect
from view_envelope import prepare


def ring(*pts):return list(zip(pts,pts[1:]+pts[:1]))


def rect(w,h):return dict(visible=ring((0,0),(w,0),(w,h),(0,h)),hidden=[])


def job():return dict(given=dict(F=rect(41,17),U=rect(41,12)),style='cabinet')


class Support(TestCase):
    def test_stations_do_not_prove_a_diagonal(self):
        q=job()['given']
        rows=prepare(q,.001)[0]
        edges=carriers(rows,.001)
        # The end points both occur on the projected box but the crease
        # connecting them would also leave traces in F or U.
        self.assertEqual(diagnose(edges,{'visible':[((0,0),(41,17))]},'F',.001)['state'],'review')
        self.assertEqual(diagnose(edges,{'visible':[((0,17),(41,17))]},'F',.001)['state'],'covered')
        del q['F']['hidden']
        self.assertIsNone(carriers(prepare(q,.001)[0],.001))
        self.assertEqual(diagnose(None,{},'R',.001)['state'],'unavailable')

    def test_part_of_an_overrun_is_still_supported_and_signs_are_respected(self):
        rows=prepare(job()['given'],.001)[0]
        ink=carriers(rows,.001)
        a,b=(-14,17),(-6,17)
        d=diagnose(ink,{'visible':[(a,b)]},'L',.001)
        self.assertAlmostEqual(d['unsupported_mm'],2)
        self.assertAlmostEqual(diagnose(ink,{'hidden':[(a,b)]},'R',.001)['unsupported_mm'],8)

    def test_occlusion_change_on_a_single_edge_does_not_invent_vertex(self):
        q=job()['given']
        q['L']=dict(visible=ring((-12,0),(0,0),(0,17),(-12,17))+[((-12,0),(-6,8.5))],
                    hidden=[((-6,8.5),(0,17))])
        # An edge running on a constant X end can project over two boundary
        # lines in F and U. This is not a witness that the switch is valid.
        self.assertEqual(inspect(prepare(q,.001)[0],'L',.001)['state'],'covered')

    def test_one_anchor_repairs_every_segment_or_none(self):
        from view_corrections import review
        mid=(7,3)
        viewers=[(0,0),(12,0),(12,8),(0,8)]
        actual=[dict(a=p,b=mid,visible=k!=2) for k,p in enumerate(viewers)]
        draft={'visible':[[list(p),[5,4]] for k,p in enumerate(viewers) if k!=2],
               'hidden':[[[5,4],[12,8]]]}
        result=review(actual,draft,epsilon=.001)
        joint=result['joint_review']
        self.assertEqual(joint['original'],(5,4))
        for value,expected in zip(joint['proposed'],mid):
            self.assertAlmostEqual(value,expected,places=5)
        self.assertEqual(len(joint['strokes']),4)
        self.assertEqual(review(actual,joint['corrected'],epsilon=.001)['status'],'agrees')
        draft['hidden']=[]
        self.assertNotIn('joint_review',review(actual,draft,epsilon=.001))

    def test_single_unattached_end_and_a_swapped_style_are_not_repairs(self):
        from projection_support import single_joint
        a,b,c=(0,0),(12,0),(2,4)
        observed=[dict(a=a,b=b,visible=True),dict(a=b,b=c,visible=True)]
        self.assertIsNone(single_joint({'visible':[(a,b),(b,(3,5))]},observed,.001))
        self.assertIsNone(single_joint({'visible':[(a,(9,3))],'hidden':[((9,3),c)]},observed,.001))

    def test_partial_depth_and_true_axis_scales(self):
        for name,factor in [('isometric',1),('cabinet',.5)]:
            lift=_change(name)
            for i,p in enumerate([(1,0,0),(0,1,0),(0,0,1)]):
                x,_,z=lift(p)
                self.assertAlmostEqual(dist((0,0),(x,z)),factor if i==1 else 1)
                if i==1:self.assertLess(x,0)
        with self.assertRaises(ValueError):_change('perspective')

    def test_invalid_input_does_not_reach_geometry_engine(self):
        for opts in (dict(draft=[]),dict(draft_epsilon=.1),dict(draft=[[[1,0],[1,0]]]),
                     dict(answer='yes'),dict(scale=0),dict(style='other')):
            with self.assertRaises(ValueError):solve(dict(job(),**opts),self.fail)


@skipUnless(find_spec('OCP'),'requires cadquery-ocp')
class Axon(TestCase):
    def run_job(self,q):
        from recover_views import _recover
        return solve(q,_recover,sheet=True)

    def test_cabinet_front_plane_keeps_dimensions_hidden_corner_removed(self):
        q=job()
        s=12*sqrt(.125)
        a,b,c,d=(0,0),(41,0),(41,17),(0,17)
        e,f,g=(-s,s),(-s,s+17),(41-s,s+17)
        q['draft']=ring(a,b,c,d)+[(e,a),(e,f),(f,d),(f,g),(g,c)]
        before=deepcopy(q)
        out,svg=self.run_job(q)
        self.assertEqual(q,before)
        self.assertEqual(out['matches'],[1])
        self.assertEqual(out['support']['state'],'covered')
        self.assertEqual(len(out['images'][0]['visible']),9)
        self.assertEqual(out['candidates'][0]['draft_difference']['length'],0)
        self.assertNotIn('#c64c02',svg)
        ElementTree.fromstring(svg)

    def test_ink_does_not_feed_back_into_reconstruction(self):
        q=job()
        base,_=self.run_job(q)
        q['draft']=base['images'][0]['visible']+[((0,0),(41,17))]
        report,svg=self.run_job(q)
        self.assertEqual(report['images'],base['images'])
        self.assertEqual(report['matches'],[])
        self.assertEqual(report['state'],'review')
        self.assertAlmostEqual(report['support']['unsupported_mm'],dist((0,0),(41,17)))
        self.assertIn('#c64c02',svg)
        self.assertIn('>D<',svg)

    def test_different_models_need_not_have_different_images(self):
        from recover_views import _recover
        def repeat(job):
            self.assertEqual(set(job),{'given','epsilon'})
            state,models=_recover(job)
            self.assertGreater(len(models),1)
            return state,models+models
        q=dict(job(),style='isometric')
        data,_=solve(q,repeat)
        self.assertEqual(data['state'],'ambiguous')
        count=len(data['candidates'])//2
        self.assertGreater(count,1)
        self.assertEqual(data['images'][0]['candidates'],[1,1+count])
        for group in data['images']:
            ids=group['candidates']
            self.assertEqual({n+count for n in ids if n<=count},{n for n in ids if n>count})
        self.assertFalse(data['complete'])

    def test_partial_reference_does_not_prove_an_unsupported_crease(self):
        q=job()
        del q['given']['U']['hidden']
        out,_=self.run_job(dict(q,draft=[((0,0),(41,17))]))
        self.assertEqual(out['support']['state'],'unavailable')
        self.assertEqual(out['state'],'review')
