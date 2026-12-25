import unittest
from copy import deepcopy
import dimension_evidence as evidence
from bearing_section import bind
from section_scope import evaluate
from section_members import prepare
from assembly_quarter import section
try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeSphere
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
except ImportError:BRepPrimAPI_MakeCylinder=None


def group():
    return dict(id='bearing',rings=['upper','lower'],rolling=['east','west'],accessories=['collar'])


def task(**changes):
    return dict(dict(group(),kind='bearing_section',method='prescribed'),**changes)


class BearingSection(unittest.TestCase):
    def test_direction_and_spacing_not_ordinary_component_alternation(self):
        shown={'upper':[[32,2],[-148,2]],'lower':[[32,2],[122,2]],
               'east':[None],'west':[[122,2]],'collar':[[212,2]]}
        obj=task(shown=shown)
        old=deepcopy(obj)
        r=evidence.check(obj)
        self.assertEqual(old,obj)
        self.assertEqual(r['state'],'adjust')
        self.assertEqual(r['target']['lower'],[32,2])
        self.assertEqual(r['changes']['lower']['patches'],[1])
        self.assertEqual(r['changes']['west']['reason'],'leave_blank')
        self.assertEqual(r['changes']['collar']['reason'],'separate_accessory')
        for k,change in r['changes'].items():
            for i in change['patches']:shown[k][i]=change['style']
        self.assertEqual(evidence.check(obj)['issues'],[])
        shown['collar']=[[212,2.2]]
        self.assertEqual(evidence.check(obj)['state'],'consistent')
        shown['upper'][1][1]=2.5
        self.assertIn('upper:match_rings',evidence.check(obj)['issues'])

    def test_no_hatch_distinct_from_unobserved(self):
        for method in ('general','characteristic'):
            r=evidence.check(task(method=method,shown={'upper':[None],'lower':[[45,3]],'east':[None]}))
            self.assertEqual(r['changes']['lower']['reason'],'leave_blank')
            self.assertEqual(r['unread'],['west','collar'])
            self.assertEqual(r['state'],'review')
        r=evidence.check(task(omit_confirmed=True))
        self.assertTrue(all(s is None for s in r['target'].values()))
        self.assertEqual(r['state'],'plan')

    def test_no_cross_group_guess(self):
        g=group()
        r=evidence.check(task(style=[135,2.4]))
        self.assertEqual(r['target']['collar'],[45,2.4])
        keys=r['roles'].keys()
        for groups,roles in [([g,g],{}),([g,dict(g,id='b')],{}),([g],{'east':'screw'}),
                             ([dict(g,rolling=['missing'])],{}),([g],{'lower':{'role':'ring'}})]:
            with self.assertRaises(ValueError):bind(groups,roles,keys)
        for changes in [dict(method='guess'),dict(shown={'west':[]}),dict(omit_confirmed=1),
                        dict(style=[45,0]),dict(rolling=['upper']),dict(shown={'X':[None]})]:
            with self.assertRaises(ValueError):evidence.check(task(**changes))
        r=evaluate(dict(normal=[1,0,0],point=[0,0,0],parts=[
            dict(role='rolling_element',name='roller'),dict(role='ring',name='unknown')]))
        self.assertEqual(r['exclude'],['roller'])
        self.assertEqual(r['issues'],['unknown:confirm_function'])


    def test_native_readback_distinguishes_pattern_scale_from_mm(self):
        from math import pi
        import native_section_scope as n
        from types import SimpleNamespace as Obj
        from unittest.mock import patch
        roles,_,groups=bind([group()],{},None,native=True)
        self.assertEqual(roles['east'],'rolling_element')
        with self.assertRaises(ValueError):bind([dict(group(),style=[45,3])],{},None,native=True)
        styles={'lower':[('A',pi,1.)],'upper':[('A',0.,1.)],'collar':[('A',0.,2.)]}
        reports,pending=n._bearing_contacts(groups,styles)
        self.assertEqual(pending,[])
        self.assertEqual(reports['bearing']['accessories'],['collar'])
        with patch.object(n,'_touch',return_value=True):
            self.assertEqual(len(n._contrast(dict.fromkeys(styles),styles,groups)),2)
        for h in [('A',pi/2,1.),('B',pi,1.),('A',0.,.5)]:
            with self.assertRaises(ValueError):
                n._bearing_contacts(groups,dict(styles,upper=[h]))
        with self.assertRaises(ValueError):
            n._bearing_contacts(groups,dict(styles,collar=[('A',pi,1.)]))
        v=Obj()
        plan=dict(after=['east','west'],result=dict(issues=[],local={}),lining={},bearings=groups)
        with patch.object(n,'_match',return_value=(Obj(),{},plan['after'])):
            actual=n.verify(v,plan)
        self.assertEqual(len(actual['issues']),3)
        self.assertEqual(actual['bearings']['bearing']['unread'],['upper','lower','collar'])
        self.assertEqual(plan['result']['issues'],[])


def models():
    def ring(z,r=6,R=12):
        def cyl(v):return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0,0,z),gp_Dir(0,0,1)),v,2).Shape()
        from OCP.TopAbs import TopAbs_SOLID
        from section_planes import _objects
        solid,=_objects(BRepAlgoAPI_Cut(cyl(R),cyl(r)).Shape(),TopAbs_SOLID)
        return solid
    def ball(x):return BRepPrimAPI_MakeSphere(gp_Pnt(x,0,0),2.).Shape()
    return dict(upper=ring(2),lower=ring(-4),east=ball(9),west=ball(-9),collar=ring(-6,6,9))


@unittest.skipUnless(BRepPrimAPI_MakeCylinder,'optional OCP')
class Mounted(unittest.TestCase):
    def test_roller_retained_and_behind_members_visible(self):
        bodies=models()
        bodies['north']=BRepPrimAPI_MakeSphere(gp_Pnt(0,9,0),2.).Shape()
        bodies['south']=BRepPrimAPI_MakeSphere(gp_Pnt(0,-9,0),2.).Shape()
        g=group()
        g['rolling']+=['north','south']
        item=dict(kind='section_members',id='A',at=0,view='F',bearings=[g])
        out,parts=prepare(item,bodies)
        self.assertEqual(out['issues'],[])
        self.assertEqual(out['whole'],['east','west'])
        self.assertEqual(out['removed'],['south'])
        self.assertIs(parts['north'],bodies['north'])
        self.assertIs(parts['west'],bodies['west'])
        s=out['bearings']['bearing']['section_styles']
        self.assertEqual(set(s),{'upper','lower','collar'})
        self.assertEqual(s['lower'],s['upper'])
        self.assertNotEqual(s['collar'],s['upper'])

    def test_quarter_render_uses_one_pattern_for_both_rings(self):
        q=dict(axis='Z',eye=[1,-1,1],pivot=[0,0,0],scale=1,bearings=[group()],
               styles={'upper':[36,3],'lower':[126,3],'collar':[36,3]})
        before=deepcopy(q)
        bodies=models()
        solids,masks,report=section(bodies,q)
        self.assertEqual(q,before)
        self.assertIs(solids['east'],bodies['east'])
        self.assertEqual(len(masks),3)
        self.assertEqual(report['upper']['style'],[36,3])
        self.assertEqual(report['lower']['style'],[36,3])
        self.assertNotEqual(report['collar']['style'],report['upper']['style'])
        self.assertTrue(all(len(f)==2 for f,_,_ in masks))
        with self.assertRaises(ValueError):section(bodies,dict(q,preserve=['upper']))
