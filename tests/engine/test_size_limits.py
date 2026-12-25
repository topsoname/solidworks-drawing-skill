"""公差带和带符号偏差在原生写入及复开之间保持同一含义。"""
from decimal import Decimal
from math import radians, nan
from types import SimpleNamespace as Obj
import unittest

from size_limits import fit_fields, read_fit, specification, fit_interval
from turret_writer import apply_tolerance
from turret_verify import _dimension


class Tolerance:
    Type=0
    GetMaxValue=GetMinValue=0.
    GetHoleFitValue=GetShaftFitValue=''
    GetFontUseDimension=True
    def SetValues(self,lo,hi):
        self.GetMinValue,self.GetMaxValue=lo,hi
    def SetFitValues(self,hole,shaft):
        self.GetHoleFitValue,self.GetShaftFitValue=hole,shaft
        return True
    def SetFont(self,*args):pass
    def SetFitFont(self,*args):pass


class Display:
    GetOverride=IsHoleCallout=ShowParenthesis=False
    SolidLeader=True
    ArrowSide=GetPrimaryPrecision2=0
    GetPrimaryTolPrecision2=3
    def __init__(self,typ=6):
        self.Type2=typ
        self.value=Obj(Tolerance=Tolerance(),SystemValue=.024,GetArcEndCondition=lambda i:0)
    def GetText(self,i):return ''
    def GetDimension2(self,i):return self.value
    def SetPrecision3(self,p,alt,tp,ta):
        self.GetPrimaryPrecision2,self.GetPrimaryTolPrecision2=p,tp


class Limits(unittest.TestCase):
    def test_symbol_on_correct_member(self):
        for name in ('J6','K6','H7','js6','h6','g5','f7','CD9','zc10','ZC10'):
            self.assertEqual(fit_fields(name),(name,'') if name.isupper() else ('',name))
        for name in ('','H','H7/h6','H7 ','h+8','I7','XG4','H42','Js8','g0.1','Ｈ７',7):
            with self.assertRaises(ValueError):fit_fields(name)

    def test_deviation_signs_are_not_lost(self):
        for name,limits in [('m6',[.004,.017]),('P7',[-.035,-.014]),('e7',[-.061,-.040]),
                            ('H7',[0,.021]),('h6',[-.013,0]),('JS6',[-.0065,.0065])]:
            di=Display()
            apply_tolerance(di,dict(fit=name,limits=limits))
            tol=di.value.Tolerance
            self.assertEqual(read_fit(tol),fit_fields(name))
            self.assertAlmostEqual(tol.GetMaxValue*1000,limits[1])
            self.assertAlmostEqual(tol.GetMinValue*1000,limits[0])
            self.assertEqual(tol.Type,8)
            saved=_dimension(di,None)['tolerance']
            self.assertEqual(saved['fit'],list(fit_fields(name)))
            tol.SetFitValues(*read_fit(tol)[::-1])
            self.assertNotEqual(saved,_dimension(di,None)['tolerance'])

    def test_preserve_fit_when_only_precision_changes(self):
        di=Display()
        apply_tolerance(di,dict(fit='h6',limits=[-.013,0]))
        prior=_dimension(di,None)['tolerance']
        apply_tolerance(di,dict(precision=1),existing=True)
        self.assertEqual(_dimension(di,None)['tolerance'],prior)
        self.assertEqual(di.GetPrimaryTolPrecision2,3)
        self.assertEqual(di.GetPrimaryPrecision2,1)

    def test_degree_input_and_symmetric_values(self):
        di=Display(3)
        apply_tolerance(di,dict(tol=2,limits=[-.1,.2]))
        self.assertAlmostEqual(di.value.Tolerance.GetMinValue,-radians(.1))
        self.assertAlmostEqual(di.value.Tolerance.GetMaxValue,radians(.2))
        for lo in (0,-.5):
            apply_tolerance(di,dict(tol=4,limits=[lo,.5]))
            self.assertAlmostEqual(di.value.Tolerance.GetMinValue,-radians(.5))

    def test_invalid_specs_leave_existing_dimension_alone(self):
        for spec in [dict(tol=2),dict(tol=2,limits=[1,0]),dict(tol=8),dict(tol=2,limits=[nan,.1]),
                     dict(fit='H6',limits=[-.1,.1]),dict(fit='h7',limits=[-.1,.1]),
                     dict(fit='js6',limits=[-.01,.02]),dict(fit='H7',tol=0),
                     dict(tol=1,limits=[-.1,.1]),dict(tol=4,limits=[-.5,.1]),
                     dict(precision=-3),dict(fit='F6'),dict(fit='g7',limits=[0,0])]:
            with self.subTest(spec=spec):
                di=Display()
                di.value.Tolerance.Type=1
                with self.assertRaises(ValueError):apply_tolerance(di,spec,existing=True)
                self.assertEqual(di.value.Tolerance.Type,1)
        for typ in (3,5,10):
            with self.assertRaises(ValueError):specification(dict(fit='H7',limits=[0,.021]),typ)

    def test_clearance_or_interference_reverses_extrema(self):
        for h,s,want in [([0,.021],[-.020,-.007],('.007','.041')),
                         ([0,.021],[.002,.015],('-.015','.019')),
                         ([0,.021],[.028,.041],('-.041','-.007'))]:
            self.assertEqual(fit_interval(h,s),tuple(map(Decimal,want)))
