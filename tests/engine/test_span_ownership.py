"""Never infer a duplicated overall dimension from numerical equality."""
from copy import deepcopy
from types import SimpleNamespace as NS
import unittest
from shop_actions import prefer_spans
from shop_rules import face_key


def plate():
    ff=[dict(j=i,ft='plate',code=[4001,72.,bounds],props=normal)
        for i,(bounds,normal) in enumerate([
        ([0.,0.,0.,0.,24.,3.],[-1.,0.,0.]),
        ([24.,0.,0.,24.,24.,3.],[1.,0.,0.]),
        ([0.,0.,0.,24.,0.,3.],[0.,-1.,0.]),
        ([0.,24.,0.,24.,24.,3.],[0.,1.,0.])])]
    scan=NS(faces=ff,config='test')
    profile=dict(kind='span',mode='outside',view='L',faces=[face_key(ff[i]) for i in [1,0]])
    rows={i:[i,'l',x+100,y+120,p+100,q+120,0.,0.,[x,y,0.],[p,q,0.]]
          for i,(x,y,_,p,q,_) in enumerate(f['code'][2] for f in ff)}
    t=dict(ref='part',mat=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.10,.12,0.,1.],scale=1.,configuration='test')
    v=dict(t,mat=[1.,0.,0.,0.,0.,1.,0.,-1.,0.,.10,.51,0.,1.])
    data=NS(views={'F':t,'L':v},G=dict(F=rows),A=dict(F={j:[j] for j in rows}))
    a=dict(axis='h',edges=[0,1],value=24.,role='overall',view='F')
    b=dict(a,axis='v',edges=[2,3])
    return data,scan,profile,a,b


class PhysicalOwnership(unittest.TestCase):
    def test_same_planes_only(self):
        d,s,q,a,b=plate()
        result=prefer_spans(d,s,[q],[a,b])
        self.assertEqual(result,[b])
        self.assertEqual(prefer_spans(d,s,[q],result),result)
        self.assertEqual(prefer_spans(d,s,[dict(q,mode='step')],[a]),[a])
        self.assertEqual(prefer_spans(d,s,[dict(q,spec={'reference':True})],[a]),[a])
        for t in [dict(a,value=25.),dict(a,reference=True),dict(a,role='pitch'),dict(a,tol=.2)]:
            self.assertEqual(prefer_spans(d,s,[q],[t]),[t])
        self.assertEqual(prefer_spans(d,s,[q],[dict(a,edges=[1,0])]),[])

    def test_no_fuzzy_pairing(self):
        for bad in ('config','instance','selector','curve','crop','inconsistent','station'):
            d,s,q,a,b=plate()
            if bad=='config':s.config='other'
            if bad=='instance':d.views['L']['ref']='another part'
            if bad=='selector':s.faces.append(dict(deepcopy(s.faces[0]),j=4))
            if bad=='curve':d.G['F'][1][1]='c'
            if bad=='crop':d.G['F'][1].append('section_only')
            if bad=='inconsistent':d.G['F'][1][2]+=.01
            if bad=='station':d.A['F'][1]=[2]
            self.assertEqual(prefer_spans(d,s,[q],[a,b]),[a,b],bad)
