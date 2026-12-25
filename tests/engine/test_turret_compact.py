"""针对同工序孔、紧凑尺寸链、孔引线和公差箭头的无 CAD 回归。"""
import math
import unittest
from turret_alignment import center_chains
from turret_clearance import project_moves
from turret_compact import (blocked_leader, interval, process_links, shared_runs,
                            station, verify_frames, verify_links)
from turret_proximity import exterior, hull, pack, read_layout


def linear(n,a,b,y,mid,angle=0.):
    u,v=math.cos(angle),math.sin(angle)
    def point(x,h):
        return [x*u-h*v,x*v+h*u]
    line=[point(x,10)+point(x,y+2) for x in (a,b)]
    line.append(point(a,y)+point(b,y))
    return dict(t=4,n=n,type=2,p=point(mid,y),value=b-a,
                line=line,text=[[str(b-a),*point(mid-2,y),0,3.5,angle]])


def hole(i,x,y,face=1,op='M8',**extra):
    return dict(id=i,point=(x,y),face=face,operation=op,radius=1.,**extra)


def proof_frame(basis,tip):
    v='投影'
    edge=['edge',['line',[0,10,0],[0,35,0]]]
    owner=dict(name='D1',view=v,kind=4,text=[['<MOD-DIAM>',3.5]],dimension={'type':2})
    row=dict(name='框',view=v,kind=5,targets=[edge],leaders=[basis+tip])
    return dict(records=[row,owner],views={v:{'transform':[1,0,0,0,1,0,0,0,1,.05,.01,0,.5]}})


class CompactTests(unittest.TestCase):
    def test_sloped_and_short(self):
        for angle in (0.,math.pi/4,math.pi/2):
            a=linear('甲',30,46,34,35,angle)
            b=linear('乙',46,55,40,58,angle)
            b['line'].append([*station(interval(b,1),at=55),*station(interval(b,1),at=61)])
            self.assertEqual(list(shared_runs({'a':a,'b':b},1)),[(['a','b'],37.)])
            kwargs=dict(geometry={'侧':{}},views={'侧':dict(scale=1)},limits=(-120,-120,120,120))
            steps=center_chains({'侧':[a,b]},**kwargs)
            self.assertEqual(len(steps),2)
            after=project_moves({'侧':[a,b]},steps)
            for row,q in zip(after['侧'],[38.,50.5]):
                span=interval(row,1.)
                self.assertAlmostEqual(span['lane'],37,places=4)
                self.assertAlmostEqual(span['t'],q,places=4)
            self.assertFalse(center_chains(after,**kwargs))
            self.assertEqual(b['value'],9)

    def test_tail_equal_to_measured_span_uses_both_witnesses(self):
        for direction in (0., math.pi/2, math.pi/4):
            row=linear('环',30,36.35,34,33.175,direction)
            ref=interval(row,1)
            p=lambda x:list(station(ref,at=x))
            row['line']=[p(30)+p(23.65),*row['line'],p(36.35)+p(42.70)]
            for order in (row['line'],list(reversed(row['line']))):
                found=interval(dict(row,line=order,value=12.7),.5)
                self.assertAlmostEqual(found['lo'],30.)
                self.assertAlmostEqual(found['hi'],36.35)
            # If the middle segment has disappeared, the one matching tail
            # must never impersonate the span, even at the expected scale.
            self.assertIsNone(interval(dict(row,line=row['line'][:3]),1))
            self.assertIsNone(interval(dict(row,line=row['line'][:-2]+row['line'][-1:]),1))

    def test_rebuilt_diameter_cannot_join_axial_dimension(self):
        row=linear('径',14,30,34,22)
        for name in ('Ø16','<MOD-DIAM>','Φ16','⌀16'):
            row['text'][0][0]=name
            self.assertIsNone(interval(row,1.))

    def test_ambiguous_witness_pairs_are_not_guessed(self):
        row=linear('不确定',20,26,34,22)
        row['line'] += [[26,34,32,34],[32,10,32,36]]
        self.assertIsNone(interval(row,1.))

    def test_interleaved_ranges_do_not_collapse(self):
        rows={'x':linear('甲',30,46,34,35),'y':linear('乙',40,53,40,41)}
        self.assertFalse(list(shared_runs(rows,1)))
        self.assertFalse(interval(dict(rows['x'],ref=True),1))

    def test_drill_preserves_real_faces_and_pitch_circles(self):
        row=[hole(1,0,0),hole(2,10,0),hole(3,20,0),
             hole(4,10,5,face=2),hole(5,10,9,op='铰'),hole(6,10,12,pattern=True),
             hole(7,10,20,visible=False)]
        got=process_links(row)
        self.assertEqual(len(got),2)
        lines=[q['line'] for q in got]
        self.assertEqual(lines[0][2:],lines[1][:2])
        self.assertEqual(process_links(row,lines),[])
        self.assertFalse(process_links(row[:2],avoid=[(4,-1,6,1)]))
        self.assertFalse(process_links([*row[:2],hole(5,5,0,face=9)]))

    def test_line_crossing_and_hole_interference(self):
        through=[hole(1,10,5),hole(2,20,5)]
        self.assertTrue(blocked_leader([11,5,30,5],through,(10,5)))
        self.assertFalse(blocked_leader([11,5,30,13],through,(10,5)))
        self.assertAlmostEqual(exterior((5,5),hull([(0,0),(10,0),(10,10),(0,10)])),0)
        self.assertAlmostEqual(exterior((14,13),hull([(0,0),(10,0),(10,10),(0,10)])),5)

    def test_frame_follows_contour_not_size(self):
        p=proof_frame([.03,.02,0],[.05,.02,0])
        self.assertEqual(verify_frames(p)['independent'],1)
        for x,y in ((.049,.02),(.05,.021)):
            with self.assertRaises(ValueError):
                verify_frames(proof_frame([.03,.02,0],[x,y,0]))
        p['records'][0]['targets']=[['dimension','D1']]
        self.assertEqual(verify_frames(p)['on_dimension'],1)
        with self.assertRaises(ValueError):
            verify_frames(p,[('投影','框')])
        p['records'][1]['text']=[['100',3.5]]
        with self.assertRaises(ValueError):
            verify_frames(p)

    def test_foreign_view_and_displaced_centerline(self):
        p=proof_frame([.03,.02,0],[.05,.02,0])
        t=['sketch',0,True,[0,0,0],[0,10,0]]
        p['views']['投影']['sketch']=[t]
        meta={'K':dict(n='投影',loc=[50,10],angle=math.pi/2)}
        self.assertEqual(verify_links(p,meta,[('K',[45,10,50,10])]),1)
        with self.assertRaises(ValueError):
            verify_links(p,meta,[('K',[44,10,50,10])])

    def test_shorter_callout_avoids_another_hole(self):
        z=dict(n='D',p=[130,55],t=4,type=6,value=4,hole=True,text=[['M5',128,55,0,3.5,0]],
               line=[[52,55,124,55],[124,55,135,55]])
        g={'V':{1:[1,'c',50,55,4,360,0,[52,55,0],[52,55,0]]}}
        blocked=[hole(2,56,55)]
        sol=pack({'V':[z]},g,{'V':{'scale':1}},{'V':{'D':[1]}},
                 limits=(1,1,150,105),openings={'V':blocked})
        self.assertEqual(len(sol['moves']),1)
        l=sol['moves'][0]['line'][0]
        self.assertFalse(blocked_leader(l,blocked,(50,55)))
        self.assertLess(math.dist(l[:2],l[2:]),30)

    def test_primary_leader_is_not_always_first(self):
        z=dict(view='V',kind=4,name='D',position=[23,55],lines=[
            [[18,55],[30,55]],[[30,55],[33,59]]])
        q=dict(view='V',kind=4,name='X',position=[25,55],lines=[[[25,48],[25,62]]])
        p=dict(records=[z,q])
        r=read_layout(p,[('V','D')])
        self.assertEqual((r['crossings'],r['contacts'],r['total']),(1,[],5.))
        q.update(text=[['1',3.5]],placement=[[[22.,54.],0.]])
        self.assertEqual(len(read_layout(p)['contacts']),1)


if __name__=='__main__':
    unittest.main()
