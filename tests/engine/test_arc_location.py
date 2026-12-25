"""Locate the centre of a saddle. The visible end edge, its supporting
cylinder and the radius leader must stay together after a rebuild.
"""
from copy import deepcopy
from math import pi
from types import SimpleNamespace as NS
from unittest import TestCase
from association_guard import AssociationError
import arc_location as loc
from arc_sizes import center_plans
from native_center_links import support
from shop_actions import prepare,preflight
from shop_rules import face_key


def saddle():
    f=dict(j=3,props=[0.,0.,0.,0.,0.,1000.,8.],rev=True,ft='end',
           code=[4002,8.*pi*10,[-8.,-8.,0.,8.,0.,10.]])
    face=dict(j=0,props=[0.,0.,1.],rev=True,ft='entry',code=[4001,80.,[-14.,-20.,10.,14.,0.,10.]])
    edge=dict(j=1,props=[-1.,0.,0.],ft='side',code=[4001,200.,[-14.,-20.,0.,-14.,0.,10.]])
    second=dict(j=2,props=[0.,-1.,0.],ft='base',code=[4001,280.,[-14.,-20.,0.,14.,-20.,10.]])
    s=NS(face_at=lambda k:NS(GetClosestPointOn=lambda *p:p),faces=[face,edge,second,f])
    arc=[5,'c',200.,130.,16.,180.,10.,[192.,130.,10.],[208.,130.,10.],[0.,0.,10.]]
    u=[6,'l',186.,110.,186.,130.,10.,10.,[-14.,-20.,10.],[-14.,0.,10.]]
    v=[7,'l',186.,110.,214.,110.,10.,10.,[-14.,-20.,10.],[14.,-20.,10.]]
    m=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.20,.13,0.,1.]
    d=NS(views={'A':dict(mat=m,type=7,scale=1.,outline=[180.,105.,220.,148.])},
         A={'A':{5:[3,0],6:[1,0],7:[0,2]}},G={'A':{5:arc,6:u,7:v}})
    a=dict(kind='radius',face=face_key(f),value=8,
           locate=dict(from_edges=[face_key(edge),face_key(second)]))
    return d,s,a


def prepared():
    d,s,a=saddle()
    ans=prepare(d,s,[a],limits=(75.,20.,365.,265.))
    preflight(d,s,ans)
    for j,t in enumerate(ans):t['proof']['binding']=['v',str(j)]
    return d,s,ans


class Saddle(TestCase):
    def test_one_independent_location_or_two(self):
        d,s,actions=prepared()
        self.assertEqual([t['value'] for t in actions],[8.,14.,20.])
        self.assertEqual(len(center_plans(actions,[])),1)
        d,s,a=saddle()
        a['locate']['from_edges'].pop()
        q=prepare(d,s,[a],limits=(75.,20.,365.,265.))
        self.assertEqual([item['value'] for item in q],[8.,14.])
        self.assertEqual(q[0]['proof']['located_axes'],['h'])

    def test_independent_views_cannot_complete_a_location(self):
        for bad in ('depth','wall','stock','mark','repeat','collinear','section'):
            d,s,a=saddle()
            if bad=='depth':d.G['A'][6][6]-=1
            if bad=='wall':d.A['A'][7]=[2,1]
            if bad=='stock':s.faces[1]['shop_stock']=True
            if bad=='mark':a['center_mark']=False
            if bad=='repeat':a['locate']['from_edges']*=2
            if bad=='collinear':
                d.G['A'][6][2]=d.G['A'][6][4]=200
                for p in d.G['A'][6][8:10]:p[0]=0.
            if bad=='section':d.views['A']['type']=2
            with self.assertRaises(AssociationError,msg=bad):prepare(d,s,[a])

    def test_same_arc_reverified_after_native_retargeting(self):
        d,s,actions=prepared()
        links=[t['proof'] for t in actions]
        arc,h,v=links
        owners=loc.pairs(links)
        with self.assertRaises(AssociationError):loc.pairs([arc,v])
        with self.assertRaises(AssociationError):loc.pairs([arc,v,h,h])
        circle=['edge',['circle',arc['center'],[0,0,1],8,pi,*arc['ends']],
                [['face',4002,8.*pi*10,arc['bounds'],[v/1000. for v in arc['owner']]]]]
        line=['edge',['line',*h['origin']['ends']],[]]
        r=dict(kind=4,targets=[line,circle],dimension=dict(type=2,arc=[0,1],axis='h',value=.014))
        loc.readback(r,h,owners)
        owner=NS(ModelToViewTransform=NS(ArrayData=d.views['A']['mat']),Angle=0,Position=(.2,.13))
        for bad in ('none','spurious','duplicate','wrong','far','view','other','tangent'):
            t=deepcopy(r)
            p=deepcopy(h)
            c=dict(kind=13,targets=[deepcopy(circle)],native_center=dict(positions=[[0,0,10]]))
            arm=['sketch',0,False,[0,-5,10],[0,5,10]]
            t.update(center_reference=True,targets=[line,arm])
            if bad=='far':c['targets'][0][1][1][2]-=1
            if bad=='wrong':c['targets'][0][1][3]=7
            if bad=='view':p['binding'][0]='v2'
            if bad=='other':c['targets'][0][2]=[]
            if bad=='tangent':t['dimension']['arc'][1]=3
            support([t,c]+[c]*(bad=='duplicate'),[arm] if bad=='spurious' else [],owner)
            self.assertNotIn('center_support',t)
            if bad=='none':loc.readback(t,p,owners)
            else:
                with self.assertRaises(AssociationError,msg=bad):loc.readback(t,p,owners)
