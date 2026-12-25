"""Synthetic shoulders, oblique axes and competing termination conditions."""
from math import pi, sqrt
import unittest

import turret_mount_holes as mh


def stepped():
    faces={}
    for i,z,n in ((0,9.,1.),(1,6.,1.),(2,0.,-1.)):
        area=pi*(5**2-3**2) if i==1 else 100.
        faces[i]=dict(j=i,ft='land',code=[4001,area,[-6,-6,z,6,6,z]],
                      props=[0.,0.,n],rev=False)
    for i,r,b,t in ((3,3.,0.,6.),(4,5.,6.,9.)):
        faces[i]=dict(j=i,ft='drill',code=[4002,2*pi*r*(t-b),[-r,-r,b,r,r,t]],
                      props=[0.,0.,9.,0.,0.,1000.,r],rev=True)
    tool=dict(feature='drill',codes=[3,4],Type=10,HoleDiameter=6.,HoleDepth=10.)
    return faces,[tool],{3:[[1,3],[3,2]],4:[[0,4],[4,1]]}


class WallChecks(unittest.TestCase):
    def test_through_drill_retains_counterbore(self):
        model=mh.analyze_model(*stepped())
        hole,=model['holes']
        self.assertTrue(hole['bore_through'])
        self.assertIsNone(hole['bore_depth'])
        self.assertEqual((hole['entry_face'],hole['exit_face'],hole['wall']),(0,2,9.))
        self.assertEqual(hole['counterbore'],dict(face=4,diameter=10.,depth=3.,
                         shoulder=1,opening_face=0,side='entry'))
        self.assertEqual(model['review'],[])

    def test_shoulder_requires_geometry_and_adjacency(self):
        for defect in ('shoulder','gap','offset'):
            args=stepped()
            if defect=='shoulder':args[0][1]['code'][1]-=.1
            if defect=='gap':args[2][4].pop()
            if defect=='offset':args[0][3]['props'][0]=1.
            with self.subTest(defect=defect):
                model=mh.analyze_model(*args)
                hole,=model['holes']
                self.assertIsNone(hole['counterbore'])
                self.assertIsNone(hole['bore_through'])
                self.assertTrue(model['review'])

    def test_reject_conflicting_owners_and_identifiers(self):
        faces,tools,adj=stepped()
        with self.assertRaises(ValueError):
            mh.analyze_model([*faces.values(),faces[4]],tools,adj)
        with self.assertRaises(ValueError):
            mh.analyze_model(faces,[*tools,dict(tools[0],HoleDepth=11.)],adj)

    def test_oblique_depth_uses_axis_and_area(self):
        for axis in ((.6,0.,.8),(-.8,.6,0.),(0.,-.6,-.8)):
            start=(2.,3.,4.)
            depth,r=15.,2.
            end=[v+depth*n for v,n in zip(start,axis)]
            span=[r*sqrt(1.-n*n) for n in axis]
            box=[min(u,v)-s for u,v,s in zip(start,end,span)]
            box.extend(max(u,v)+s for u,v,s in zip(start,end,span))
            wall=dict(code=[4002,2*pi*r*depth,box],props=[*start,*[a*1000 for a in axis],r])
            tube=mh._tube(wall)
            self.assertEqual(tube['length'],depth)
            self.assertTrue(tube['full'])
            wall['code'][1]-=1.
            self.assertFalse(mh._tube(wall)['full'])

    def test_partial_thread_with_moved_origin(self):
        for origin,known in ((10.,True),(12.,None),(5.,False)):
            wizard=dict(feature='tap',FastenerSize='M5',ThreadDepth=7.)
            h=mh._hole(2,wizard,'thread',4.2,[0.,0.,origin],[0.,0.,1.])
            mh._entry(h,[0.,0.,10.],0)
            mh._opening(h,6. if origin>=10. else 14.,1)
            self.assertIs(h['tap_through'],known)
            if origin!=10.:
                self.assertIsNone(h['thread_depth'])
                self.assertTrue(h['issues'])


if __name__=='__main__':
    unittest.main()
