"""All examples are abstract print tests with invented dimensions."""
from fractions import Fraction as F
from types import SimpleNamespace as NS
from unittest import TestCase

from process_rough_scale import print_widths, choices, factor, fit_rectangles, lettering, native_scale, read_scale


def observe(k=.5):
    return dict(scale=k,matrix=[1,0,0,0,1,0,0,0,1,.2,.3,.03,k,0,0,0],ratio=[1,1/k])


class ScaleTests(TestCase):
    def test_both_directions_and_unscaled_allowances(self):
        self.assertEqual(fit_rectangles([660,255],[340,150],fixed=(10,30)),F(8,17))
        self.assertEqual(fit_rectangles([660,255],[340,151],fixed=(10,12)),F(1,2))
        self.assertEqual(fit_rectangles([660,255],[340,151],fixed=(11,12)),F(329,660))
        v=choices(F(1,3),F(329,660))
        self.assertEqual([a['title'] for a in v],['1:2.5','1:3'])
        self.assertEqual(choices(.21,.49,extra=False),[])

    def test_equal_bound_and_large_and_small_decades(self):
        for k in (F(2,3),F(1,60),F(40),F(2),F(1,5000),F(1,150),F(10000)):
            group=choices(k,k)
            self.assertEqual(len(group),1)
            self.assertEqual(factor(group[0]['ratio']),k)
        self.assertFalse(choices(F(1,9),F(1,9)))
        self.assertEqual(lettering([8,16]),'1:2')
        self.assertEqual(lettering([1,.4]),'2.5:1')
        primary=choices(.1,10,extra=False)
        self.assertEqual([x['factor']for x in primary],[10,5,2,1,.5,.2,.1])

    def test_invalid_or_missing_dimensions(self):
        for bad in (False,None,-2,0,float('nan'),float('inf')):
            with self.assertRaises(ValueError):factor([bad,1])
        with self.assertRaises(ValueError):fit_rectangles([3,4],[30,35],fixed=(30,2))
        with self.assertRaises(ValueError):fit_rectangles([3,4],[30,35],fixed=(-1,2))
        with self.assertRaises(ValueError):read_scale([1,2],sheet=[1,2],title='1:2',views={})

    def test_sheet_title_and_matrix_are_independent(self):
        def check(text,main=None):
            return read_scale([1,2],sheet=[1,2],title=text,
                              views={'front':main or observe(),'section':observe()})
        for value in ('1:2','1∶2','1 ： 2.0'):
            self.assertTrue(check(value)['complete'])
        for raw in ('1:3','1:0','half','',None,'2:1','1:2 ratio'):
            self.assertEqual([q['kind'] for q in check(raw)['checkpoints']],['title_scale'])
        v=observe()
        v['matrix'][12]=.25
        v['ratio']=[1.,4.]
        wrong=check('1:2',v)
        self.assertEqual([a['kind']for a in wrong['checkpoints']],['transform_scale','view_ratio'])
        self.assertTrue(all(a['view']=='front'for a in wrong['checkpoints']))
        mismatch=read_scale([1,2],sheet=[1,3],title='1:2',views={'front':observe()})
        self.assertEqual([a['kind']for a in mismatch['checkpoints']],['sheet_scale'])

    def test_native_wrapper_reads_each_view(self):
        v=NS(GetName2='X',ScaleDecimal=.5,ScaleRatio=[1.,2.],
             ModelToViewTransform=NS(ArrayData=observe()['matrix']))
        sheet=NS(GetProperties2=[0,0,1.,2.,1.,.25,.18,0])
        self.assertTrue(native_scale(sheet,[v],'1:2',[1,2])['complete'])
        with self.assertRaises(ValueError):native_scale(sheet,[v,v],'1:2',[1,2])
        v.ModelToViewTransform.ArrayData[12]=.2
        self.assertFalse(native_scale(sheet,[v],'1:2',[1,2])['complete'])

    def test_native_width_is_the_selected_pen_or_custom_value(self):
        class Widths:
            visible=3
            def GetUserPreferenceInteger(self,key,opt):
                return {53:self.visible,63:0}[key]
            def GetUserPreferenceDouble(self,key,opt):
                return {48:.00013,51:.00042,89:.00037}[key]
        doc=Widths()
        self.assertAlmostEqual(print_widths(doc)['line_mm'],.42)
        doc.visible=10
        self.assertAlmostEqual(print_widths(doc)['line_mm'],.37)
        self.assertAlmostEqual(print_widths(doc)['dimension_mm'],.13)
        for unsupported in (9,8,-1,False):
            doc.visible=unsupported
            with self.assertRaises(ValueError):print_widths(doc)
