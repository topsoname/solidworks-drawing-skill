"""Changing the model station, not just the label, changes the chain."""
import unittest
from turret_chains import plan


def synthetic(scale=1., white=True, row=(13.,39.,78.), offset=(100.,100.)):
    w,h=103.,65.
    ox,oy=offset
    transform=[1.,0.,0.,0.,1.,0.,0.,0.,1.,ox/1000,oy/1000,0.,scale]
    meta=dict(scale=scale,mat=transform,type=7,name="front")
    faces={}
    geo={}
    adjacent={}
    for j,(u,v) in enumerate(((0.,0.),(w,w),(0.,w),(0.,w))):
        lo,hi=((0.,h) if j<2 else (0.,0.) if j==2 else (h,h))
        normal=[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0]][j]
        color=[255]*3 if white and j%2==0 else None
        faces[j]=dict(j=j,code=[4001,500.,[u,lo,-8.,v,hi,0.]],props=normal,fc=color)
        geo[j]=[j,'l',ox+u*scale,oy+lo*scale,ox+v*scale,oy+hi*scale,
                0.,0.,[u,lo,0.],[v,hi,0.]]
        adjacent[j]=[j,-1]
    circle_ids=[]
    for i,x in enumerate(row,10):
        circle_ids.append(i)
        geo[i]=[i,'c',ox+x*scale,oy+20.*scale,7.,360.,0.,[],[],[x,20.,0.]]
        adjacent[i]=[]
    group=dict(view='A',members=circle_ids)
    known=dict(mouths=[dict(view='A',edge=i)for i in circle_ids],
               centerlines=[dict(group,axis='h')],families=[group])
    return {'A':geo},{'A':adjacent},faces,{'A':meta},known


class ChainTests(unittest.TestCase):
    def test_actual_spans_and_single_station_per_component(self):
        for scale in (1.,.5,1.25):
            with self.subTest(scale=scale):
                args=synthetic(scale=scale)
                rows=plan(*args)
                self.assertCountEqual([t['value'] for t in rows if t['role']=='overall'],[103.,65.])
                self.assertCountEqual([t['value'] for t in rows if t['role']=='datum'],[13.,20.])
                pieces=[t for t in rows if t['role']=='pitch']
                self.assertEqual([t['value'] for t in pieces],[26.,39.])
                self.assertEqual(pieces[0]['edges'][-1],pieces[1]['edges'][0])
                self.assertEqual(pieces[0]['xy'][1],pieces[1]['xy'][1])
                for t in rows:
                    axis=2 if t['axis']=='h' else 3
                    a,b=(args[0]['A'][k][axis] for k in t['edges'])
                    self.assertAlmostEqual(abs(a-b),scale*t['value'])
                self.assertEqual(plan(*args),rows)

    def test_no_machined_reference_no_guessed_origin(self):
        args=synthetic(white=False)
        rows=plan(*args)
        self.assertNotIn('datum',[r['role'] for r in rows])
        self.assertCountEqual([t['value']for t in rows],[26.,39.,103.,65.])
        with self.assertRaises(ValueError):
            plan(*args,datums={'A':{'h':0}})

    def test_reference_cannot_be_a_projected_circle(self):
        with self.assertRaises(ValueError):
            plan(*synthetic(),datums={'A':{'v':10}})

    def test_nonidentical_witnesses_and_overlapping_groups(self):
        args=synthetic()
        args[-1]['centerlines'] += [dict(view='A',axis='h',members=[12,11,10])]
        self.assertEqual(len([t for t in plan(*args) if t['role']=='pitch']),2)
        args[0]['A'][11][9][0]+=.04
        pieces=[t for t in plan(*args) if t['role']=='pitch']
        self.assertEqual([t['edges'] for t in pieces],[[10,12]])
        self.assertEqual(pieces[0]['value'],65.)

    def test_detail_and_inconsistent_scale(self):
        args=synthetic()
        meta=args[3]['A']
        meta['scale']=.5
        with self.assertRaises(ValueError):
            plan(*args)
        meta.update(type=3,outline=(10,20,80,90))
        self.assertEqual(plan(*args),[])
