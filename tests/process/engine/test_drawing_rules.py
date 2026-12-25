"""分别检查底孔和螺纹、粗糙度去重、引线方向及边的真实归属。"""
import unittest
from copy import deepcopy

import drawing_rules as dr
from auto_associate import Binder,edge_key

class DrawingTests(unittest.TestCase):
    def test_through_bore_and_tap_are_independent(self):
        t='3-M5<HOLE-DEPTH>9　底孔<MOD-DIAM>4.2<HOLE-DEPTH>11.7贯穿'
        self.assertEqual(dr.through_text(t,True,False),t.replace('<HOLE-DEPTH>11.7贯穿',' 通孔'))
        self.assertEqual(dr.through_text(t,False,True),t.replace('<HOLE-DEPTH>9',' 攻通'))
        self.assertEqual(dr.through_text(t,False,False),t)
        s='沉孔<MOD-DIAM>13<HOLE-DEPTH>8'
        self.assertEqual(dr.through_text(s,True,True),s)

    def test_true_positions_keep_their_controls(self):
        t=dict(t=4,hole=True,tol=2,text=[['4-M8']])
        self.assertTrue(dr.no_thread_tolerance(t))
        for t1 in [dict(t,tol=1),dict(t,t=5),dict(t,hole=False),dict(t,text=[['<MOD-DIAM>32 H7']])]:
            self.assertFalse(dr.no_thread_tolerance(t1))

    def test_same_face_only(self):
        a=dict(id=('F','1'),faces=[1],ra='6.3',outside=True,obstructed=False,length=0.)
        b=dict(a,id=('L','2'),outside=False)
        self.assertEqual(dr.finish_groups([a,b]),[b['id']])
        for f in [dict(b,faces=[2]),dict(b,process='磨'),dict(b,zone='局部'),dict(b,ra='1.6')]:
            self.assertEqual(dr.finish_groups([a,f]),[])

    def test_orthogonal_and_radial_callouts(self):
        self.assertEqual(dr.orient_last([2,4,6,0],[0,'l',0,0,10,0]),(4.,0.))
        self.assertEqual(dr.orient_last([4,5,3,0],[0,'c',0,0,6,360]),(0.,-5.))
        with self.assertRaises(ValueError):dr.orient_last([2,4,6,3],[0,'l',0,0,10,0])

    def test_geometric_identity_not_sequence(self):
        d=[7,'l',0,0,12,0,4,4,[0,0,4],[12,0,4]]
        e=deepcopy(d);e[0]=9999;e[8],e[9]=e[9],e[8]
        self.assertEqual(edge_key(d),edge_key(e))
        e[8][2]+=1
        self.assertNotEqual(edge_key(d),edge_key(e))
        self.assertFalse(Binder.same_targets([['edge','a',[1,2]]],[['edge','a',[2,3]]]))
