"""A saddle is a trimmed curve, not a replacement circle or chord."""
import unittest
from importlib.util import find_spec
from math import hypot, sqrt
from projection_saddles import audit, points, merge, _limits

def branch(a,b,visible=True):
    return dict(axis=0,center=[2.,-1.],difference_mm2=51.,span=[a,b],
                sign=-1,visible=visible)


class Branches(unittest.TestCase):
    def test_trims_and_visible_priority(self):
        parts=[branch(-5,9,False),branch(3,7),branch(0,3)]
        merged=list(merge(parts))
        self.assertEqual([(m['span'],m['visible'])for m in merged],
                         [([-5,0],False),([0,7],True),([7,9],False)])
        geometry=[dict(a=(0,0),b=(8,0),visible=True)]
        draft=dict(visible=[[(0,0),(8,0)]],hidden=[],intersections=[branch(-5,3,False)])
        result=audit(geometry,draft,parts,len(parts))
        self.assertEqual(result['status'],'different')
        self.assertEqual(len(result['edits']['restyle']),1)
        self.assertEqual(len(result['edits']['add']),2)
        corrected=result['revised']
        self.assertEqual(audit(geometry,corrected,parts,len(parts))['status'],'agrees')
        self.assertEqual(audit(geometry,draft,parts,4)['status'],'review')
        with self.assertRaises(ValueError):
            audit(geometry,dict(draft,intersections=[dict(branch(-2,7),sign=0)]),parts,3)

    def test_section_clips_both_sides_of_a_turn_and_tangencies(self):
        from projection_saddles import clip
        b=branch(-5,9)
        r=list(clip(b,(1,-10,-9),1.e-6))
        self.assertEqual(len(r),2)
        for a in r:
            for x in a['span']:self.assertIn(round((x-2)**2),[13,30])
        self.assertEqual(list(clip(b,(1,-1-sqrt(51),100),1.e-6)),[])
        one,=clip(dict(b,axis=1),(1,-2,3),1.e-6)
        self.assertEqual(one['span'],[-2,3])

    def test_extremum_and_chord_error(self):
        for scale in (.1,1.,12.):
            curve=list(points(branch(-5.,9.),scale))
            for a,b in zip(curve,curve[1:]):
                x=(a[0]+b[0])/2
                h=(a[1]+b[1])/2
                self.assertLessEqual(abs(h+1+hypot(x-2,sqrt(51)))*scale,.003)
        with self.assertRaises(ValueError):
            list(_limits([complex(-7,-10),complex(1,-15),complex(7,-10)],51,-1))

    def test_omitted_hidden_is_not_a_deletion_request(self):
        geometry=[dict(a=(0,0),b=(8,0),visible=True)]
        draft=dict(visible=[[(0,0),(8,0)]])
        self.assertEqual(audit(geometry,draft,[branch(-5,9,False)],1)['status'],'agrees')


@unittest.skipUnless(find_spec('OCP'),'optional geometry package')
class Solids(unittest.TestCase):
    def _barrel(self,shift=0):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
        from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        def shaft(p,n,r,h):
            return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p),gp_Dir(*n)),r,h).Shape()
        m=shaft((7,-29,3),(0,1,0),18.,52)
        for z,d,r in [(-18,42,4.),(-18,7,8.)]:
            port=shaft((7+shift,2,z),(0,0,1),r,d)
            m=BRepAlgoAPI_Cut(m,port).Shape()
        return m

    def test_half_section_separates_whole_and_cut_sides(self):
        from section_planes import sections
        from step_sight import review,export
        m=self._barrel()
        spec=dict(id='s',kind='half',at=7,side='top',divider=3,parent='F')
        def section(ink):
            return sections(m,'L',[dict(spec,linework=ink)])[0]
        r=section(dict(drawn=[],complete=True))['linework']
        self.assertEqual(len(r['add_intersections']),2)
        edge,=r['missing_beyond_intersections']
        self.assertEqual(edge['sign'],1)
        self.assertEqual(r['unsupported_curves'],0)
        good=r['revised']
        self.assertEqual(section(good)['status'],'agrees')
        wrong=dict(good,intersections=[dict(edge,span=[-12,-3])])
        more=section(wrong)
        self.assertEqual(more['status'],'review')
        self.assertEqual(more['linework']['remove_intersections'][0]['span'],[-12,-6])
        self.assertEqual(more['linework']['missing_beyond_intersections'][0]['span'],[-3,2])
        self.assertEqual(section(more['linework']['revised'])['status'],'agrees')
        results=review(m,{'L':dict(scan=False,sections=[dict(spec,linework=wrong)])})
        item,=export(results,True)['projection_review']['tasks']
        self.assertIn('相贯线',item['reason'])
        self.assertNotIn('revised',item['evidence']['linework'])
        with self.assertRaises(ValueError):
            section(dict(intersections=[branch(0,3,False)]))

    def test_two_lips_in_shifted_barrel(self):
        from step_sight import review
        from study_views import render
        m=self._barrel()
        _,info=render(m,dict(method='first',views=['F','L','R','U'],scale=.75))
        for name,x in (('L',-2),('R',2)):
            groups=info['views'][name]['intersections']
            self.assertEqual(len(groups),2)
            for r in groups:
                rad=4 if r['sign']==1 else 8
                self.assertEqual(r['difference_mm2'],18**2-rad**2)
                self.assertEqual(r['center'],[x,3])
                self.assertAlmostEqual(r['span'][0],x-rad,places=5)
                self.assertAlmostEqual(r['span'][1],x+rad,places=5)
        def check(draft):
            return review(m,dict(L=dict(draft=draft,scan=False)))['L']['draft']
        draft=check(dict(visible=[],hidden=[]))['revised']
        self.assertEqual(check(draft)['status'],'agrees')
        removed=draft['intersections'].pop()
        curve=list(points(removed,1))
        draft['visible'].append([curve[0],curve[-1]])
        edits=check(draft)['edits']
        self.assertEqual(len(edits['remove']),1)
        self.assertEqual(len(edits['add']),1)
        self.assertEqual(edits['add'][0]['stroke'],removed)

    def test_skew_bore_stays_unresolved(self):
        from step_sight import _project
        parts=[]
        _,others=_project(self._barrel(.6),'L',paper=parts)
        self.assertFalse(parts)
        self.assertGreater(others,0)

    def test_tangent_cone_has_an_elliptic_footprint(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeCone
        from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
        from step_sight import _project
        stock=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0,-25,0),gp_Dir(0,1,0)),15,50).Shape()
        k=.4
        b=hypot(1.,k)
        z=k*15/b
        tool=BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0,0,z),gp_Dir(0,0,1)),
                                  15/b,15/b-14*k,14).Shape()
        solid=BRepAlgoAPI_Fuse(stock,tool).Shape()
        lines,left=_project(solid,'U',paper=[])
        self.assertEqual(left,0)
        curves=[e for e in lines if 'semi_minor' in e]
        self.assertTrue(curves)
        for c in curves:
            self.assertAlmostEqual(c['semi_minor'],15)
            self.assertAlmostEqual(c['semi_major'],15*b)
