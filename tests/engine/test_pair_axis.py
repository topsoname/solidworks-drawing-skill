"""A turned perimeter is not a centering bore for two holes."""
import math
import unittest
from types import SimpleNamespace
from turret_coverage import _rings
from turret_hole_intent import ring_intent

def plate(*axes):
    faces={}
    bores={}
    for i,(y,r,inner,land) in enumerate(axes):
        faces[i]=dict(j=i,ft='body',rev=inner,props=[0,y,0,0,0,1,r],
            code=[4002,2*math.pi*r*20,[-r,y-r,-20,r,y+r,0]])
        bores[i]=[[i,land],[i,100]]
    faces[99]=dict(j=99,props=[0,0,1],code=[4001,100.,[-120,-120,0,120,120,0]])
    holes=[dict(id=f'h{j}',axis=[0.,0.,1.],center=[x,3.,0.],wizard=j,feature=f'D{j}',
                diameter=d,plane=99,seed=None)
          for j,(x,d) in enumerate([(-38.,10.),(0.,9.),(38.,10.)])]
    return SimpleNamespace(faces=faces,bores=bores,features={},wizard_faces=set(),
                           holes=holes,unresolved=[])

class BoreAxis(unittest.TestCase):
    def test_straight_line_on_a_circular_blank(self):
        p=plate((0,68,False,99))
        self.assertEqual(_rings(p),[])
        self.assertFalse(p.unresolved)

    def test_only_land_on_the_owning_face(self):
        p=plate((0,68,False,99),(29,17,True,91))
        self.assertEqual(_rings(p),[])
        p=plate((29,68,False,99),(29,17,True,99))
        rings=_rings(p)
        self.assertEqual(len(rings),1)
        rec,=ring_intent(dict(rings=rings))
        self.assertEqual(rec['support'],[1])
        self.assertEqual(set(rec['members']),{0,2})
        self.assertAlmostEqual(rec['diameter'],2*math.hypot(38,26),places=3)
        self.assertFalse(rec['even'])

    def test_two_distinct_bores_on_the_same_bisector(self):
        p=plate((-28,14,True,99),(39,12,True,99))
        self.assertEqual(_rings(p),[])
        self.assertEqual({x['member'] for x in p.unresolved},{'h0','h2'})
        self.assertEqual(len(p.unresolved[0]['axes']),2)

    def test_partial_outside_arc_has_no_axis_support(self):
        p=plate((-28,14,True,99))
        p.bores.clear()
        p.faces[0]['code'][1]/=2
        self.assertFalse(_rings(p))
