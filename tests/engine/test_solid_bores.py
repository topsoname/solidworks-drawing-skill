"""End-neighbour evidence for solids without a hole wizard."""
from copy import deepcopy
from math import pi, sqrt
import unittest

from turret_physical_bores import build_holes
from turret_scene import profile


def part(walls, surfaces):
    faces=[];bores={}
    def add(kind,area,box,props,rev):
        j=len(faces)
        faces.append(dict(j=j,ft='cut',code=[kind,area,box],props=props,rev=rev))
        return j
    for z,n,area in surfaces:
        add(4001,area,[-42,-30,z,42,30,z],[0,0,n],False)
    for r,start,stop,front,back in walls:
        p=add(4002,2*pi*r*(start-stop),[-r,-r,stop,r,r,start],
              [0,0,start,0,0,-1000,r],True)
        bores[str(p)]=[[p,front],[back,p]]
    return dict(faces=faces,bores=bores,features=[['cut','Cut']],wizards=[])


class SolidBores(unittest.TestCase):
    def test_plain_end_and_flat_bottom(self):
        for sign,area,expect in [(-1,1600,'through'),(1,pi*4**2,'flat_blind'),
                                 (1,pi*3**2,'uncertain')]:
            p=part([(4,22,0,0,1)],[(22,1,1500),(0,sign,area)])
            if sign==1:p['faces'][1]['code'][2]=[-4,-4,0,4,4,0]
            result=build_holes(p)
            a,=result['solid_profiles']
            self.assertEqual(a['kind'],expect)
            self.assertEqual(a['depth_mm'],22 if expect=='flat_blind' else None)
            self.assertIsNone(a['process'])
            self.assertEqual(result['holes'],[])
            self.assertEqual(result['coverage']['wizards'],0)

    def test_cylinder_area_is_not_enough_to_claim_an_opening(self):
        p=part([(4,22,0,0,1)],[(22,1,1500),(0,-1,1500)])
        p['bores']={}
        self.assertIsNone(build_holes(p)['solid_profiles'][0]['through'])
        p['faces'][-1]['code'][1]*=.5
        self.assertFalse(build_holes(p)['solid_profiles'])
        p['faces'][-1].update(rev=False,fc=[255,255,255])
        with self.assertRaises(ValueError):
            profile(p)

    def test_stepped_wall_once_and_no_union_of_separate_planes(self):
        p=part([(8,22,7,0,1),(4,7,0,1,2)],[(22,1,1500),(7,1,pi*48),(0,-1,1500)])
        p['faces'][1]['code'][2]=[-8,-8,7,8,8,7]
        out=build_holes(p)
        a,=out['solid_profiles']
        self.assertEqual(a['kind'],'stepped_through')
        self.assertIsNone(a['depth_mm'])
        self.assertEqual([s['length_mm'] for s in a['stages']],[15,7])
        self.assertEqual([s['diameter'] for s in a['stages']],[16,8])
        self.assertTrue(all(s['through'] is None for s in out['structures']))
        q=deepcopy(p)
        q['faces'][2]['props']=[0,0,1]
        q['faces'][2]['code'][1:]=[16*pi,[-4,-4,0,4,4,0]]
        b,=build_holes(q)['solid_profiles']
        self.assertEqual((b['kind'],b['depth_mm']),('stepped_flat_blind',22))
        p['faces'].append(dict(p['faces'][1],j=5))
        p['bores']['4'][0][1]=5
        self.assertTrue(all(r['through'] is None for r in build_holes(p)['solid_profiles']))

    def test_point_depth_independent_of_trimmed_cone_origin(self):
        for z0 in (-3,-1,0,4):
            p=part([(3,18,0,0,1)],[(18,1,1000),(0,1,100)])
            p['faces'][1].update(rev=True,props=[0,0,z0,0,0,-1000,3+z0,pi/4*1000],
                                 code=[4003,9*pi*sqrt(2),[-3,-3,-3,3,3,0]],cone_edges=1)
            a,=build_holes(p)['solid_profiles']
            self.assertEqual((a['kind'],a['depth_mm']),('point_blind',18))
            self.assertEqual(a['stages'][0]['end'],'tip')
            for index in (0,1,2,3,4,5):
                q=deepcopy(p)
                q['faces'][1]['code'][2][index]+=.02
                self.assertEqual(build_holes(q)['solid_profiles'][0]['kind'],'uncertain')
            p['faces'][1]['cone_edges']=2
            self.assertEqual(build_holes(p)['solid_profiles'][0]['kind'],'uncertain')

    def test_tip_on_tilted_bore_and_wrong_direction(self):
        from turret_mount_holes import _complete_tip
        from math import atan
        # 3-4-5 triangle. Axis points towards apex from the end of the bore.
        n=[-.6,-.8,0.]
        f=dict(rev=True,props=[3,4,0,600,800,0,0,1000*atan(.4)],cone_edges=1,
               code=[4003,2*pi*sqrt(29),[-1.6,-1.2,-2,3,4,2]])
        self.assertTrue(_complete_tip(f,[0,0,0],n,4))
        self.assertFalse(_complete_tip(f,[0,.1,0],n,4))
        self.assertFalse(_complete_tip(f,[0,0,0],[.6,.8,0],4))
        self.assertFalse(_complete_tip(f,[0,0,0],n,4.1))

    def test_tip_must_be_complete_and_adjacent(self):
        p=part([(3,18,0,0,1)],[(18,1,1000),(0,1,100)])
        p['faces'][1].update(rev=True,props=[0,0,0,0,0,-1000,3,pi/4*1000],
                             code=[4003,9*pi*sqrt(2),[-3,-3,-3,3,3,0]])
        a,=build_holes(p)['solid_profiles']
        self.assertEqual((a['kind'],a['depth_mm']),('point_blind',18))
        p['faces'][1]['code'][1]*=.98
        self.assertIsNone(build_holes(p)['solid_profiles'][0]['through'])

    def test_color_is_not_a_bore_and_axis_is_not_a_datum(self):
        p=part([(7,22,0,0,1)],[(22,1,1500),(0,-1,1500)])
        p['faces'].append(dict(j=3,ft='boss',code=[4002,2*pi*25*22,
                              [-18.,-25.,0.,32.,25.,22.]],fc=[255]*3,
                              props=[7.,0.,0.,0.,0.,1.,25.],rev=False))
        self.assertEqual(profile(p)['a'],(0,0))
        self.assertEqual(profile(p)['align'][0]['faces'],[2])
        p['faces'][2]['props'][5]=1
        self.assertEqual(profile(p)['a'],(0,0))
        p['faces'][2]['props'][3]=.05
        with self.assertRaises(ValueError):
            profile(p)


if __name__=='__main__':
    unittest.main()
