from types import SimpleNamespace as NS
from unittest import TestCase

from process_outline_window import Window
from process_turning_axis import _Miss, _preflight


class Display:
    def __init__(self):
        self.Scale2=.84
        self.Translation3=NS(ArrayData=[.00006,.004,0.])
        self.redrawn=0

    def TranslateBy(self,x,y):
        a,b,c=self.Translation3.ArrayData
        self.Translation3=NS(ArrayData=[a+x,b+y,c])

    def ZoomByFactor(self,ratio):
        self.Scale2*=ratio
        self.TranslateBy(.003,-.002)


def window():
    screen=Display()
    transform=NS(ArrayData=[1.,0,0,0,1.,0,0,0,1.,.05,.12,1.,.5,0,0,0])
    view=NS(ModelToViewTransform=transform)
    def render():screen.redrawn+=1
    doc=NS(ActiveView=screen,ClearSelection2=lambda v:None,GraphicsRedraw2=render,
           ActivateView=lambda key:key=='')
    return Window(doc,view,lambda f:f())


class OutlineWindow(TestCase):
    def test_pan_and_zoom_do_not_move_the_sheet(self):
        for vertical in (True,False):
            w=window()
            before=w.matrix[:]
            checked=[]
            def trial(visible):
                checked.append(w.active.Translation3.ArrayData)
                if len(checked)<3:
                    raise _Miss()
            self.assertEqual(_preflight(w.zoom,trial,False,pan=w.pan,vertical=vertical),[1.])
            self.assertEqual(len(w.offsets),2)
            self.assertEqual(len(checked),3)
            i=int(not vertical)
            self.assertGreater(checked[1][i],w.original[i])
            self.assertAlmostEqual(checked[2][i]-w.original[i],w.original[i]-checked[1][i])
            self.assertEqual(checked[2][1-i],w.original[1-i])
            w.restore()
            self.assertEqual(w.active.Translation3.ArrayData,w.original)
            self.assertEqual(w.view.ModelToViewTransform.ArrayData,before)
            self.assertEqual(w.active.Scale2,w.factor)

    def test_fall_back_to_zoom_and_restore_after_failure(self):
        w=window()
        def absent(displayed):raise _Miss()
        with self.assertRaises(ValueError):
            try:_preflight(w.zoom,absent,False,pan=w.pan)
            finally:w.restore()
        self.assertEqual(len(w.offsets),4)
        self.assertAlmostEqual(w.active.Scale2,w.factor)
        self.assertEqual(w.active.Translation3.ArrayData,w.original)

    def test_never_change_a_valid_or_section_view(self):
        for section in (True,False):
            w=window()
            _preflight(w.zoom,lambda displayed:None,section,pan=w.pan)
            w.restore()
            self.assertEqual(w.active.redrawn,0)
            self.assertFalse(w.changed)

    def test_detect_actual_motion_of_the_drawing_object(self):
        w=window()
        w.view.ModelToViewTransform.ArrayData[9]-=.00002
        with self.assertRaisesRegex(ValueError,'投影'):w.pan((.1,.2))
        with self.assertRaisesRegex(ValueError,'投影'):w.restore()
        self.assertEqual(w.active.Translation3.ArrayData,w.original)
