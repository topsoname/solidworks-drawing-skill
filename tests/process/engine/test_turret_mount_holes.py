"""仅用临时生成的几何检查圆周阵列和定心要素。"""
from math import cos, pi, sin
import unittest

import turret_mount_holes as mh

class MountTests(unittest.TestCase):
    def test_synthetic_eight_hole_variant(self):
        # 完全合成的另件，改变中心、直径、数量、轴向与孔型，不带任何旧图标注。
        ff,bores = {},{}
        def put(i,ft,kind,area,box,params,rev=True):
            ff[i] = dict(j=i,ft=ft,code=[kind,area,box],props=params,rev=rev)
        put(10,'pad',4001,80000.,[-90.,-180.,12.,200.,120.,12.],[0.,0.,1.],False)
        put(11,'axis',4002,900.,[0.,-55.,0.,40.,-15.,12.],[20.,-35.,0.,0.,0.,1000.,20.])
        ids = []
        for i in range(8):
            t = .2+2*pi*i/8
            x,y = 20.+84.25*cos(t),-35.+84.25*sin(t)
            j = 51+3*i
            put(j,'holes',4002,6.*pi*18.,[x-3,y-3,-6.,x+3,y+3,12.],
                [x,y,12.,0.,0.,1000.,3.])
            put(j+1,'holes',4003,30.,[x-3,y-3,-7.,x+3,y+3,-6.],
                [x,y,-6.,0.,0.,-1000.,3.,1050.])
            bores[j] = [[10,j],[j,j+1]]
            ids += [j,j+1]
        wizard = dict(feature='holes',codes=ids,Type=46,FastenerSize='M7',
                      ThreadDepth=14.,TapDrillDepth=18.,TapDrillDiameter=6.)
        p, = mh.analyze_model(ff,[wizard],bores)['patterns']
        self.assertEqual((p['diameter'],p['count'],p['center'],p['even']),
                         (168.5,8,[20.,-35.,12.],True))
        self.assertEqual(mh.analyze_model({k:f for k,f in ff.items() if k!=11},
                                          [wizard],bores)['patterns'],[])
