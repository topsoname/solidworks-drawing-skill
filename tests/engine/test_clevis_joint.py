from copy import deepcopy
from math import pi
from unittest import TestCase
from unittest.mock import patch
from dimension_evidence import check
from clevis_joint import read_joint
import check_stack


def gaps(a,b,**kw):
    return check(dict(id='k',kind='clevis',ears=[[9,15],[-15,-9]],eye=[a,b],**kw))


def model(spans,r=4):
    ff=[]
    holes={}
    for lo,hi in spans:
        k=len(ff)
        ff.append(dict(j=k,code=[4002,2*pi*r*(hi-lo),[-r,lo,-r,r,hi,r]],
                       props=[0,hi,0,0,-1000,0,r],rev=True))
        holes[str(k)]=[[k,k+2],[k+1,k]]
        for x,sign in ((lo,-1),(hi,1)):
            ff.append(dict(j=len(ff),code=[4001,30.,[-8,x,-8,8,x,8]],
                           props=[0,sign,0]))
    return dict(faces=ff,bores=holes)


def spec(**kw):
    item=dict(id='link',kind='clevis',axis=[0,1,0],origin=[0,0,0],fork='f',eye='e')
    return dict(item,**kw)


class Fork(TestCase):
    def test_distinguish_an_impossible_width_from_a_possible_translation(self):
        a=gaps(-11,11)
        self.assertEqual(a['shortfall_mm'],4)
        self.assertIn('eye_too_wide',a['issues'])
        self.assertNotIn('shift_limits_mm',a)
        b=gaps(-10,4,side_min_mm=[.2,.3])
        self.assertEqual(b['gaps_mm'],[-1.,5.])
        self.assertEqual(b['issues'],['side_conflict:negative'])
        self.assertEqual(b['shift_limits_mm'],[1.2,4.7])
        self.assertNotIn('shift_limits_mm',gaps(-8,8,side_min_mm=[.9,1.2]))
        self.assertEqual(gaps(-9,9)['issues'],[])
        self.assertEqual(gaps(-8.7,8.7,side_min_mm=[.3,.3])['shift_limits_mm'],[0.,0.])

    def test_same_axis_not_matching_bore_diameter_or_face_order(self):
        models=dict(f=model([(-15,-9),(9,15)]),e=model([(-7,11)],r=4.4))
        models['f']['faces'].reverse()
        before=deepcopy(models)
        row=read_joint(spec(),models)
        self.assertEqual(row['gaps_mm'],[2,-2])
        self.assertEqual(row['bores']['e'][0]['diameter_mm'],8.8)
        self.assertEqual(row['shift_limits_mm'],[-2.,-2.])
        inv=read_joint(spec(axis=[0,-2,0],origin=[0,5,0]),models)
        self.assertEqual(inv['gaps_mm'],[-2,2])
        self.assertEqual(inv['shift_limits_mm'],[2.,2.])
        self.assertEqual(models,before)

    def test_placement_and_cutout_are_not_optional(self):
        models=dict(f=model([(-12,-7),(7,12)]),e=model([(-5,5)]))
        def mat(x,y):
            return lambda p:(-p[1]+x,p[0]+y,p[2]),lambda p:(-p[1],p[0],p[2])
        frames={'e':mat(13.,6.),'f':mat(9.,6.)}
        s=spec(axis=[-1,0,0],origin=[9,6,0])
        a=read_joint(s,models,frames)
        self.assertEqual(a['gaps_mm'],[-2.,6.])
        self.assertNotIn('gaps_mm',read_joint(spec(axis=[1,0,0]),models,frames))
        for mode in ['partial','cone','unknown','reversed','extra']:
            fork=deepcopy(models['f'])
            if mode=='partial':fork['faces'][0]['code'][1]*=.5
            if mode=='cone':fork['faces'][1]['code'][0]=4003
            if mode=='unknown':fork['bores']['0'][0]=[0,-1]
            if mode=='reversed':fork['faces'][1]['props']=[0,1,0]
            if mode=='extra':fork=model([(-12,-7),(7,12),(12,18)])
            b=read_joint(spec(),dict(f=fork,e=models['e']))
            self.assertTrue(b['issues'])
            self.assertNotIn('gaps_mm',b)

    def test_interference_elsewhere_does_not_disappear_after_gap_check(self):
        m=dict(f=model([(-12,-7),(7,12)]),e=model([(-5,5)]))
        with patch('step_preflight.solid_geometry',side_effect=lambda k,u,v:m[k]), \
             patch('axial_verify._common',return_value=4.2) as op, \
             patch('step_preflight.read_solid',side_effect=lambda f:(f.stem,'mm',15.)) as load:
            a=check_stack.solve(dict(joint=spec(),models={'e':'e.step','f':'f.step'}),'.')
            self.assertEqual(load.call_count,2)
            op.assert_called_once_with('f','e')
            self.assertEqual(a['gaps_mm'],[2.,2.])
            self.assertEqual(a['issues'],['material_interference'])
            self.assertAlmostEqual(a['common_mm3'],4.2)

    def test_invalid_nominal_and_occupied_ranges(self):
        for bad in [dict(eye=[1,1]),dict(ears=[[1,4],[4,8]]),dict(eye=[0,float('inf')]),
                    dict(side_min_mm=[-.01,1]),dict(ears=[[0,1]]),dict(stop=2)]:
            item=dict(id='k',kind='clevis',ears=[[-20,-6],[5,20]],eye=[-4,4])
            with self.assertRaises(ValueError):check(dict(item,**bad))
        with self.assertRaises(ValueError):read_joint(spec(fork='e'),{})
        with self.assertRaises(ValueError):check_stack.solve(dict(joint=spec(),models={}),'.')
