from copy import deepcopy
from unittest import TestCase,skipUnless

from rod_eye import prepare_window, window_paths
from section_members import inspect_solids
try:
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
    from OCP.TopAbs import TopAbs_SOLID
    from section_planes import _objects
except ImportError:
    gp_Pnt=None


def c(p,d,r,h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p),gp_Dir(*d)),r,h).Shape()


def one(s):
    item,=_objects(s.Shape(),TopAbs_SOLID)
    return item


def model(mirror=False):
    k=-1 if mirror else 1
    end=BRepPrimAPI_MakeBox(gp_Pnt(-4,0,-8),gp_Pnt(6,16,8)).Shape()
    shaft=c((1,8,k*7),(0,0,k),4,39)
    blank=one(BRepAlgoAPI_Fuse(end,shaft))
    outer=c((-5,8,0),(1,0,0),5,12)
    sleeve=one(BRepAlgoAPI_Cut(outer,c((-6,8,0),(1,0,0),3,14)))
    return dict(shank=one(BRepAlgoAPI_Cut(blank,outer)),insert=sleeve)


@skipUnless(gp_Pnt,'optional geometry kernel')
class Eye(TestCase):
    def setUp(self):
        self.scene=model()
        self.p=dict(kind='section_members',id='end',view='F',at=8,
                    roles=dict(shank=dict(role='solid_rod',point=[1,8,13],direction=[0,0,-1]),
                               insert='bush'))

    def test_true_end_and_separate_scenes(self):
        q=deepcopy(self.p)
        for neg in (False,True):
            s=model(neg)
            data,a,b=prepare_window(self.p,s,'shank','insert')
            self.assertEqual(data['spec']['side'],'top' if neg else 'bottom')
            self.assertTrue(a['shank'].IsSame(s['shank']))
            self.assertTrue(a['insert'].IsSame(b['insert']))
            self.assertFalse(b['shank'].IsSame(s['shank']))
            self.assertAlmostEqual(data['wave'][0][0],-3)
            self.assertAlmostEqual(data['wave'][-1][0],5)
            self.assertTrue(all(abs(z)>8 for x,z in data['wave']))
            p=window_paths(data,2.)
            self.assertEqual(len(p['material']),2)
            self.assertTrue(p['inside'].endswith('Z') and not p['wave'].endswith('Z'))
        self.assertEqual(q,self.p)

    def test_visibility_and_lining_are_separate(self):
        r=inspect_solids(self.p,self.scene)
        self.assertEqual(r['whole'],['shank'])
        self.assertEqual(r['sectioned'],['insert'])
        self.assertEqual(r['local'],dict(shank=['eye/insert']))
        self.assertEqual(r['issues'],['shank:local_reveal'])
        self.assertEqual(r['eye_seats'][0]['bore_mm'],10)
        self.p['roles']['insert']='housing'
        self.assertNotIn('eye_seats',inspect_solids(self.p,self.scene))

    def test_an_unrelated_cover_blocks_the_local_window(self):
        self.scene['cover']=BRepPrimAPI_MakeBox(gp_Pnt(-6,-5,8),gp_Pnt(9,-2,15)).Shape()
        self.p['roles']['cover']=dict(role='piece')
        # The front cover is removed by the assembly cut, so it cannot hide the wave.
        data,scene,_=prepare_window(self.p,self.scene,'shank','insert')
        self.assertNotIn('cover',scene)
        self.scene['cover']=one(BRepAlgoAPI_Cut(c((1,8,9),(0,0,1),11,8),
                                               c((1,8,8),(0,0,1),6,12)))
        self.p['roles']['cover']=dict(role='washer',point=[1,8,12],direction=[0,0,1])
        with self.assertRaisesRegex(ValueError,'遮挡'):
            prepare_window(self.p,self.scene,'shank','insert')

    def test_partial_shank_or_solid_insert_stays_for_review(self):
        s=dict(self.scene,insert=c((-5,8,0),(1,0,0),5,12))
        self.assertIn('shank/insert:insert_bore_not_confirmed',inspect_solids(self.p,s)['issues'])
        self.scene['shank']=one(BRepAlgoAPI_Cut(self.scene['shank'],c((1,8,8),(0,0,1),2,41)))
        with self.assertRaises(ValueError):
            prepare_window(self.p,self.scene,'shank','insert')
