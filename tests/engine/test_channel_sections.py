"""Two unequal branches on opposite sides of a transverse through bore."""
import unittest
from math import pi,sqrt,atan
from copy import deepcopy
from association_guard import AssociationError
from bore_actions import match_profiles
from turret_physical_bores import build_holes
from turret_sections import section_source,width_pair


def fixture(large=False,tip=True):
    faces=[]
    def add(k,area,box,p,rims=None):
        f=dict(j=len(faces),ft='cut',code=[k,area,box],props=p,rev=k!=4001)
        if rims is not None:
            f['cross_rims']=[dict(plane=j,center=center,diameter=p[6]*2) for j,center in rims]
        faces.append(f)
    r=7 if large else 4
    # Areas by independent integration of the missing surface, in mm².
    end_area,loss=(609.30692753,158.51570205) if large else (333.51981671,50.72466301)
    for z in (-25,25):
        add(4001,3000.,[-45,-28,z,40,28,z],[0,0,z/25])
    add(4001,1900.,[40,-28,-25,40,28,25],[1,0,0])
    add(4001,108*pi,[32,-12,-12,32,12,12],[1,0,0])
    add(4002,2*pi*12*8,[32,-12,-12,40,12,12],[32,0,0,1,0,0,12])
    add(4002,2*pi*15*50-115.50755253-loss,[-15,-15,-25,15,15,25],[0,0,0,0,0,1,15],
        [(0,[0,0,-25]),(1,[0,0,25])])
    add(4002,664.23259853,[sqrt(189),-6,-6,32,6,6],[0,0,0,1,0,0,6],[(3,[32,0,0])])
    add(4002,end_area,[-28,-r,-r,-sqrt(225-r*r),r,r],[0,0,0,1,0,0,r],
        [] if tip else [(8,[-28,0,0])])
    if tip:
        add(4003,pi*r*sqrt(9+r*r),[-31,-r,-r,-28,r,r],[-31,0,0,-1,0,0,0,1000*atan(r/3)])
        faces[-1]['cone_edges']=1
    else:add(4001,pi*r*r,[-28,-r,-r,-28,r,r],[1,0,0])
    return dict(faces=faces,features=[],wizards=[],bores={
        4:[[2,4],[4,3]],5:[[5,0],[1,5],[5,6],[7,5]],6:[[6,3],[5,6]],7:[[7,5],[7,8]]})


def parts(p):
    return build_holes(p)['solid_profiles']


def actions():
    return [dict(kind='solid_bore',mode='channel',face='4',depth_origin='entry'),
            dict(kind='solid_bore',mode='channel',face='7',depth_origin='entry',carrier='2')]


class ChannelProfiles(unittest.TestCase):
    def test_stops_are_never_merged_to_through_or_depth_across_void(self):
        for point in (True,False):
            profiles=parts(fixture(tip=point))
            self.assertCountEqual([p['kind'] for p in profiles],['stepped_to_channel','channel_stop','through'])
            first,second=[h for _,h,_ in match_profiles(profiles,actions(),int)]
            a,b=map(section_source,(first,second))
            self.assertEqual(first['faces'],[4,6])
            self.assertEqual([x['depth'] for x in a['stages']],[8.,None])
            self.assertIsNone(first['stages'][-1]['to_mm'])
            self.assertAlmostEqual(a['stages'][-1]['end_limit'],40-sqrt(189))
            self.assertIsNone(second['depth_mm'])
            self.assertEqual(b['entry'],[40,0,0])
            self.assertEqual(b['stages'][0]['depth'],68)
            self.assertEqual(b['stages'][0]['end'],'tip' if point else 'flat')

    def test_access_proof_and_confirmation_required(self):
        profiles=parts(fixture())
        for delta in (dict(carrier='3'),dict(mode='plain'),dict(depth_origin='shoulder')):
            ac=actions()
            ac[1].update(delta)
            with self.assertRaises(AssociationError):list(match_profiles(profiles,ac,int))
        large=parts(fixture(large=True))
        h,=[z for z in large if z['kind']=='channel_stop']
        self.assertNotIn('possible_reference',h)
        with self.assertRaises(AssociationError):list(match_profiles(large,actions(),int))

    def test_wrong_shoulder_or_end_does_not_release_partial_stack(self):
        for face in (3,5,6,7,8):
            f=fixture()
            f['faces'][face]['code'][1]*=.94
            self.assertFalse(any(h['kind']=='stepped_to_channel' for h in parts(f)))
        f=fixture()
        f['faces'][8]['cone_edges']=2
        self.assertFalse(any(h['kind']=='channel_stop' for h in parts(f)))

    def test_projection_requires_whole_generators_at_the_right_station(self):
        profiles=parts(fixture())
        h=next(a for a in profiles if a['kind']=='stepped_to_channel')
        cfg=section_source(h)
        edge=sqrt(189)
        lines=[(j,[32,y,0],[edge,y,0]) for j,y in enumerate((-6,6))]
        ids,_=width_pair(lines,cfg,12,8,40-edge)
        self.assertEqual(set(ids),{0,1})
        lines[0][-1][0]+=.01
        with self.assertRaises(AssociationError):width_pair(lines,cfg,12,8,40-edge)
        d=deepcopy(h)
        d['intersection']['generator_mm']+=.1
        with self.assertRaises(AssociationError):section_source(d)
