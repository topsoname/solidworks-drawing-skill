from copy import deepcopy
from types import SimpleNamespace as Obj
from unittest import TestCase
from math import pi
from association_guard import AssociationError
from shop_actions import prepare,preflight
from shop_rules import face_key
from round_sections import add_sections, requested, suggestions
from bore_actions import readback


def new_case():
    lo,hi=7.,21.
    r=13.
    c=[-2.,3.,0.]
    def wall(j,y1,y2):
        return dict(j=j,code=[4002,pi*r*(hi-lo)*.68,[-15,y1,lo,11,y2,hi]],
                    props=c+[0.,0.,1000.,r],rev=False,ft='pad')
    f=[wall(0,-10,-.5),wall(1,6.5,16)]
    s=Obj(config='test',faces=f,face_at=lambda j:Obj(GetClosestPointOn=lambda *p:p))
    mat=[0,0,1,0,1,0,-1,0,0,.274,.149,-.012,1]
    meta=dict(type=2,scale=1.,mat=mat,outline=[240,111,292,187])
    def side(i,y):
        return [i,'l',253,149+y,267,149+y,-14,-14,[-2,y,21],[-2,y,7]]
    data=Obj(G=dict(a={13:side(13,-10),7:side(7,16)}),A=dict(a={j:[-2,-2] for j in (13,7)}),
             views={'a':meta})
    op=dict(kind='section_diameter',faces=[face_key(z) for z in f],id='rim',
            spec=dict(standard='GB/T 1800.2-2020',fit='h6'))
    return s,data,op


def make(s,d,op):
    out=prepare(d,s,[op],limits=[5,10,500,360])
    preflight(d,s,out)
    return out[0]


def route(s,op,first):
    rows=requested(s,dict(config='test',targets=dict(actions=[op])))
    add_sections(first,[5,8],rows,[(-15,11),(-10,16),(0,22)],{'F':[1,0,0,0,1,0,0,0,1]},s)
    return first


def front(horizontal=True):
    path=([(-18,3),(18,3)] if horizontal else [(-2,-14),(-2,24)])
    return dict(base='F',line=path,label='A',slot='main')


class RoundTest(TestCase):
    def test_opposite_generators_and_permitted_fit(self):
        s,d,op=new_case()
        task=make(s,d,op)
        self.assertEqual((task['axis'],task['value'],task['ids']),('v',26.,[13,7]))
        self.assertEqual(task['spec']['limits'],[-.013,0.])
        self.assertEqual(make(s,d,dict(op,faces=op['faces'][::-1])),task)
        walls={f['j']:f for f in s.faces}
        hints=list(suggestions(walls,{i:face_key(w)for i,w in walls.items()}))
        self.assertEqual(hints[0]['faces'],sorted(op['faces']))

    def test_use_existing_straight_run_or_add_one_orthogonal_cut(self):
        s,d,op=new_case()
        self.assertEqual(len(route(s,op,[front(False)])),1)
        a,b=route(s,op,[front()])
        self.assertEqual(b['line'],[[-2.,-18.],[-2.,24.]])
        self.assertEqual(len(route(s,op,[a,b])),2)
        with self.assertRaises(AssociationError):route(s,dict(op,view='a'),[a])

    def test_rejects_incorrect_surface_or_projection(self):
        for kind in ('wrong_radius','adjacent','opposite','off_center','short','stock','miss','reject_fit'):
            with self.subTest(kind=kind):
                s,d,op=new_case()
                if kind=='wrong_radius':s.faces[1]['props'][-1]=14.
                if kind=='adjacent':s.faces[1]['code'][2][2]=6.8
                if kind=='opposite':s.faces[1]['rev']=True
                if kind=='off_center':
                    g=d.G['a'][7]
                    g[6]=g[7]=-13
                    g[8][0]=g[9][0]=-1
                if kind=='short':d.G['a'].pop(13)
                if kind=='stock':s.faces[1]['shop_stock']=True
                if kind=='miss':s.face_at=lambda j:Obj(GetClosestPointOn=lambda *p:[1.,2.,3.])
                if kind=='reject_fit':op['overall']=True
                op['faces']=[face_key(f)for f in s.faces]
                with self.assertRaises(AssociationError):make(s,d,op)

    def test_overall_must_bound_the_entire_blank(self):
        s,d,op=new_case()
        op.pop('spec')
        op['overall']=True
        for f in s.faces:f['shop_stock']=True
        self.assertEqual(make(s,d,op)['value'],26.)
        s.faces.append(dict(j=4,code=[4001,200,[-16,-8,0,0,7,0]],props=[0.,0.,1.],ft='step'))
        with self.assertRaises(AssociationError):make(s,d,op)

    def test_native_symbol_and_both_rail_targets_are_required(self):
        s,d,op=new_case()
        job=make(s,d,op)
        proof=dict(job['proof'],binding=('A','M'))
        edges=[['edge',['line']+deepcopy(pair)] for pair in proof['ends']]
        fields=['<MOD-DIAM>']
        dim=dict(type=2,axis='v',value=.026,hole=False,fields=fields)
        by={('A','M'):dict(kind=4,dimension=dim,targets=edges)}
        readback(by,[proof],[])
        fields[0]=''
        with self.assertRaises(AssociationError):readback(by,[proof],[])
        fields[0]='<MOD-DIAM>'
        edges[0][1][2][0]=0.
        with self.assertRaises(AssociationError):readback(by,[proof],[])
