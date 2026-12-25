from math import radians
from unittest import TestCase, skipUnless
from projection_choices import locate, _resolve, _settings

try:
    from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
except ImportError:BRepPrimAPI_MakeBox=None


def segment(a,b,y=2,hidden=False):
    return dict(a=[a,y],b=[b,y],visible=not hidden)


def result(shapes,checked=None,minimum=2.,scale=1.):
    spec=dict(hidden=True,scale=scale,checks=checked or [])
    _settings({'U':spec},minimum)
    return _resolve(dict(U=shapes),dict(U=spec),minimum)


class Intervals(TestCase):
    def test_single_span_can_decide_three_ways(self):
        scene=dict(open=([],0),solid=([segment(-1,9,hidden=True)],0),
                   edge=([segment(-1,9,hidden=True),segment(7,0)],0))
        one=result(scene)
        self.assertIsNone(one['selected'])
        q,=one['inspect']
        self.assertEqual(q['predictions'],dict(open='absent',solid='hidden',edge='visible'))
        self.assertLess(q['trace']['b'][0],7)
        self.assertGreater(q['trace']['a'][0],0)
        with self.assertRaises(ValueError):result(scene,[q['trace']])
        for name,state in q['predictions'].items():
            r=result(scene,[dict(q['trace'],expect=state)])
            self.assertEqual(r['selected'],name)
            self.assertEqual(r['inspect'],[])

    def test_uninformative_caps_and_coincident_edges(self):
        a=[segment(0,10),segment(4,11,hidden=True)]
        b=[segment(0,8),segment(10,8),segment(10,11,hidden=True)]
        scene=dict(a=(a,0),b=(b,0))
        self.assertEqual(result(scene)['state'],'review')
        b.append(segment(11,12))
        self.assertEqual(result(scene)['inspect'],[])
        self.assertEqual(result(scene,scale=3)['inspect'][0]['span_on_sheet_mm'],3.)

    def test_circular_wrap_and_unknown_spline(self):
        arc=dict(start_rad=radians(342),sweep_rad=radians(30),radius=13,
                 center=[-6,11],visible=True)
        data=dict(bore=([arc],0),plate=([],0))
        q,=result(data,minimum=5)['inspect']
        self.assertGreater(q['trace']['start_deg']+q['trace']['sweep_deg'],360)
        r=result(data,[dict(q['trace'],expect='visible')])
        self.assertEqual(r['selected'],'bore')
        data['plate']=([],1)
        self.assertEqual(result(data)['unseparated'],[['bore','plate']])
        self.assertIsNone(result(data,[dict(q['trace'],expect='visible')])['selected'])

    def test_ambiguous_unsupported_spans_cannot_eliminate(self):
        q=dict(id='a',a=[0,2],b=[12,2],expect='visible')
        r=result(dict(a=([segment(0,12)],0),b=([segment(0,6)],1)),[q])
        self.assertIsNone(r['selected'])
        self.assertEqual(r['status']['b'],'unresolved')

    def test_two_independent_observations_and_conflict(self):
        h=[segment(1,13)]
        v=[segment(-5,2,y=-1)]
        data=dict(a=(h,0),b=(v,0),c=(v+h,0))
        x,y=result(data)['inspect']
        self.assertEqual(x['span_on_sheet_mm'],12)
        q=dict(x['trace'],expect='visible')
        r=result(data,[q])
        self.assertEqual(r['remaining'],['a','c'])
        self.assertNotEqual(r['inspect'][0]['trace']['id'],q['id'])
        no=result(data,[dict(q,expect='absent'),dict(y['trace'],expect='absent')])
        self.assertEqual(no['state'],'conflict')
        self.assertIsNone(no['selected'])

    def test_unspecified_or_incompatible_hidden_style_is_not_evidence(self):
        q=dict(id='a',a=[0,2],b=[12,2],expect='hidden')
        for spec in ({},{'hidden':False,'checks':[q]},{'hidden':1},
                     {'hidden':True,'scale':0},{'hidden':False,'layers':[]}):
            with self.assertRaises(ValueError):_settings({'F':spec},1.)


@skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class Models(TestCase):
    def setUp(self):
        blank=BRepPrimAPI_MakeBox(13.,15.,9.).Shape()
        tool=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(5.,6.,-1.),gp_Dir(0.,0.,1.)),3.,6.).Shape()
        pocket=BRepAlgoAPI_Cut(blank,tool).Shape()
        self.scene=dict(full=blank,pocket=pocket)

    def test_an_invisible_cut_is_not_proven_by_an_outline(self):
        only={'U':dict(hidden=False)}
        result=locate(self.scene,only)
        self.assertEqual(result['state'],'review')
        self.assertEqual(result['unseparated'],[['full','pocket']])
        only['U']['hidden']=True
        q,=locate(self.scene,only)['inspect']
        self.assertAlmostEqual(q['trace']['radius'],3.)
        self.assertEqual(q['predictions']['pocket'],'hidden')
        only['U']['checks']=[dict(q['trace'],expect='absent')]
        self.assertEqual(locate(self.scene,only)['selected'],'full')
        only['U']['hidden']=False
        self.assertIsNone(locate(self.scene,only)['selected'])

    def test_visible_opening_precedes_hidden_arc_and_uses_signed_frame(self):
        plan=dict(U=dict(hidden=True),D=dict(hidden=False))
        q,=locate(self.scene,plan)['inspect']
        self.assertEqual(q['view'],'D')
        self.assertEqual(q['trace']['center'],[5.,-6.])
        plan['D']['checks']=[dict(q['trace'],expect='visible')]
        self.assertEqual(locate(self.scene,plan)['selected'],'pocket')
