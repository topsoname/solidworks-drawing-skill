"""检具定位、对顶角、符号角度回归。只用几何及虚拟配合，不需要启动 SOLIDWORKS。"""
from copy import deepcopy
from math import tau
import unittest
from turret_fixture import locate
from turret_alignment import redundant_angles
from turret_proof import _rotation
from turret_finish_layout import options


class Locating(unittest.TestCase):
    def setUp(self):
        def pads(role,normal,contacts):
            return dict(role=role,confidence='high',normal=normal,faces=list(contacts),
                        contacts=[dict(carrier=v,faces=[k])for k,v in contacts.items()])
        base=pads('guide_seat',[0,0,1],{81:'left',42:'right',55:'upper',2:'lower'})
        stop=pads('guide_stop',[1,0,0],{78:'upper',30:'right'})
        bore=dict(role='motor_register',confidence='high',faces=[7],direct_mates=[7],
                  diameter=76.,intervals=[[15.,24.]])
        self.model=dict(groups=[base,stop,bore],axes=[dict(center=[0,0,0],direction=[1,0,0],
                                                        bores=[7,29],bearing_seats=[29])])

    def test_contacts_instead_of_ids(self):
        f=locate(self.model)
        self.assertEqual(f['faces'],dict(A1=[42,55],A2=[2,81],B=[30,78],C=[7]))
        self.assertEqual(f['order'],['A1-A2','B','C'])
        self.assertEqual(f['diameter'],76.)
        self.assertIsNone(f['fit'])

    def test_non_contacting_shoulder(self):
        self.model['groups'][1]['contacts'][0]['carrier']='free'
        self.assertFalse(locate(self.model)['complete'])

    def test_two_possible_bores(self):
        self.model['groups'].append(dict(self.model['groups'][-1],faces=[29],direct_mates=[29]))
        ambiguous=locate(self.model)
        self.assertEqual(ambiguous['order'],['A1-A2','B'])
        self.assertEqual(locate(self.model,primary_face=29)['faces']['C'],[29])

    def test_unmatched_motor(self):
        self.model['groups'][-1]['direct_mates']=[]
        self.assertNotIn('C',locate(self.model)['faces'])

    def test_opposite_angles(self):
        a=dict(name='a',kind=4,view='view',position=[0.,0.],text=[['13°',3.5]],
               dimension=dict(type=3,tolerance=dict(type=0),fields=[]),
               targets=[['sketch',0,True,5],['sketch',0,True,8]])
        b=deepcopy(a)
        b.update(name='b',position=[22.,4.])
        b['targets'].reverse()
        self.assertEqual(redundant_angles(dict(records=[a,b])),[('view','b','a')])
        b['targets'][0][-1]=123
        self.assertEqual(redundant_angles(dict(records=[a,b])),[])
        b['targets']=deepcopy(a['targets'])
        b['dimension']['tolerance']['type']=1
        self.assertEqual(redundant_angles(dict(records=[a,b])),[])

    def test_rotation_and_projection(self):
        self.assertEqual(_rotation(0),_rotation(tau-1.e-9))
        self.assertNotEqual(_rotation(0),_rotation(tau/2))
        choices=list(options(('line',(0.,0.),(20.,0.)),6.))
        self.assertTrue(any(g[0][0]<0 and g[2] for g in choices))
        self.assertTrue(any(g[0][0]>20 and g[2] for g in choices))
        self.assertEqual({g[1] for g in choices if g[0]==(10.,0.)},{0.,tau/2})
