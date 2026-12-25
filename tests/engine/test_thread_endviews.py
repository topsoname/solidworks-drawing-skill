"""Synthetic 3D edges. A coincident projection cannot justify hiding an edge."""
from math import cos, sin, pi, sqrt
from types import SimpleNamespace as NS
import unittest

from thread_endviews import candidate,visible_arc


def fixture():
    m=[0.,0.,-1.,0.,1.,0.,1.,0.,0.,.2,.15,.03,.5]
    meta=dict(mat=m,scale=.5,type=7)
    ff={0:dict(props=[-1.,0.,0.],code=[4001,64*pi,[0,-8,-8,0,8,8]],rev=True),
        1:dict(props=[2.,0.,0.,-1000.,0.,0.,10.,pi*250],rev=False,
               code=[4003,18*pi*sqrt(8),[0,-10,-10,2,10,10]]),
        2:dict(props=[-7.,0.,0.,-1000.,0.,0.,10.],rev=False,
               code=[4002,20*30*pi,[2,-10,-10,32,10,10]])}
    def ring(i,d,x):
        z=30-.5*x
        p=[200.+d/4,150.,z]
        return [i,'c',200.,150.,d,360.,z,p,p,[x,0.,0.]]
    edges={82:ring(82,16.,0.),6:ring(6,20.,2.)}
    return meta,edges,{82:[0,1],6:[2,1]},ff,2,dict(center=[200.,150.,29.],diameter=8.)


class ThreadEnds(unittest.TestCase):
    def test_requires_a_native_long_arc(self):
        def read(theta=270,ccw=True,visible=1,lines=0):
            t=theta*pi/180.
            arc=[0.,0.,0.,0.,.204,.15,.029,.20+.004*cos(t),.15+.004*sin(t),.029,
                 .2,.15,.029,0.,0.,1.,int(ccw)]
            a=NS(GetType=1,Visible=visible,IsDangling=False,
                 GetDisplayData=NS(GetArcCount=1,GetLineCount=lines,GetArcAtIndex2=lambda j:arc))
            return visible_arc(a,lambda a:a)
        for arc in (read(),read(300),read(90,False)):
            self.assertAlmostEqual(arc['diameter'],8.)
            self.assertEqual(arc['center'],[200.,150.,29.])
            self.assertAlmostEqual(candidate(*fixture()[:-1],arc)['major'],20.)
        for bad in (read(90),read(360),read(visible=3),read(lines=2)):
            self.assertIsNone(bad)

    def test_hide_only_the_chamfer_not_the_crest(self):
        job=candidate(*fixture())
        self.assertEqual((job['hide'],job['keep']),(82,6))
        self.assertEqual(job['a'],[2.,0.,0.])
        self.assertEqual(job['b'],[0.,0.,0.])
        for fault in ('depth','section','breakout','back','same_size','cone','partial','hole','counterbore',
                      'other_edge','other_cylinder','other_plane','offset','open','tube','different_diameter'):
            v,g,adj,ff,i,a=fixture()
            if fault=='depth':a['center'][2]=30.
            if fault=='section':v['type']=2
            if fault=='breakout':v['broken_out']=True
            if fault=='back':v['mat'][2]=1.
            if fault=='same_size':a['diameter']=10.
            if fault=='cone':ff[1]['props'][-1]=pi*300
            if fault=='partial':ff[1]['code'][1]*=.5
            if fault=='hole':ff[2]['rev']=True
            if fault=='counterbore':ff[1]['rev']=True
            if fault=='other_edge':g[41]=list(g[82])
            if fault=='other_cylinder':adj[6]=[3,1]
            if fault=='other_plane':ff[0]['props'][0]=1.
            if fault=='offset':ff[2]['props'][2]+=.01
            if fault=='open':g[82][5]=180.
            if fault=='tube':ff[0]['code'][1]-=pi
            if fault=='different_diameter':g[6][4]=18.
            self.assertIsNone(candidate(v,g,adj,ff,i,a),fault)
