"""Check design intent with two stepped planes and a drilled coupon."""
from copy import deepcopy
from math import pi
import unittest

import drawing_rules as dr


def machined():
    transform=[1,0,0, 0,1,0, 0,0,1]
    edges={i:[i,'l',x,0,x,20] for i,x in enumerate((0,12))}
    faces={i:dict(code=[4001,100.,[x,0,0,x,20,5]],fc=[255]*3,props=[1-2*i,0,0])
           for i,x in enumerate((0,12))}
    return edges,{0:[0],1:[1]},faces,transform


class ProcessingRules(unittest.TestCase):
    def test_same_plane_match_preserves_scale(self):
        edges,adj,faces,transform=machined()
        source=dr.projection_faces(edges,adj,faces,transform,'h')
        self.assertEqual(source,adj)
        dest={4:[4,'l',0.,0.,0.,5.], 5:[5,'l',0.,6.,0.,20.], 6:[6,'l',6.,0.,6.,20.]}
        def project(target):
            return dr.paired_projection([[0,1]],[12.],edges,dest,source,target,'h',.5)
        self.assertEqual(project({0:[4,5],1:[6]}),[[[0,5],[1,6]]])
        with self.assertRaises(ValueError):
            project({0:[4,5],2:[6]})
        with self.assertRaises(ValueError):
            project({0:[4,6],1:[6]})
        dest[6][2]+=1.
        with self.assertRaises(ValueError):
            project({0:[5],1:[6]})

    def test_roughness_requires_unambiguous_machined_plane(self):
        args=machined()
        a=dict(t=7,kind=1,targets=[0],text=[['1.6']],p=[0.,24.])
        self.assertEqual(dr.plain_finish(a,*args)['faces'],[0])
        self.assertIsNone(dr.plain_finish(dict(a,targets=[0,1]),*args))
        args[2][0]['fc']=[64]*3
        self.assertIsNone(dr.plain_finish(a,*args))

    def test_preserve_envelope_and_toleranced_sizes(self):
        args=machined()
        for face in args[2].values():
            face['fc']=[64]*3
        a=dict(t=4,type=2,tol=0,over=False,par=False,hole=False,text=[['12',0]],value=12.)
        def check(raw=(0,1),extent=20.,**change):
            return dr.stock_span(dict(a,**change),[0,1],*args,set(raw),[extent,20.,5.])
        self.assertEqual(check(),[0,1])
        for change in (dict(raw=(1,)),dict(extent=12.),dict(par=True),dict(tol=2),dict(value=10.)):
            self.assertIsNone(check(**change))

    def test_arrows_only_follow_one_process(self):
        edges={i:[i,'c',i*8.,0.,4.2,360.,0.,None,None,[i*8.,0.,0.]] for i in range(4)}
        faces={i:dict(code=[4002],ft='螺纹孔'+str(i//2)) for i in edges}
        notes=[dict(n=str(i),t=6,s='M5',targets=[i],p=[0,5],leader=[[0,0,0,8-i,0,0]])
               for i in edges]
        def merge():
            return dr.hole_families('V',edges,{i:[i] for i in edges},faces,notes)
        a,b=merge()
        self.assertEqual((a['members'],b['members']),([0,1],[2,3]))
        self.assertEqual((a['target'],b['target']),(1,3))
        self.assertEqual((a['text'],b['text']),('2-M5','2-M5'))
        notes[1]['s']='M5<HOLE-DEPTH>6'
        remaining,=merge()
        self.assertEqual(remaining['members'],[2,3])
        notes[3]['targets']=[2]
        self.assertFalse(merge())

    def test_alignment_and_nesting_preserve_chains(self):
        short=dict(id=1,side=1,axis='h',lo=0,hi=4,lane=22.)
        long=dict(short,id=2,hi=13,lane=12.)
        next_segment=dict(short,id=3,lo=4,hi=16,lane=22.4)
        self.assertEqual(dr.nested_lanes([short,long]),{1:12.,2:22.})
        self.assertFalse(dr.nested_lanes([short,long,next_segment]))
        self.assertEqual(dr.align_stations([short,long,next_segment]),{1:22.2,3:22.2})
        next_segment['side']=-1
        self.assertFalse(dr.align_stations([short,next_segment]))

    def test_full_finish_symbol_envelope(self):
        line=[0,'l',20,20,40,20]
        allowed=[0,0,100,100]
        occupied=[(10.,24.,19.,27.)]
        distance,end,x,y,box=dr.finish_location(line,'up',allowed,occupied)
        self.assertEqual((distance,end,x,y),(6.,1,46.,20.))
        self.assertGreater(box[0],40.)
        self.assertIsNone(dr.finish_location(line,'up',allowed,[allowed]))

    def test_two_openings_require_complete_wall(self):
        faces={0:dict(code=[4001,50.,[-6,-6,9,6,6,9]],props=[0,0,1],rev=False),
               1:dict(code=[4001,50.,[-6,-6,0,6,6,0]],props=[0,0,-1],rev=False),
               2:dict(code=[4002,pi*4*9,[-2,-2,0,2,2,9]],props=[0,0,9,0,0,1000,2],rev=True)}
        def opening(table):
            return dr.bore_exit(2,0,[[0,2],[2,1]],table)
        self.assertEqual(opening(faces),dict(length=9.,exit=1,diameter=4.))
        for change in ('flat_bottom','partial_wall','offset'):
            table=deepcopy(faces)
            if change=='flat_bottom':table[1]['rev']=True
            if change=='partial_wall':table[2]['code'][1]-=2.
            if change=='offset':table[2]['code'][2][2]+=1.
            with self.subTest(change=change):
                self.assertIsNone(opening(table))


if __name__=='__main__':
    unittest.main()
