"""Check incomplete-view exercises without inspecting withheld linework."""
from math import radians,sqrt
from unittest import TestCase
from projection_choices import _settings,_resolve,_conflict,locate
from projection_sources import plans,crop
from projection_frame import register


class SourceArea(TestCase):
    def test_no_evidence_from_missing_portion(self):
        views={'end':dict(placement='right',hidden=True,window=[-2,-3,7,8])}
        for q in (dict(a=[3,1],b=[3,18]),dict(center=[1,2],radius=5),
                  dict(center=[2,4],semi_major=5,semi_minor=2,rotation_deg=60)):
            with self.assertRaises(ValueError):
                _settings(dict(end=dict(views['end'],checks=[dict(q,id='z',expect='absent')])),2.)
        ok=dict(center=[2,4],semi_major=3,semi_minor=2,rotation_deg=60)
        _settings(dict(end=dict(views['end'],checks=[dict(ok,id='q',expect='visible')])),2.)
        for s in (dict(window=[1,0,-1,1]),dict(placement='wrong'),dict(frame={})):
            with self.assertRaises(ValueError):_settings(dict(end=dict(views['end'],**s)),2.)

    def test_crop_line_and_ellipse(self):
        u=dict(center=[0,0],semi_major=7,semi_minor=4,rotation_rad=0,
               start_rad=0,sweep_rad=radians(360),visible=True)
        a,b=crop([dict(a=[-10,2],b=[5,2],visible=False),u],[0,0,9,8])
        self.assertAlmostEqual(a['a'][0],0.)
        self.assertAlmostEqual(b['sweep_rad'],radians(90))

    def test_no_mixture_of_first_and_third_angle(self):
        views={'F':{},'one':dict(placement='above'),'two':dict(placement='right')}
        data,_=plans(views,None)
        self.assertEqual(data,dict(first=dict(F='F',one='D',two='L'),third=dict(F='F',one='U',two='R')))
        self.assertEqual(list(plans(views,'first')[0]),['first'])
        with self.assertRaises(ValueError):plans(views,'either')

    def test_roll_display_precision_and_marker(self):
        def state(eye,right,angle,d):
            return register('A',dict(frame=dict(parent='F',eye=eye,right=right,
                shown_rotation_deg=angle,rotation_decimals=d)))[1]['status']
        self.assertEqual(state([1,0,2],[2,0,-1],26.57,2),'agrees')
        self.assertEqual(state([1,0,2],[2,0,-1],26.56,2),'disagrees')
        self.assertEqual(state([1,0,200],[200,0,-1],0,0),'disagrees')
        with self.assertRaises(ValueError):state([1,0,2],[2,0,-1],26.57,1)

    def test_small_set_to_reread(self):
        def wrong(i):return dict(view='F',id=i,status='disagrees')
        r=_conflict({'a':[wrong('x')],'b':[wrong('x'),wrong('w')],'c':[wrong('z'),wrong('w')]})
        self.assertEqual(len(r),2)
        self.assertEqual(next(q['sole_mismatch'] for q in r if q['id']=='x'),['a'])
        self.assertEqual({k for q in r for k in q['contradicts']},{'a','b','c'})


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Ax2,gp_Dir,gp_Pnt
except ImportError:
    pass
else:
    class PairedViews(TestCase):
        def test_directions_with_one_body_and_a_filled_region(self):
            stock=BRepPrimAPI_MakeBox(gp_Pnt(-12,-12,0),gp_Pnt(12,12,24)).Shape()
            bore=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(14,0,16),gp_Dir(-1,0,0)),3.,11.).Shape()
            models=dict(blank=BRepAlgoAPI_Cut(stock,bore).Shape())
            v=dict(placement='right',hidden=True,window=[-12.,0.,12.,10.])
            self.assertEqual(locate(models,dict(end=v))['state'],'review')
            v['window'][-1]=24.
            r=locate(models,dict(end=v))
            self.assertEqual(r['state'],'inspect')
            v['checks']=[dict(id='rim',center=[0,16],radius=3.,expect='hidden')]
            r=locate(models,dict(end=v))
            self.assertEqual(r['solution'],dict(model='blank',method='first',directions=dict(end='L')))
            v2=dict(v,placement='left')
            r=locate(models,dict(end=v,opposite=v2))
            self.assertEqual(r['state'],'conflict')
            self.assertEqual(len(r['recheck']),2)
            self.assertEqual({q['view'] for q in r['recheck']},{'end','opposite'})
