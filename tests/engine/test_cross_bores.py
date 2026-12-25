"""Two intersecting cuts, including topology split at the intersection."""
import unittest

from association_guard import AssociationError
from axial_sections import sections
from bore_actions import channel_section, match_profiles
from cross_bores import recover
from turret_mount_holes import _tube
from turret_reproject import Projection


def crossing(both=False):
    sides=[[0,0,1],[0,0,-1],[0,-1,0],[0,1,0]]
    coords=[[0,0,18],[0,0,-18],[0,-22,0],[0,22,0]]
    faces={}
    for i,(c,n) in enumerate(zip(coords,sides)):
        ends=[[x+a*(1-abs(u)) for x,u in zip(c,n)] for a in [-30,30]]
        faces[i]=dict(code=[4001,800.,ends[0]+ends[1]],props=n)
    def wall(j,feature,axis,box,r,idx):
        mouths=[dict(center=coords[i],plane=i,diameter=2*r) for i in idx]
        faces[j]=dict(j=j,rev=True,code=[4002,23.,box],ft=feature,
                      cross_rims=mouths,props=[0,0,0]+axis+[r])
    wall(4,'outer',[0,0,1],[-10,-10,-18,10,10,18],10,[0,1])
    wall(5,'branch',[0,1,0],[-6,-22,-6,6,-7.94,6],6,[2])
    e={4:[[4,0],[1,4],[4,5]],5:[[4,5],[5,2]]}
    if both:
        wall(6,'branch',[0,-1,0],[-6,7.94,-6,6,22,6],6,[3])
        e[4].append([4,6])
        e[6]=[[4,6],[6,3]]
    return faces,e


def solve(f,e):
    return recover(f,{j:_tube(f[j]) for j in e},e,set())


class Crossings(unittest.TestCase):
    def test_intersection_is_not_a_depth(self):
        f,e=crossing()
        main,h=solve(f,e)
        self.assertEqual((main['kind'],h['kind']),('through','to_channel'))
        self.assertIsNone(h['depth_mm'])
        self.assertIsNone(h['through'])
        self.assertIsNone(h['stages'][0]['length_mm'])
        self.assertEqual(h['intersection']['station_mm'],22.)
        self.assertEqual(h['intersection']['generator_mm'],14.)
        action=dict(kind='solid_bore',face=5,mode='plain')
        with self.assertRaises(AssociationError):
            list(match_profiles([h],[action],int))
        action['mode']='channel'
        self.assertEqual(len(list(match_profiles([h],[action],int))),1)

    def test_two_outer_rims_one_axis(self):
        f,e=crossing(True)
        rows=solve(f,e)
        self.assertEqual([r['kind'] for r in rows],['through','through'])
        h=rows[1]
        self.assertEqual(set(h['faces']),{5,6})
        self.assertEqual(h['stages'][0]['length_mm'],44.)
        self.assertIsNone(h['depth_mm'])
        f[6]['ft']='unrelated'
        self.assertEqual(solve(f,e)[0]['kind'],'uncertain')

    def test_reject_false_join_and_incomplete_rims(self):
        for change in range(6):
            f,e=crossing(True)
            if change==0:f[6]['cross_rims'][0]['center']=[.1,22,0]
            if change==1:e[4].pop()
            if change==2:f[6]['cross_rims']=[]
            if change==3:f[3]['props']=[0,-1,0]
            if change==4:e[5].append([-2])
            if change==5:f[6]['props'][6]=6.1
            rows=solve(f,e)
            self.assertEqual([r['kind'] for r in rows],['uncertain'])
            self.assertEqual(rows[0]['reason'],'crossing')

    def test_opposite_ports_with_distinct_diameters(self):
        f,e=crossing(True)
        f[6]['ft']='second'
        f[6]['props'][6]=8.
        f[6]['code'][2]=[-8,6,-8,8,22,8]
        f[6]['cross_rims'][0]['diameter']=16.
        main,a,b=solve(f,e)
        self.assertEqual(len(main['intersections']),2)
        self.assertNotIn('intersection',main)
        self.assertEqual([a['kind'],b['kind']],['to_channel']*2)
        self.assertEqual([x['intersection']['generator_mm'] for x in (a,b)],[14.,16.])
        self.assertEqual({x['entry']['plane'] for x in (a,b)},{2,3})
        self.assertTrue(all(x['through'] is None and x['depth_mm'] is None for x in (a,b)))
        # Removing one reciprocal edge invalidates the whole component.
        e[4].pop()
        self.assertEqual(solve(f,e)[0]['kind'],'uncertain')

    def test_spaced_branches_separate_from_cross_drill(self):
        f,e=crossing(True)
        def third(z):
            f[7]=dict(j=7,code=[4002,30.,[-2,-22,z-2,2,-9.798,z+2]],rev=True,
                      ft='other',props=[0,0,z,0,-1,0,2.],
                      cross_rims=[dict(center=[0,-22,z],plane=2,diameter=4.)])
        third(11.)
        e[7]=[[7,4],[2,7]]
        e[4].append([7,4])
        main,a,b=solve(f,e)
        self.assertEqual(sorted((a['kind'],b['kind'])),['through','to_channel'])
        self.assertEqual({tuple(sorted(j['faces'])) for j in main['intersections']},{(5,6),(7,)})
        self.assertEqual([j['station_mm'] for j in main['intersections']],[7.,18.])
        third(7.9)
        self.assertEqual(solve(f,e)[0]['kind'],'uncertain')
        third(0.)
        self.assertEqual(solve(f,e)[0]['kind'],'uncertain')
        third(11.)
        e[7].append([7,5])
        self.assertEqual(solve(f,e)[0]['kind'],'uncertain')

    def test_shared_cut_rejects_extension_into_center(self):
        _,h=solve(*crossing())
        bounds=[(-31,31),(-22,22),(-18,18)]
        m=[1,0,0,0,0,-1,0,1,0,0,0,0,1]
        b=dict(h,entry=dict(h['entry'],center=[16,-22,0]))
        route,=sections(dict(bounds=bounds),[h,b],{'D':m},[])
        self.assertEqual(route['line'],[(-41.,0.),(41.,0.)])
        fields=dict(mat=[1,0,0,0,1,0,0,0,1,0,0,0,1])
        lines={i:[i,'l',x,-22,x,-8,0,0,[x,-22,0],[x,-8,0]] for i,x in enumerate((-6,6))}
        q=Projection(fields,lines,{})
        pair=[]
        self.assertEqual(channel_section(h,{'a':q},pair=pair),'a')
        self.assertEqual(set(pair),{0,1})
        lines[1][9][1]=0.
        with self.assertRaises(AssociationError):channel_section(h,{'a':q})
