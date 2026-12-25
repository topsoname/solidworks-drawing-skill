import copy
import math
from types import SimpleNamespace as NS
import unittest

from association_guard import AssociationError
from cone_dimensions import ConeAngle,readback
from shop_actions import prepare,preflight
from shop_rules import face_key
from angular_text import GB
from test_taper_geometry import sample


def setup(vertical=False):
    q=sample(large=20,small=0,length=20,offset=20)
    r=dict(j=3,code=[4001,400*math.pi,[5,-24,-7,5,16,33]],props=[-1.,0.,0.],rev=False)
    mat=[0.,1.,0.,-1.,0.,0.,0.,0.,1.] if vertical else [1.,0.,0.,0.,1.,0.,0.,0.,1.]
    mat+=[.1,.1,0.,1.]
    x,y=(104,105) if vertical else (105,96)
    e=[3,'c',x,y,40.,360.,13.,[x,y,33.],[x,y,33.],[5.,-4.,13.]]
    v=dict(mat=mat,scale=1.,type=7,outline=[72,65,147,151])
    scene=NS(views={'v':v},G={'v':{3:e}},A={'v':{3:[3,4]}})
    scan=NS(faces=[r,q])
    action=dict(kind='cone',face=face_key(q),measure='angle',value=90)
    return scene,scan,action


def target_face(proof):
    return ['face',4003,proof['area'],proof['bounds'],[x*.001 for x in proof['params']]]


def draw(actions=None,vertical=False):
    scene,scan,entry=setup(vertical)
    plan=prepare(scene,scan,actions or [entry],limits=(0,0,220,185))
    preflight(scene,scan,plan)
    return plan


class ConeDimensions(unittest.TestCase):
    def test_two_flanks_one_scale(self):
        for vertical in (False,True):
            row=draw(vertical=vertical)[0]
            self.assertIsInstance(row,ConeAngle)
            lines=row['proof']['lines']
            self.assertEqual(sorted(l[0][1] for l in lines),[-24.,16.])
            self.assertEqual(lines[0][1],lines[1][1])
            self.assertEqual(row['proof']['spec']['precision'],0)
            self.assertGreater(abs(row['picks'][0][int(not vertical)]-row['picks'][1][int(not vertical)]),10.)
            self.assertAlmostEqual(row['xy'][int(not vertical)],104 if vertical else 96)

    def test_misleading_depth_end_projection_and_sector_blocked(self):
        scene,scan,a=setup()
        bad=copy.deepcopy(scene)
        bad.G['v'][3][6]=10
        with self.assertRaises(AssociationError):
            prepare(bad,scan,[a])
        bad=copy.deepcopy(scene)
        bad.views['v']['mat'][:9]=[0.,0.,1.,1.,0.,0.,0.,1.,0.]
        with self.assertRaises(AssociationError):
            prepare(bad,scan,[a])
        with self.assertRaises(AssociationError):
            prepare(scene,scan,[a],blocked=[(1,1,200,200)])
        for spec in [dict(value=45),dict(measure='small'),dict(measure='rate'),
                     dict(xy=[50,42],view='v'),dict(value=89.95),dict(value=True)]:
            with self.assertRaises(AssociationError):
                draw([dict(a,**spec)])
        with self.assertRaises(AssociationError):
            draw([a,a])

    def test_real_rim_for_diameter(self):
        data,scan,a=setup()
        entry=dict(a,measure='large',value=40)
        plan=draw([a,entry])
        proof=plan[1]['proof']
        self.assertEqual(proof['role'],'cone_diameter')
        self.assertEqual(proof['axis'],'v')
        d=dict(fields=['<MOD-DIAM>','','',''],hole=False,value=.04,type=2,axis='v')
        g=['circle',[5.,-4.,13.],[-1,0,0],20,math.tau]
        t=['edge',g,[target_face(proof)]]
        r=dict(kind=4,dimension=d,targets=[t])
        readback(r,proof)
        g[1][0]+=.5
        with self.assertRaises(AssociationError):
            readback(r,proof)

    def test_true_associations_and_horizontal_text(self):
        proof=dict(draw()[0]['proof'],angle_standard=GB)
        d=dict(fields=['','','',''],hole=False,value=math.pi/2,type=3,
               precision=0,par=False,tolerance={'type':0})
        a,b=[['silhouette',3001,*ends,[],target_face(proof)] for ends in proof['lines']]
        rec=dict(kind=4,dimension=d,targets=[a,b],text=[['90°']],placement=[[None,0.]])
        readback(rec,proof)
        wrong=copy.deepcopy(a)
        wrong[-1][2]+=3.
        for changes in (dict(targets=[a,a]),dict(targets=[b,wrong]),dict(targets=[b]),
                        dict(placement=[[None,.2]]),dict(dimension=dict(d,value=math.pi/4)),
                        dict(dimension=dict(d,precision=1))):
            with self.assertRaises(AssociationError):
                readback(dict(rec,**changes),proof)
