"""First angle tests are independent of native session handles and example parts."""
from itertools import combinations, product
from math import hypot
import unittest

from turret_engine import view_plan
from turret_projection import BASE, validate, place
from turret_scene import arrangement


SHEET = [11., 12., 1., 2., 1., 1.189, .841]
ORIENT = dict(F=(1,0,0,0,1,0,0,0,1), R=(0,0,1,0,1,0,-1,0,0),
              B=(-1,0,0,0,1,0,0,0,-1), L=(0,0,-1,0,1,0,1,0,0),
              D=(1,0,0,0,0,-1,0,1,0), U=(1,0,0,0,0,1,0,-1,0))
CENTERS = dict(F=(370,430), R=(125,430), L=(610,430), B=(850,430),
               U=(370,165), D=(370,705))


def project(a, pt):
    return [1000*(a[i+9]+sum(t*v for t,v in zip(pt,a[i:9:3]))*a[12]) for i in range(3)]


def matrices():
    return {k:[*o,x/1000,y/1000,0,.5] for k,o in ORIENT.items()
            for x,y in [CENTERS[k]]}


class View:
    def __init__(self,a):
        self.ArrayData=a
        self.ModelToViewTransform=self
        self.moves=0

    @property
    def Position(self):
        return self.ArrayData[9:11]

    @Position.setter
    def Position(self,pos):
        self.ArrayData[9:11]=pos
        self.moves+=1


class FirstAngle(unittest.TestCase):
    def test_direction_switches(self):
        validate(matrices(),CENTERS,SHEET)
        for k,l in (('L','R'),('U','D'),('B','F')):
            m=matrices()
            m[k][:9],m[l][:9]=m[l][:9],m[k][:9]
            with self.assertRaises(ValueError):
                validate(m,CENTERS,SHEET)
        for axis,shift in [(9,'U'),(10,'L')]:
            m=matrices()
            m[shift][axis]+=.00004
            with self.assertRaises(ValueError):
                validate(m,CENTERS,SHEET)
        with self.assertRaises(ValueError):
            validate(matrices(),dict(CENTERS,D=(370,120)),SHEET)
        with self.assertRaises(ValueError):
            validate(matrices(),CENTERS,[11.,12.,1.,2.,0.])

    def test_scaled_or_reflected(self):
        for k,i,value in [('D',12,.1),('B',12,float('nan')),('L',9,float('inf')),('F',8,-1)]:
            m=matrices()
            m[k][i]=value
            with self.assertRaises(ValueError):
                validate(m,CENTERS,SHEET)

    def test_nonzero_origin_once(self):
        views={k:View(a) for k,a in matrices().items()}
        for n in range(2):
            place(views,CENTERS,(1.4,1.2,-.37),SHEET,list,project)
            self.assertEqual(sum(v.moves for v in views.values()),6)
            p={k:project(v.ArrayData,(1.26,1.1,-.38)) for k,v in views.items()}
            for k in 'UD':
                self.assertAlmostEqual(p['F'][0],p[k][0])
            for k in 'RLB':
                self.assertAlmostEqual(p['F'][1],p[k][1])

    def test_all_slots(self):
        for span in product((55.,154.,654.),(57.,158.,615.),(60.,179.,940.)):
            for layout in [arrangement(dict(span=span),{}),view_plan(span)]:
                c=layout['centers']
                self.assertEqual(set(c),set(BASE))
                self.assertEqual(c['U'][0],c['F'][0])
                self.assertEqual(c['D'][0],c['F'][0])
                self.assertLess(c['U'][1],c['F'][1])
                self.assertLess(c['F'][1],c['D'][1])
                self.assertEqual(len({c[k][1] for k in 'RFLB'}),1)
                self.assertTrue(all(c[k][0]<c[l][0] for k,l in zip('RFL','FLB')))
                x,y,z=(v/layout['denominator'] for v in span)
                slots=[(c[k],x if k in 'BFUD' else z,z if k in 'UD' else y) for k in BASE]
                if 'main' in layout:
                    slots += [(layout[k],w,h) for k,w,h in (
                        ('main',z,hypot(x,y)),('oil',86,86),('skew',86,86),
                        ('pad',156,120),('detail',100,100))]
                    slots += [(p,max(z,90),max(hypot(x,y),80)) for p in layout['aux']]
                for (a,b),w,h in slots:
                    self.assertTrue(27<=a-w/2 and a+w/2<=1177 and 16<=b-h/2 and b+h/2<=826)
                    self.assertTrue(a+w/2<970 or b-h/2>104)
                for ((a,b),w,h),((u,v),p,q) in combinations(slots,2):
                    self.assertTrue(abs(a-u)>(w+p)/2+10 or abs(b-v)>(h+q)/2+10)


if __name__=='__main__':
    unittest.main()
