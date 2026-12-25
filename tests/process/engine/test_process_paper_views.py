"""Display checks on a synthetic camera, annotation, and unsaved sheet."""
from copy import deepcopy
from types import SimpleNamespace as NS
from unittest import TestCase
from process_paper_views import prepare_display
from process_rough_template import current_note


def sheet():
    camera=NS(Translation3=NS(ArrayData=[.04,-.011,0.]),Scale2=.75,EnableGraphicsUpdate=True)
    def zoom(x):camera.Scale2*=x
    camera.ZoomByFactor=zoom
    view=NS(GetName2='only',ModelToViewTransform=NS(ArrayData=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.10,.10,0.,.4]))
    info=NS(GetProperties2=[1,1,2.,5.,True,.29,.2])
    doc=NS(GetType=3,GetEditSheet=True,GetSheetNames=['one'],ActiveView=camera,
           GetCurrentSheet=info,ClearSelection2=lambda *_:None,ActivateView=lambda name:name=='',
           ViewZoomtofit2=lambda:setattr(camera,'Scale2',1.1),GraphicsRedraw2=lambda:None)
    api=dict(require_copy=lambda _:None,blank=lambda _: [view],call=lambda fn:fn())
    return doc,api


class Display(TestCase):
    def test_reopen_only_changes_the_camera(self):
        doc,api=sheet()
        expected=prepare_display(doc,api=api,zoom=.8)
        self.assertAlmostEqual(expected['scale'],.88)
        doc.ActiveView.Scale2=.23
        self.assertEqual(prepare_display(doc,api=api,zoom=.8,reference=expected),expected)
        for mode in ('window','scale','offset','model','reposition','disabled','blocked','selection'):
            with self.subTest(mode=mode):
                doc,api=sheet()
                if mode=='window':doc.ActiveView.Translation3.ArrayData[0]+=.0001
                if mode=='scale':doc.ViewZoomtofit2=lambda:None
                if mode=='offset':doc.GraphicsRedraw2=lambda:doc.GetCurrentSheet.GetProperties2.__setitem__(2,1)
                if mode=='model':doc.GetType=1
                if mode=='disabled':doc.ActiveView.EnableGraphicsUpdate=False
                if mode=='selection':doc.ActivateView=lambda name:False
                if mode=='blocked':doc.ActiveView.ZoomByFactor=lambda k:None
                if mode=='reposition':
                    row=api['blank'](doc)[0].ModelToViewTransform.ArrayData
                    doc.GraphicsRedraw2=lambda:row.__setitem__(9,row[9]+.001)
                with self.assertRaises(ValueError):
                    prepare_display(doc,api=api,zoom=.8,reference=expected)


def notes():
    display=NS(GetTextCount=2,GetTextAtIndex=lambda i:['One','Two'][i],
               GetTextAngleAtIndex=lambda i:0.,GetTextHeightAtIndex=lambda i:.003,
               GetTextPositionAtIndex=lambda i:[.034,.036-i*.004,0.])
    ann=NS(GetDisplayData=lambda:display,GetPosition=[.034,.04,0.])
    item=NS(GetText='One\r\nTwo',GetAnnotation=ann,GetExtent=[.0338,.0321,0.,.043,.0403,0.])
    return item,display


class Note(TestCase):
    def test_old_extent_after_move_is_remeasured_without_moving_text(self):
        obj,_=notes()
        current=deepcopy(obj.GetExtent)
        obj.GetExtent=[.13,.084,0.,.14,.092,0.]
        attempts=[]
        def refresh(page):
            attempts.append(page)
            obj.GetExtent=current
        api=dict(call=lambda fn:fn(),redraw=refresh)
        for _ in (0,1):
            self.assertEqual(current_note(1,obj,api=api),dict(
                position=[34.,40.,0.],extent=[33.8,32.1,0.,43.,40.3,0.]))
        self.assertEqual(attempts,[1])

    def test_persistent_wrong_text_or_baselines_are_not_cached(self):
        for case in ('rotated','extent','moved','old_display','missing'):
            with self.subTest(case=case):
                note,data=notes()
                if case=='rotated':data.GetTextAngleAtIndex=lambda i:1.57
                if case=='extent':note.GetExtent[1]=.035
                if case=='moved':data.GetTextPositionAtIndex=lambda i:[.031,.034,0.]
                if case=='old_display':data.GetTextAtIndex=lambda i:'old'
                if case=='missing':data.GetTextCount=0
                tracker=[]
                with self.assertRaises(ValueError):
                    current_note(2,note,api=dict(call=lambda fn:fn(),redraw=tracker.append))
                self.assertEqual(tracker,[2])
