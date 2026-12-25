"""Closed and trimmed intersections require the actual neighbouring surfaces."""
from math import dist,sqrt
from unittest import TestCase
from types import SimpleNamespace
from cylinder_border import axes,border,_hit
from association_guard import AssociationError
from half_sections import _edge_tag,verify_borders


def cylinder(i,origin,d,r):
    return dict(j=i,code=(4002,1.,[]),props=(*origin,*d,r))


def faces(r=4,s=0):
    return cylinder(5,(0,8,0),(0,-1000,0),10),cylinder(9,(s,3,41),(0,0,1),r)


def point(x,z):return (x*.001,.003,z*.001)


def call(f):return f() if callable(f) else f


class Edge:
    def __init__(self,side=1,retained=0):
        self.sign=side
        self.retained=retained
        z=sqrt(84)*side
        self.a=point(-4,z)
        self.b=point(4,z) if retained else self.a
        self.seen=[]

    def GetCurveParams3(self):return SimpleNamespace(StartPoint=self.a,EndPoint=self.b)
    def GetCurve(self):return SimpleNamespace(IsCircle=False,IsLine=False)
    def GetStartVertex(self):return 'start'if self.retained else None
    def GetEndVertex(self):return 'end' if self.retained else None
    def GetClosestPointOn(self,x,y,z):
        self.seen.append((x,y,z))
        if (y-.003)*self.retained<0 or z*self.sign<0:return self.a+(0.,)
        return x,y,z,1.


def trace(edge,parents=None):
    return border(edge,call,*(parents or faces()),edge.a,edge.b)


class Intersection(TestCase):
    def test_periodic_seam_not_used_as_axis_of_symmetry(self):
        e=Edge()
        tag=trace(e)
        self.assertEqual(tag[0],'cylinder_loop')
        self.assertEqual(len(e.seen),4)
        self.assertEqual(_edge_tag(tag,0,0,True),_edge_tag(tag,0,0,False))
        self.assertNotEqual(_edge_tag(tag,2,0,True),_edge_tag(tag,2,0,False))
        self.assertEqual(_edge_tag(tag,2,0,True),_edge_tag(trace(Edge(-1)),2,0,False))
        e.a=e.b=point(4,sqrt(84))
        self.assertEqual(trace(e,faces()[::-1]),tag)

    def test_upper_lower_and_opposite_branch(self):
        upper=trace(Edge(retained=1))
        lower=trace(Edge(retained=-1))
        self.assertEqual(upper[0],'cylinder_arc')
        self.assertAlmostEqual(upper[3][1],.007)
        self.assertAlmostEqual(lower[3][1],-.001)
        self.assertEqual(_edge_tag(upper,1,3,True),_edge_tag(lower,1,3,False))
        self.assertNotEqual(_edge_tag(upper,0,0,True),_edge_tag(lower,0,0,False))
        opposite=Edge(retained=1)
        opposite.b=point(4,-sqrt(84))
        with self.assertRaises(AssociationError):trace(opposite)

    def test_edge_and_adjacency_in_scan(self):
        e=Edge(retained=1)
        scan=SimpleNamespace(faces=faces(),adj=lambda e:(5,9),
                             face_at=lambda i:SimpleNamespace(GetEdges=[e]))
        p=dict(unmatched=[],pairs={5:5,9:9},normal='X',offset=0.)
        self.assertEqual(verify_borders(scan,p,call),1)
        with self.assertRaises(AssociationError):
            verify_borders(scan,dict(p,normal='Y',offset=3.),call)

    def test_real_endpoints_required_and_no_guess_on_unknown_curve(self):
        e=Edge(retained=1)
        e.GetClosestPointOn=lambda x,y,z:(x,y,z,0.)
        with self.assertRaises(AssociationError):trace(e)
        e=Edge()
        e.GetEndVertex=lambda:'vertex'
        with self.assertRaises(AssociationError):trace(e)
        e=Edge(retained=1)
        e.a=point(-3,sqrt(84))
        with self.assertRaises(AssociationError):trace(e)

    def test_near_tangency_parallel_and_unknown_surface(self):
        for f in (faces(10),faces(4,6),faces(4,5.999),
                  (faces()[0],cylinder(1,(0,0,0),(0,1,0),2)),
                  (faces()[0],{'code':(4001,1,()),'props':(1,0,0)})):
            with self.assertRaises(AssociationError):axes(*f)

    def test_oblique_offset_and_nonunit_axes(self):
        frame=axes(faces()[0],cylinder(7,(1,5,0),(0,3,4),2))
        for side in (1,-1):
            p=_hit(frame,(1.,0.,0.),side)
            self.assertAlmostEqual(dist((0,p[1],0),p),10)
            q=tuple(u-v for u,v in zip(p,(1,5,0)))
            self.assertAlmostEqual(q[0]**2+(.8*q[1]-.6*q[2])**2,4)
            self.assertGreater(side*p[2],0)
