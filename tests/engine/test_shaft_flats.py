"""Physical witnesses of a mill flat. The chord is not a depth dimension."""
from math import acos,degrees,pi,radians,sqrt
from types import SimpleNamespace as NS
import unittest

from shaft_flats import suggestions,readback,recognize,references
from association_guard import AssociationError
from shop_rules import face_key
from shop_actions import prepare,preflight


def example(pair=False,negative=False):
    # X spindle. A shoulder and the rim of a cylinder trimmed on the +Z side.
    s=-1 if negative else 1
    r=13.
    offset=5.
    q=sqrt(r*r-offset*offset)
    angle=2*acos(offset/r)
    sides=[s,-s] if pair else [s]
    length=17.
    start=28.
    end=start+length
    wall=2*pi*r*end-len(sides)*length*angle*r
    z1=-offset if -1 in sides else -r
    z2=offset if 1 in sides else r
    faces=[dict(j=0,code=[4002,wall,[0,-r,-r,end,r,r]],props=[4.,0.,0.,1000.,0.,0.,r],rev=False),
           dict(j=1,code=[4001,pi*r*r-len(sides)*(angle*r*r/2-q*offset),[end,-r,z1,end,r,z2]],
                props=[1,0,0],rev=True)]
    for d in sides:
        z=d*offset
        faces.append(dict(j=len(faces),code=[4001,2*q*length,[start,-q,z,end,q,z]],
                          props=[0.,0.,d],rev=False))
    adj=[[i,0] for i in range(2,len(faces))]*2+[[1,0]]
    scan=NS(faces=faces,face_at=lambda j:NS(GetEdges=adj),adj=lambda x:x)
    mats={'R':[0,0,1,0,1,0,-1,0,0,.12,.14,0,2.],
          'F':[1,0,0,0,1,0,0,0,1,.25,.14,0,2.],
          'B':[-1,0,0,0,1,0,0,0,-1,.5,.14,0,2.]}
    boxes={'R':[90,110,150,170],'F':[245,110,343,170],'B':[406,110,506,170]}
    data=NS(views={},G={},A={})
    for k,m in mats.items():
        data.views[k]=dict(mat=m,type=7,scale=2.,outline=boxes[k])
        g=data.G[k]={}
        a=data.A[k]={}
        def arc(x,rad,ends,peer):
            j=len(g)
            def p(u,v,w):
                return [m[9+t]*1000+2*(u*m[t]+v*m[t+3]+w*m[t+6]) for t in range(3)]
            u,v,d=p(x,0.,0.)
            g[j]=[j,'c',u,v,2*r,degrees(rad),d,*[p(x,*e) for e in ends],[x,0.,0.]]
            a[j]=[0,peer]
        for i,d in enumerate(sides):
            pts=[(-q,d*offset),(q,d*offset)]
            arc(start,angle,pts,i+6)
        if pair:
            for d in sides:arc(end,pi-angle,[(d*q,-offset),(d*q,offset)],1)
        else:arc(end,2*pi-angle,pts[::-1],1)
    keys={f['j']:face_key(f) for f in faces}
    act=dict(kind='shaft_flat',id='M',flats=[keys[f['j']]for f in faces[2:]],carrier=keys[0])
    return data,scan,act,keys


class Flats(unittest.TestCase):
    def test_outer_diameter_retains_a_tangent(self):
        for neg in [True,False]:
            data,scan,act,keys=example(negative=neg)
            desc,=suggestions(scan,keys)
            self.assertEqual(desc['measure'],'to_opposite_tangent')
            sizes=prepare(data,scan,[act])
            self.assertEqual([(t['value'],t['view']) for t in sizes],[(18,'R'),(17,'B' if neg else 'F')])
            self.assertEqual(len(preflight(data,scan,sizes)),2)
            self.assertEqual([g[0] for g in sizes[0]['proof']['geometry']],['vertex','circle'])

    def test_pair_measures_between_two_flats_never_the_removed_surface(self):
        data,scan,act,keys=example(True)
        desc,=suggestions(scan,keys)
        self.assertEqual(desc['measure'],'across_flats')
        t,=prepare(data,scan,[dict(act,length=False)])
        self.assertEqual(t['value'],10)
        self.assertEqual([g[0] for g in t['proof']['geometry']],['vertex','vertex'])
        with self.assertRaises(AssociationError):prepare(data,scan,[dict(act,flats=act['flats'][:1])])

    def test_no_fabricated_sizes_or_unsupported_cuts(self):
        data,scan,act,keys=example()
        for a in [dict(act,height=8),dict(act,length=1),dict(act,view='F'),
                  dict(act,length=False,length_spec={}),dict(act,height_spec={'fit':'H7'})]:
            with self.assertRaises(AssociationError):prepare(data,scan,[a])
        with self.assertRaises(AssociationError):prepare(data,scan,[act,act])
        scan.faces[0]['code'][1]-=.5
        self.assertFalse(recognize(scan))
        data,scan,act,keys=example()
        scan.face_at=lambda j:NS(GetEdges=[[0,2]])
        self.assertFalse(recognize(scan))
        data,scan,act,keys=example()
        scan.faces[2]['shop_stock']=True
        with self.assertRaises(AssociationError):prepare(data,scan,[act])

    def test_reject_the_chamfer_arc_or_a_similar_other_station(self):
        data,scan,act,keys=example()
        data.G['R'][1][4]-=1
        with self.assertRaises(AssociationError):prepare(data,scan,[act])
        data.G['R'][1][4]+=1
        data.G['R'][0][9][0]-=.25
        with self.assertRaises(AssociationError):prepare(data,scan,[act])

    def test_vertex_by_actual_position_and_native_end_condition(self):
        data,scan,act,keys=example()
        t,=prepare(data,scan,[dict(act,length=False)])
        p=t['proof']
        v,g=p['geometry']
        pt=v[1]
        wrong=[pt[0],-pt[1],pt[2]]
        edge=NS(GetStartVertex=NS(GetPoint=wrong),GetEndVertex=NS(GetPoint=pt))
        b=NS(b=NS(E={'R':{0:edge}},call=lambda x:x,vector=lambda x:x))
        self.assertEqual(references(b,'R',t['ids'],p),[(0,1),1])
        edge.GetEndVertex.GetPoint=wrong
        with self.assertRaises(AssociationError):references(b,'R',t['ids'],p)
        dim=dict(type=2,hole=False,axis='h',value=.018,arc=[3,0],tolerance={'type':0})
        rec=dict(kind=4,dimension=dim,targets=[['edge',['circle',g[1],[1,0,0],g[2],radians(g[3])]],v])
        readback(rec,p)
        dim['arc']=[0,3]
        with self.assertRaises(AssociationError):readback(rec,p)
        dim['arc']=[3,0]
        rec['targets'][1]=['vertex',wrong]
        with self.assertRaises(AssociationError):readback(rec,p)
