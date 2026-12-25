from copy import deepcopy
from math import hypot
from types import SimpleNamespace as NS
import unittest

from association_guard import AssociationError
from feature_views import span_options
from shop_actions import prepare,preflight
from shop_rules import face_key


def ramp():
    w,t,h=24.,9.,10.
    hyp=hypot(w,h)
    m=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.25,.12,0.,1.]
    bounds=[0.,0.,0.,w,t,h]
    ff={i:dict(j=i,ft='rib',props=normal,code=[4001,hyp*t,list(bounds)]) for i,normal in enumerate(
        [[h/hyp,0.,w/hyp],[0.,-1.,0.],[0.,1.,0.],[0.,0.,1.],[0.,0.,1.]])}
    for i in range(1,5):
        d=1 if i in (1,2) else 2
        box=ff[i]['code'][2]
        box[d]=box[d+3]=(0.,0.,t,h,0.)[i]
    def line(j,a,b):
        x,y,z=a
        p,q,r=b
        return [j,'l',250+x,120+y,250+p,120+q,z,r,a,b]
    a,b,c,d=[0.,0.,h],[w,0.,0.],[w,t,0.],[0.,t,h]
    rows={1:line(1,a,b),2:line(2,c,d),3:line(3,d,a),4:line(4,b,c)}
    data=NS(views=dict(F=dict(scale=1.,mat=m,outline=[242,110,285,141])),
            G=dict(F=rows),A=dict(F={i:[0,i] for i in rows}))
    return data,ff


class Slope(unittest.TestCase):
    def test_slope_projection_independent_of_slope_length(self):
        data,ff=ramp()
        t,=span_options(data,ff,[1,2],'outside')
        self.assertEqual((t['value'],t['axis'],t['inclined']),(9.,'v','width'))
        t,=span_options(data,ff,[3,4],'projected',carrier=0,view='F')
        self.assertEqual((t['value'],t['axis'],t['inclined']),(24.,'h','run'))
        self.assertNotEqual(t['value'],hypot(24,10))
        scan=NS(faces=list(ff.values()))
        key=lambda j:face_key(ff[j])
        actions=[dict(kind='span',faces=[key(3),key(4)],carrier=key(0),view='F',mode='projected'),
                 dict(kind='span',faces=[key(1),key(2)],mode='outside')]
        prepared=prepare(data,scan,actions,limits=(50,20,360,280))
        self.assertEqual(preflight(data,scan,prepared),{0:[3,4],1:[1,2]})
        with self.assertRaises(AssociationError):
            prepare(data,scan,[dict(actions[0],value=26)],limits=(50,20,360,280))
        self.assertFalse(span_options(data,ff,[1,2],'gap'))

    def test_skew_unverified_or_open_rail(self):
        for mismatch in ('clipped','wrongwall','wrongdepth','hole','stock','duplicate','edge_on','tilted','moved','wallshift'):
            d,ff=ramp()
            if mismatch=='clipped':
                d.G['F'][2][8][0]-=1
                d.G['F'][2][2]-=1
            if mismatch=='moved':
                for row in d.G['F'].values():
                    row[6]+=2.
                    row[7]+=2.
                for p in {id(p):p for row in d.G['F'].values() for p in row[8:10]}.values():p[2]+=2.
            if mismatch=='wallshift':ff[2]['code'][2][1]+=1.
            if mismatch=='wrongwall':d.A['F'][2]=[1,2]
            if mismatch=='wrongdepth':d.G['F'][1][6]-=.03
            if mismatch=='hole':ff[0]['code'][1]-=.01
            if mismatch=='stock':ff[0]['shop_stock']=True
            if mismatch=='duplicate':
                d.G['F'][10]=deepcopy(d.G['F'][1])
                d.A['F'][10]=[0,1]
            if mismatch=='edge_on':ff[0]['props']=[1.,0.,0.]
            if mismatch=='tilted':ff[0]['props']=[.6,0.,.8]
            self.assertFalse(span_options(d,ff,[1,2],'outside'),mismatch)
        with self.assertRaises(AssociationError):span_options(d,ff,[3,4],'projected',view='F')
        with self.assertRaises(AssociationError):span_options(d,ff,[3,4],'projected',carrier=0)
