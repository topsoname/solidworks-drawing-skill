"""Closed planar witness, blend and independent floor apertures."""
from math import pi,tau
from itertools import permutations
from types import SimpleNamespace as NS
import unittest

from round_pockets import collect, suggestions
from turret_physical_bores import build_holes


def sample(axes=(0,1,2),sign=1,hole=True):
    # A through port in the bottom of a 26 mm recess, with a 3 mm round.
    def rotate(x,y,z):
        a=[0.]*3
        for k,v in zip(axes,[x,y,z*sign]):
            a[k]=v
        return a
    def point(x,y,z):
        return [a+b for a,b in zip(rotate(x,y,z),[19.,44.,31.])]
    def bounds(r,b,t,x=0):
        p,q=point(x-r,-r,b),point(x+r,r,t)
        return [func(i,j) for func in (min,max) for i,j in zip(p,q)]
    F=[]
    def add(typ,area,uv,props,rev=False):
        F.append(dict(j=len(F),code=[typ,area,uv],props=props,rev=rev,ft='kernel'))
    add(4001,36**2-13**2*pi,bounds(18,0,0),rotate(0,0,-1))
    add(4002,tau*13*39,bounds(13,0,39),point(0,0,10)+rotate(0,0,-1000)+[13],True)
    add(4005,tau*3*(10*pi/2+3),bounds(13,39,42),point(0,0,39)+rotate(0,0,1000)+[10,3],True)
    add(4001,pi*(100-4*hole),bounds(10,42,42),rotate(0,0,-1))
    bore={'1':[[0,1],[2,1]]}
    extra={2:[[1,2],[2,3]],3:[[2,3]]}
    if hole:
        extra[3].append([3,4])
        add(4002,tau*2*7,bounds(2,42,49,5),point(5,0,42)+rotate(0,0,1000)+[2],True)
        add(4001,36**2-pi*4,bounds(18,49,49),rotate(0,0,1))
        bore['4']=[[3,4],[4,5]]
    scan=NS(faces=F,bores=bore,wizards=[],features=[])
    return scan,extra


def actual(s,extra):
    collect(s.faces,s.bores,extra.get)
    return build_holes(s)


class RoundFloors(unittest.TestCase):
    def test_reversal_and_apertures(self):
        for axes in permutations(range(3)):
            for sign in (-1,1):
                for port in (True,False):
                    scan,ex=sample(axes,sign,port)
                    ph=actual(scan,ex)
                    p,=ph['round_pockets']
                    self.assertEqual(p['ports'],[4] if port else [])
                    self.assertEqual((p['wall_length'],p['floor_depth'],p['fillet_radius']),(39.,42.,3.))
                    self.assertEqual([z['kind'] for z in ph['solid_profiles']],['through'] if port else [])
                    key={i:str(i) for i in range(6)}
                    hint,=suggestions([p],key)
                    self.assertEqual(hint['proposed_step']['faces'],['0','3'])
                    self.assertEqual(hint['proposed_step']['value'],42.)
                    self.assertIsNone(p['process'])
                    key[1]=key[0]
                    self.assertNotIn('proposed_step',suggestions([p],key)[0])

    def test_no_false_depth_from_a_round_or_a_nearby_plane(self):
        for v in ('wall','area','radius','missing','trim','slot','reverse','axis',
                  'port','outside','edge','mouth','cone','outer','nonplanar','unused'):
            s,ex=sample()
            f=s.faces
            if v=='wall':f[1]['code'][1]*=.95
            if v=='area':f[2]['code'][1]*=.85
            if v=='radius':f[2]['props'][7]+=1.
            if v=='missing':ex[2]=[[2,1]]
            if v=='trim':ex[2].append([2,4])
            if v=='slot':f[3]['code'][1]-=4.
            if v=='reverse':f[3]['props'][2]=1.
            if v=='axis':f[2]['props'][1]+=1.
            if v=='port':s.bores['4']=[[4,5]]
            if v=='outside':
                f[4]['props'][0]+=5.
                for i in (0,3):f[4]['code'][2][i]+=5.
            if v=='edge':ex[3].append([4,3])
            if v=='mouth':f[0]['props'][2]=1.
            if v=='cone':f[2]['code'][0]=4003
            if v=='outer':f[2]['rev']=False
            if v=='nonplanar':f[3]['code'][2][-1]+=.1
            if v=='unused':ex[3]=[[2,3]]
            self.assertFalse(actual(s,ex)['round_pockets'],v)

    def test_small_area_error_only_when_links_are_whole(self):
        s,ex=sample()
        s.faces[1]['code'][1]*=.99995
        self.assertFalse(build_holes(s)['round_pockets'])
        self.assertEqual(actual(s,ex)['round_pockets'][0]['floor_depth'],42.)
        self.assertEqual([q['role'] for q in build_holes(s)['segments'] if q['face']==1],['recess_wall'])

    def test_wrong_halfedge_is_not_a_seam(self):
        from round_pockets import torus_seam
        s,ex=sample()
        A=NS(GetLoop=NS(GetFace=2))
        B=NS(GetLoop=NS(GetFace=2))
        cp=NS(StartPoint=[.032,.044,.070],EndPoint=[.029,.044,.073])
        e=NS(GetCoEdges=[A,B],GetCurveParams3=cp)
        def trial():
            return torus_seam(2,s.faces[2],e,lambda x:x,lambda x:x,
                              lambda obj,field,call:getattr(obj,field,None))
        self.assertTrue(trial())
        B.GetLoop.GetFace=3
        self.assertFalse(trial())
        B.GetLoop.GetFace=2
        cp.EndPoint=[.009,.044,.073]
        self.assertFalse(trial())
        e.GetCoEdges=[A]
        self.assertFalse(trial())

    def test_new_scan_invalidates_old_joins(self):
        s,ex=sample()
        self.assertTrue(actual(s,ex)['round_pockets'])
        ex[2]=[[2,-1],[2,1],[2,3]]
        self.assertFalse(actual(s,ex)['round_pockets'])
        self.assertNotIn('floor_links',s.faces[1])
