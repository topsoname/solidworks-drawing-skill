import unittest
from math import tau
from types import SimpleNamespace as NS

from association_guard import AssociationError
from shop_rules import face_key
from shop_actions import prepare, preflight
from shaft_eccentric import readback, suggestions
from test_turning import blank


class Eccentric(unittest.TestCase):
    def example(self):
        d,s,a,p=blank(lengths=(22.,35.),diameters=(30.,54.))
        f=s.faces[4]
        f['props'][1]=4.
        for i in (1,4):f['code'][2][i]+=4.
        s.faces[1]['code'][2][4]+=4.
        for i in (1,4):s.faces[2]['code'][2][i]+=4.
        for j in (2,3):
            g=d.G['L'][j]
            g[9][1]+=4.
            g[3]+=4.
            for t in g[7:9]:t[1]+=4.
        d.G['F']={}
        d.A['F']={}
        d.views['F']=dict(type=7,mat=[1.,0.,0.,0.,1.,0.,0.,0.,1.,.25,.31,0.,2.],
                          scale=2.,outline=[188.,251.,312.,380.])
        for j, (z,y,r) in enumerate([(0.,0.,15.),(22.,4.,27.)]):
            end=[250.+2*r,310.+2*y,2*z]
            d.G['F'][j]=[j,'c',250.,310.+2*y,2*r,360.,2*z,end,list(end),[0.,y,z]]
            d.A['F'][j]=[j,3+j]
        keys={i:face_key(f) for i,f in enumerate(s.faces)}
        rec,=suggestions(s.faces,keys)
        self.assertAlmostEqual(rec['offset'],4)
        return d,s,dict(kind='shaft_offset',faces=rec['faces']),keys

    def test_end_view_measures_true_offset_and_allows_an_explicit_axial_span(self):
        d,s,act,keys=self.example()
        dims=prepare(d,s,[act])
        self.assertEqual(len(preflight(d,s,dims)),1)
        self.assertEqual((dims[0]['value'],dims[0]['view'],dims[0]['axis']),(4.,'F','v'))
        span=dict(kind='shaft_length',faces=[keys[0],keys[2]])
        with self.assertRaises(AssociationError):prepare(d,s,[span])
        cases=prepare(d,s,[act,dict(span,parallel_planes=True)])
        self.assertEqual(cases[1]['value'],57)
        self.assertEqual(len(preflight(d,s,cases)),2)
        with self.assertRaises(AssociationError):prepare(d,s,[act,dict(act,faces=act['faces'][::-1])])

    def test_off_axis_circular_projection_and_false_edge_depth_are_excluded(self):
        d,s,act,keys=self.example()
        with self.assertRaises(AssociationError):prepare(d,s,[dict(act,view='L')])
        d.G['F'][1][6]+=3.
        with self.assertRaises(AssociationError):prepare(d,s,[act])

    def test_readback_of_both_centres_and_original_station(self):
        d,s,act,keys=self.example()
        q,=prepare(d,s,[act])
        proof=q['proof']
        refs=[['edge',['circle',list(r['center']),[0.,0.,-1.],r['diameter']/2,tau],
               [['face',4002,0.,r['bounds']]]] for r in proof['rings']]
        dm=dict(type=2,hole=False,value=.004,axis='v',arc=[1,1],tolerance={'type':0})
        rec=dict(kind=4,dimension=dm,targets=refs[::-1])
        readback(rec,proof)
        dm['arc']=[3,1]
        with self.assertRaises(AssociationError):readback(rec,proof)
        dm['arc']=[1,1]
        refs[0][1][1][2]+=29.
        with self.assertRaises(AssociationError):readback(rec,proof)

    def test_diameter_layers_do_not_follow_input_order(self):
        d,s,a,p=blank((6.,7.,5.),(9.,13.,7.))
        left=prepare(d,s,a)
        right=prepare(d,s,list(reversed(a)))
        self.assertEqual({r['value']:r['xy'] for r in left},
                         {r['value']:r['xy'] for r in right})
        self.assertEqual({r['value'] for r in left},{7,9,13})
