"""A semicircle remains distinct when the same endpoints occur on both trims."""
from types import SimpleNamespace as Obj
from math import pi,sqrt
from unittest import TestCase
from turret_proof import _curve,VerifyError
from trimmed_arc import middle,from_proof
from association_guard import shape,nearest

VIEW=Obj(ModelToViewTransform=Obj(ArrayData=(1.,0.,0.,0.,1.,0.,0.,0.,1.,.1,.2,0.,.5)))


def make(half,reverse=1,sign=1):
    # The support has a shifted seam and would give the wrong mid.
    holder=Obj(CircleParams=(.016,.003,.02,0.,0.,sign,.013),Identity=3002,
               Evaluate2=lambda t,n:(.016,.003-half*.013,.02))
    param=Obj(StartPoint=(.016+reverse*.013,.003,.02),
              EndPoint=(.016-reverse*.013,.003,.02),UMinValue=pi,UMaxValue=2*pi)
    def touch(x,y,z):
        return (x,y,z) if (y-.003)*half>0 else param.EndPoint
    return Obj(GetCurve=holder,GetCurveParams3=param,GetClosestPointOn=touch)


def capture(e):
    return _curve(e.GetCurve,e.GetCurveParams3,lambda x:x,e)


class TrimmedArc(TestCase):
    def test_correct_side_nearest_and_proof(self):
        for s in (1,-1):
            for orientation in (1,-1):
                for sense in (1,-1):
                    e=make(s,orientation,sense)
                    projected=shape(VIEW,e)
                    goal=(108,201.5+6.5*s)
                    self.assertAlmostEqual(nearest(projected,goal)[1],0.)
                    self.assertGreater(nearest(projected,(108,201.5-6.5*s))[1],6.5)
                    self.assertEqual(capture(e),capture(make(s)))
                    self.assertEqual(from_proof(capture(e)),[16.,3.+13.*s,20.])
        self.assertNotEqual(capture(make(1)),capture(make(-1)))

    def test_ambiguous_support_cannot_substitute_for_a_trim(self):
        for query in (lambda *p:p,lambda *p:None,lambda *p:(0.,0.,0.)):
            e=make(1)
            e.GetClosestPointOn=query
            self.assertIsNone(shape(VIEW,e))
            with self.assertRaises(VerifyError):capture(e)

    def test_quarter_and_reflex_same_chord(self):
        params=(0.,0.,0.,0.,0.,1.,.02)
        edge=Obj(GetClosestPointOn=lambda *p:p)
        for h,d in [(1,.5*pi),(-1,1.5*pi)]:
            x,y,z=middle(edge,params,(.02,0.,0.),(0.,.02,0.),d)
            self.assertAlmostEqual(x,h*.01*sqrt(2))
            self.assertAlmostEqual(y,x)
            self.assertEqual(z,0.)
        self.assertIsNone(middle(edge,params,(.02,0.,0.),(0.,.02,0.),pi))
