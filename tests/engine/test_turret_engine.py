"""Synthetic envelope and controlled-depth changes."""
import unittest
from math import pi
from turret_engine import view_plan
from turret_family import adapt


def blind(depth):
    drill=[dict(ft='tap',rev=True,code=[4002,pi*4.2*depth,[-2.1,-2.1,-depth,2.1,2.1,0.]],
                props=[0.,0.,0.,0.,0.,1000.,2.1]),
           dict(ft='tap',rev=True,code=[4003,12.,[-2.1,-2.1,-depth-1.,2.1,2.1,-depth]],
                props=[0.,0.,-depth,0.,0.,-1000.,2.1,1010.])]
    wizard=dict(feature='tap',Type=46,EndCondition=0,ThreadEndCondition=0,FastenerSize='M5',
                ThreadDepth=7.,TapDrillDepth=depth,TapDrillDiameter=4.2,codes=[0,1])
    return drill,[wizard]


def change(depth):
    before,old=blind(12.)
    after,new=blind(depth)
    label=dict(text='M5<HOLE-DEPTH>7<MOD-DIAM>4.2<HOLE-DEPTH>12',
               fields=['<hw-threaddepth><hw-tapdrldia><hw-tapdrldepth>'])
    reference=dict(records=[dict(hole=True,targets=[['edge',None,[0,1]]],
                                 diameter=label,view='V',name='D')])
    return before,after,old,new,reference


class Engine(unittest.TestCase):
    def test_family_recognizes_controlled_depth(self):
        args=change(13.)
        args[1].reverse()
        result=adapt(*args)
        self.assertEqual(result['changes'],{'tap':[12.,13.]})
        self.assertEqual(result['expected'],{('V','D'):'M5<HOLE-DEPTH>7<MOD-DIAM>4.2<HOLE-DEPTH>13'})

    def test_reject_wrong_profile(self):
        for field in ('finish','area','angle','thread'):
            args=change(13.)
            if field=='finish':args[1][0]['fc']=[1,2,3]
            if field=='area':args[1][0]['code'][1]+=2.
            if field=='angle':args[1][1]['props'][-1]+=5.
            if field=='thread':args[3][0]['ThreadDepth']=8.
            with self.subTest(field=field):
                self.assertIsNone(adapt(*args))

    def test_reject_interference_or_stale_display(self):
        for value in (5.,13.125):
            self.assertIsNone(adapt(*change(value)))
        args=change(13.)
        args[4]['records'][0]['diameter']['fields']=[]
        self.assertIsNone(adapt(*args))

    def test_reject_ambiguous_or_broken_references(self):
        args=change(13.)
        args[4]['records']*=2
        self.assertIsNone(adapt(*args))
        args[4]['records'].clear()
        self.assertIsNone(adapt(*args))
        args=change(13.)
        args[3][0]['codes']=[0,0]
        self.assertIsNone(adapt(*args))


    def test_scaling(self):
        for span in ((189,513,488),(700,630,1120),(168,175,135)):
            sheet=view_plan(span)
            self.assertEqual(set(sheet['centers']),set('RFLBUD'))
            self.assertEqual(sheet['centers']['U'][0],sheet['centers']['F'][0])
        with self.assertRaises(ValueError):view_plan((0,11,20))

if __name__=='__main__':unittest.main()
