"""Temporary SOLIDWORKS display adjustments for native silhouette selection.

Only the interactive window changes. The sheet, model, projected view and
dimension anchors must retain their original locations and scale.
"""
from math import dist, isfinite
from process_chain import require


def offsets(flip=False):
    # Alternative screen samples in paper mm, never a drawing tolerance.
    for x,y in ((0.,.4),(0.,-.4),(.5,0.),(.1,-.1)):
        yield (y,x) if flip else (x,y)


class Window:
    def __init__(self,doc,view,call):
        self.doc=doc
        self.view=view
        self.active=doc.ActiveView
        self.call=call
        self.factor=self.active.Scale2
        self.translation=self.active.Translation3
        self.original=list(self.translation.ArrayData)
        self.matrix=list(view.ModelToViewTransform.ArrayData)
        require(len(self.original)==3 and self.factor>0 and len(self.matrix)>=13 and
                all(isfinite(x) for x in self.original+self.matrix),'原始显示状态无效')
        self.offsets=[]
        self.panned=False
        self.changed=False

    def _check(self):
        current=list(self.view.ModelToViewTransform.ArrayData)
        require(len(current)==len(self.matrix) and dist(current,self.matrix)<1.e-9,
                '调整屏幕显示时原生投影发生变化')

    def _clear(self):
        self.doc.ClearSelection2(True)
        require(self.doc.ActivateView(''),'未能返回图纸显示区')

    def _pan(self,x,y):
        self.active.Translation3=self.translation
        if x or y:
            self.active.TranslateBy(x*.001*self.factor,y*.001*self.factor)

    def pan(self,xy):
        self._clear()
        self.changed=True
        if abs(self.active.Scale2-self.factor)>1.e-9:
            self.active.ZoomByFactor(self.factor/self.active.Scale2)
        self.panned=True
        self.offsets.append(list(xy))
        self._pan(*xy)
        self.call(self.doc.GraphicsRedraw2)
        self._check()

    def zoom(self,ratio):
        self._clear()
        self.changed=True
        if self.panned:
            self._pan(0.,0.)
            self.panned=False
        self.active.ZoomByFactor(self.factor*ratio/self.active.Scale2)
        self.call(self.doc.GraphicsRedraw2)
        self._check()

    def restore(self):
        self.doc.ClearSelection2(True)
        if self.changed:
            self._clear()
            if abs(self.active.Scale2-self.factor)>1.e-9:
                self.active.ZoomByFactor(self.factor/self.active.Scale2)
            self.active.Translation3=self.translation
            self.call(self.doc.GraphicsRedraw2)
            require(abs(self.active.Scale2-self.factor)<1.e-7 and
                    dist(list(self.active.Translation3.ArrayData),self.original)<1.e-8,
                    '无法复原显示位置或窗口比例')
        self._check()
