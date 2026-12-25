from math import pi
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import check_stack
from dimension_evidence import check
from fastener_entry import read_groups

X,Y,Z=[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]
basis=dict(offset=X,arm=Y)
drawing=dict(basis,head_side=Z)


def model(*walls):
    fs=[]
    links={}
    for z,end,d,inside,x,ends in walls:
        r=d/2
        j=len(fs)
        fs.append(dict(code=[4002,pi*d*(end-z),[x-r,-r,z,x+r,r,end]],
                       j=j,rev=inside,props=[x,0,0,0,0,-1000,r]))
        links[str(j)]=[]
        for normal,p in zip(ends,(z,end)):
            if not normal:continue
            k=len(fs)
            fs.append(dict(code=[4001,70,[x-r,-r,p,x+r,r,p]],j=k,
                           rev=False,props=[0,0,normal]))
            links[str(j)].append([k,j])
    return dict(faces=fs,neighbors=links)


def sample():
    s=dict(kind='fastener_entry',id='tab',shank_mm=6,thread_wall_mm=5,
           clearance_mm=6.5,clearance_part='cap',thread_part='base',bolts=['s'],
           drawing=drawing,frame=basis)
    m=dict(cap=model((5,9,6.5,True,0,(-1,1))),
           base=model((-9,5,5,True,0,(1,1))),
           s=model((-5,9,6,False,0,(-1,-1))))
    return s,m


class Entry(TestCase):
    def test_rigid_rotation_is_not_a_reflection(self):
        item=dict(kind='fastener_entry',id='slot',drawing=drawing,
                  frame=dict(offset=Y,arm=Z),
                  pairs=[dict(id='s',wall_head_side=X,bolt_head_side=X)])
        r=check(item)
        self.assertFalse(r['issues'])
        self.assertEqual(r['pairs'][0]['from_head_to_thread'],(-1.,0.,0.))
        item['frame']=dict(offset=Z,arm=Y)
        r=check(item)
        self.assertEqual(r['issues'],['clearance_side_reflected:s'])
        self.assertNotIn('from_head_to_thread',r['pairs'][0])
        item['frame']=dict(offset=Y,arm=Y)
        self.assertRaises(ValueError,check,item)

    def test_blind_bottom_is_not_a_second_entry(self):
        s,m=sample()
        r=read_groups(s,m)
        self.assertFalse(r['issues'])
        self.assertEqual(r['pairs'][0]['thread_entry'],(0.,0.,5.))
        self.assertEqual(r['pairs'][0]['seat_center'],(0.,0.,9.))
        # Reflect the entire clamp, keeping its internal contact intact.
        def f(p):return (p[0],p[1],-p[2])
        reflected=read_groups(s,m,{k:(f,f) for k in m})
        self.assertEqual(reflected['issues'],['clearance_side_reflected:s'])

    def test_reverse_shaft_and_short_shaft(self):
        s,m=sample()
        m['s']=model((-9,9,6,False,0,(1,1)))
        r=read_groups(s,m)
        self.assertEqual(r['issues'],['head_on_wrong_side:s'])
        self.assertEqual(r['pairs'][0]['from_head_to_thread'],(0.,0.,-1.))
        m['s']=model((5,10,6,False,0,(0,-1)))
        self.assertEqual(read_groups(s,m)['issues'],
                         ['head_not_at_seat:s','shank_short_of_thread:s'])

    def test_duplicate_and_unoccupied_stations(self):
        s,m=sample()
        s['bolts'].append('s2')
        m['s2']=m['s']
        m['cap']=model(*[(5,9,6.5,True,i,(-1,1)) for i in (0,30)])
        m['base']=model(*[(-9,5,5,True,i,(-1,1)) for i in (0,30)])
        r=read_groups(s,m)
        self.assertEqual(r['issues'],['duplicate_station:s','duplicate_station:s2',
                                      'check_unused_wall_pairs'])
        self.assertTrue(all('from_head_to_thread' not in p for p in r['pairs']))
        def shift(p):return [p[0]+30,p[1],p[2]]
        def identity(p):return p
        result=read_groups(s,m,{k:(shift if k=='s2' else identity,identity) for k in m})
        self.assertFalse(result['issues'])

    def test_split_clamp_and_unknown_offset(self):
        s,m=sample()
        s.update(thread_part='cap',frame=dict(hub_mm=22,stem_mm=12))
        m.pop('base')
        m['cap']=model((5,9,6.5,True,0,(-1,1)),(-9,3,5,True,0,(-1,1)))
        r=read_groups(s,m)
        self.assertEqual(r['issues'],['datum_frame_unknown'])
        self.assertNotIn('from_head_to_thread',r['pairs'][0])
        s.pop('drawing')
        s.pop('frame')
        self.assertFalse(read_groups(s,m)['issues'])
        m['cap']['faces'][0]['code'][1]*=.9
        self.assertIn('wall_order_uncertain:s',read_groups(s,m)['issues'])

    def test_unverified_thread_and_bearing(self):
        s,m=sample()
        m['s']['neighbors']={}
        self.assertEqual(read_groups(s,m)['issues'],['head_seat_unknown:s'])
        s['thread_wall_mm']=4.95
        self.assertIn('wall_pair_uncertain:s',read_groups(s,m)['issues'])
        s['thread_wall_mm']=6.5
        self.assertRaises(ValueError,read_groups,s,m)

    def test_command_requires_matching_files(self):
        s,m=sample()
        job=dict(entry=s,models={k:k+'.step' for k in m})
        with patch('step_preflight.geometry',side_effect=lambda p:m[p.stem]):
            self.assertFalse(check_stack.solve(job,Path.cwd())['issues'])
        del job['models']['cap']
        self.assertRaises(ValueError,check_stack.solve,job,Path.cwd())
