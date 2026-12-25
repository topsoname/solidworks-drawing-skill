from copy import deepcopy
from math import pi
from unittest import TestCase

from process_radius_groups import measure, plan, arc_landing, choose_leader


def fixture(j=0, x=17., major=32., r=2., sign=1, inner=False, axis=0, offset=(.75, -2.)):
    """Synthetic complete torus, tangent wall, and annular shoulder."""
    t = [i for i in range(3) if i != axis]
    origin = [0., 0., 0.]
    for i, value in zip(t, offset):
        origin[i] = value
    def point(station):
        xyz = origin.copy()
        xyz[axis] = station
        return xyz
    def vector(amount):
        xyz = [0., 0., 0.]
        xyz[axis] = amount
        return xyz
    def box(lo, hi, size):
        dims = point(min(lo,hi)) + point(max(lo,hi))
        for i in t:
            dims[i] -= size
            dims[i+3] += size
        return dims
    d = 1 if inner else -1
    station = x+sign*r
    wall = major+d*r
    area = 2*pi*r*(major*pi/2+d*r)
    extent = max(major, wall)
    outer = major if inner else major+6.
    low = major-6. if inner else major
    return [
        dict(j=j, code=[4005, area, box(x,station,extent)],
             props=point(x)+vector(-1000.)+[major, r], rev=True),
        dict(j=j+1, code=[4001, pi*(outer**2-low**2), box(station,station,outer)],
             props=vector(-sign), rev=True),
        dict(j=j+2, code=[4002, 2*pi*wall*9, box(x-9*sign,x,wall)],
             props=point(0.)+vector(1000.)+[wall], rev=inner),
    ]


def anchors(*points):
    return {i*3:dict(view='section', point=p) for i,p in enumerate(points)}


class RealRoots(TestCase):
    def test_tangent_pair_is_independent_of_enumeration_and_direction(self):
        for axis in range(3):
            for sign in (-1, 1):
                for inner in (False, True):
                    data = fixture(axis=axis, sign=sign, inner=inner)
                    a = measure(data, axis=axis)
                    self.assertEqual(a, measure(data[::-1], axis=axis))
                    self.assertFalse(a['checkpoints'])
                    root, = a['roots']
                    self.assertEqual(root['station'],17+sign*2)
                    self.assertEqual(root['side'],'internal' if inner else 'external')
                    self.assertEqual((root['cylinder'],root['shoulder']),(2,1))

    def test_excluded_partial_wall_and_split_ring_are_reported(self):
        for i in (0,1,2):
            parts=fixture()
            parts[i]['code'][1] *= .5
            unbound=measure(parts)
            self.assertEqual(unbound['roots'],[])
            self.assertEqual(unbound['checkpoints'][0]['face'],0)

    def test_coincident_wall_or_wrong_plane_does_not_prove_tangency(self):
        a=fixture()
        b=deepcopy(a[-1])
        b['j']=7
        self.assertTrue(measure(a+[b])['checkpoints'])
        a[1]['props'][0] *= -1
        self.assertTrue(measure(a)['checkpoints'])

    def test_invalid_native_dimension(self):
        a=fixture()
        a[2]['props'][6]=float('nan')
        with self.assertRaises(ValueError):
            measure(a)
        with self.assertRaises(ValueError):
            measure(fixture()+fixture())


class RadiusNote(TestCase):
    def test_ingress_and_surface_side_do_not_define_repetition(self):
        parts=fixture()+fixture(j=3,x=25,major=23,inner=True,sign=-1)
        data=measure(parts)
        p=plan(data,anchors([31,24],[34,29]))
        self.assertTrue(p['complete'])
        g,=p['groups']
        self.assertEqual(g['prefix'],'2-')
        self.assertEqual(g['faces'],[0,3])
        self.assertEqual(g['count'],2)

    def test_separate_exceptions_and_visible_regions(self):
        data=measure(fixture()+fixture(3,x=26,r=6.,sign=-1)+fixture(6,x=112.)+
                     fixture(9,x=127.,sign=-1))
        p=plan(data,anchors([0,1],[3,9],[43,4],[49,5]))
        self.assertTrue(p['complete'])
        self.assertEqual(sorted(g['faces'] for g in p['groups']),[[0],[3],[6,9]])
        self.assertEqual(sorted(g['radius'] for g in p['groups']),[2,2,6])
        self.assertEqual([g['prefix']for g in p['groups']].count('2-'),1)

    def test_specification_text_must_preserve_both_values(self):
        data=measure(fixture()+fixture(3,x=24.,sign=-1))
        a=anchors([0,0],[4,1])
        a[0]['requirement']='limit A'
        self.assertEqual(len(plan(data,a)['groups']),2)
        a[3]['requirement']='limit A'
        self.assertEqual(len(plan(data,a)['groups']),1)
        a[3]['view']='detail'
        self.assertEqual(len(plan(data,a)['groups']),2)

    def test_same_face_cannot_be_counted_twice(self):
        data=measure(fixture())
        a=anchors([1,2])
        self.assertEqual(plan(data,a)['groups'][0]['prefix'],'')
        data['roots']*=2
        with self.assertRaises(ValueError):
            plan(data,a)

    def test_omitted_arc_or_corrupt_input_does_not_pass(self):
        data=measure(fixture()+fixture(3,x=25,sign=-1))
        self.assertFalse(plan(data,anchors([0,0]))['complete'])
        a=anchors([0,0],[0,8])
        for bad in (True,0,float('inf'),-1):
            with self.assertRaises(ValueError):
                plan(data,a,reach=bad)
        with self.assertRaises(ValueError):
            plan(data,anchors([0,0],[0,float('nan')]))
        with self.assertRaises(ValueError):
            plan(data,anchors([0,0],[0,2],[1,2]))

class LeaderLanding(TestCase):
    def test_same_distance_to_circle_is_not_proof_of_an_arc_hit(self):
        target = ([11,12], 1., [1,1])
        self.assertEqual(arc_landing(*target,[10.,12.])['reason'],'outside_arc')
        self.assertEqual(arc_landing(*target,[11.,13.])['reason'],'endpoint')
        self.assertEqual(arc_landing(*target,[11.6,12.9])['reason'],'away_from_circle')
        self.assertTrue(arc_landing(*target,[11.6,12.8])['ok'])

    def test_try_another_member_when_the_left_arc_cannot_hold_an_arrow(self):
        base = dict(center=[0,0],radius=.7,quadrant=[1,1],direction=-1)
        bad = dict(base,key='left',elbow=[.3,-6.1])
        edge = dict(base,key='grazing',elbow=[-.3,-6.1])
        good = dict(base,key='right',elbow=[-5.,-6.])
        ghost = dict(base,key='inside',elbow=[0,-.05])
        hit = dict(base,key='blocked',elbow=[-4.,-4.],obstructions=1)
        q=choose_leader([bad,edge,ghost,hit,good])
        self.assertEqual(q['selected']['key'],'right')
        self.assertEqual({item['reason'] for item in q['rejected']},
                         {'outside_arc','endpoint','bend_inside_arc','obstruction'})
        self.assertIsNone(choose_leader([bad,edge])['selected'])

    def test_aligned_and_uncrossed_choices_are_stable(self):
        base = dict(center=[0.,0.],radius=1.25,quadrant=[1,-1],direction=1)
        a = dict(base,key='short',elbow=[5.,-5.],crossings=1)
        b = dict(base,key='aligned',elbow=[7.,-8.])
        c = dict(base,key='loose',elbow=[6.,-5.],row_offset=2.)
        self.assertEqual(choose_leader([b,a,c])['selected']['key'],'aligned')
        self.assertEqual(choose_leader([a,c,b])['selected'],choose_leader([b,c,a])['selected'])
        with self.assertRaises(ValueError):choose_leader([a,a])
        with self.assertRaises(ValueError):choose_leader([dict(a,radius=float('nan'))])
