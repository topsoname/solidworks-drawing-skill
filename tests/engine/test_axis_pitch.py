"""Independent through-bores ending in a common section."""
from unittest import TestCase
from association_guard import AssociationError
from bore_actions import Measurement,readback
from axis_pitch import plan
from shop_actions import preflight
from test_plane_controls import setup


def sample():
    s,h,d,actions=setup()
    refs=[]
    for j,y in enumerate([-16.,-4.,14.]):
        i=30+j
        r=1.5+j*.5
        s.faces.append(dict(j=i,rev=True,code=[4002,255,[-r,y-r,0,r,y+r,22]],
                            props=[0,y,-1.,0,0,1000.,r]))
        ids=[]
        for side in (-1,1):
            t=y+side*r
            edge=100+2*j+int(side>0)
            d.G['a'][edge]=[edge,'l',258,150+t,280,150+t,0.,0.,[0,t,22],[0,t,0]]
            d.A['a'][edge]=[-2,-2]
            ids.append(edge)
        refs.append(Measurement(kind='size',view='a',axis='v',ids=ids,value=2*r,id='p'+str(j),
                                xy=[244.,150+y],proof=dict(role='diameter',face=i)))
    return d,s,refs


def pitch(a,b,**kw):
    return dict(kind='axis_pitch',sources=['p'+str(a),'p'+str(b)],**kw)


def arrange(d,s,items):
    out=plan(d,s,items,[20,20,450,360],[])
    preflight(d,s,out)
    return out


class AxisPitchTests(TestCase):
    def test_signed_distance_not_either_wall(self):
        d,s,items=sample()
        q=arrange(d,s,items+[pitch(0,1)])[-1]
        self.assertEqual((q['axis'],q['value']),('v',12.))
        self.assertEqual(q['proof']['faces'],[30,31])
        self.assertEqual(q['xy'][1],140.)
        self.assertEqual(arrange(d,s,items+[pitch(1,0)])[-1]['value'],12.)
        with self.assertRaises(AssociationError):arrange(d,s,items+[pitch(0,1,value=8.5)])

    def test_three_centers_do_not_close_the_chain(self):
        d,s,items=sample()
        steps=items+[pitch(0,1),pitch(1,2)]
        with self.assertRaises(AssociationError):arrange(d,s,steps+[pitch(2,0)])
        q=arrange(d,s,steps+[pitch(2,0,spec=dict(reference=True))])[-1]
        self.assertEqual(q['value'],30.)
        with self.assertRaises(AssociationError):arrange(d,s,steps+[pitch(1,0)])

    def test_only_real_bore_axis_in_one_cut(self):
        for case in ('offset','different_view','outer','width','fit','wrong_role','screen','missing'):
            d,s,items=sample()
            op=pitch(0,1)
            with self.subTest(case=case):
                if case=='offset':s.faces[-2]['props'][0]=1.
                if case=='different_view':items[1]['view']='F'
                if case=='outer':s.faces[-2]['rev']=False
                if case=='width':items[1]['value']+=.2
                if case=='fit':op['spec']=dict(fit='H7')
                if case=='wrong_role':items[1]['proof']['role']='through'
                if case=='screen':d.G['a'][100][3]+=.5
                if case=='missing':op['sources'][1]='not_a_dimension'
                with self.assertRaises(AssociationError):arrange(d,s,items+[op])

    def test_readback_is_by_native_annotations(self):
        d,s,items=sample()
        task=arrange(d,s,items+[pitch(0,2)])[-1]
        link=dict(task['proof'],axes=['axis1','axis2'],binding=('A','d'))
        r=dict(kind=4,dimension=dict(type=2,hole=False,value=.03,axis='v'),
               targets=[['annotation',15,'axis2'],['annotation',15,'axis1']])
        by={('A','d'):r}
        readback(by,[link],[])
        for target in (['edge',['line']],['annotation',15,'axis3']):
            r['targets'][0]=target
            with self.assertRaises(AssociationError):readback(by,[link],[])
