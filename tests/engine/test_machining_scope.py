from math import sqrt
from unittest import TestCase, skipUnless
from unittest.mock import patch

from machining_scope import inspect
from step_sight import export, review
from test_prism_faces import prism, BRepPrimAPI_MakePrism
from test_finish_coverage import stepped
from turret_surfaces import analyze_surfaces


def ask(point, **opts):
    return dict(dict(id='rim', point=list(point), scope='band', axis='Z'), **opts)


def at(p=5):
    return (3, 5+6*sqrt(3), p)


@skipUnless(BRepPrimAPI_MakePrism, 'optional geometry kernel')
class Faces(TestCase):
    def test_resolve_faces_from_an_interior_seed(self):
        for axis,p in [('X',[4,3,5+6*sqrt(3)]),('Z',at(7))]:
            case = inspect(prism(6,0,axis),[ask(p,axis=axis)])
            self.assertEqual(case['total'],6)
            self.assertEqual(len(case['groups'][0]['members']),6)

    def test_different_view_of_one_real_flat_does_not_add_a_part(self):
        part = prism(6,0)
        out = inspect(part, [ask(at()), dict(id='other', point=list(at(8)), scope='face')])
        self.assertIsNone(out['total'])
        self.assertEqual(out['unique_resolved'],6)
        self.assertEqual(out['overlaps'][0]['sources'],['rim','other'])

    def test_two_caps_separated_by_a_neck(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder
        from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir, gp_Trsf, gp_Vec
        part = prism(4,45)
        tr = gp_Trsf()
        tr.SetTranslation(gp_Vec(0,0,17))
        remote = BRepBuilderAPI_Transform(part,tr,True).Shape()
        shaft = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(3,5,9),gp_Dir(0,0,1)),4,9).Shape()
        body = BRepAlgoAPI_Fuse(BRepAlgoAPI_Fuse(part,shaft).Shape(),remote).Shape()
        y = 5+6*sqrt(2)
        rows = [ask([3,y,z],id='end'+str(i)) for i,z in enumerate([3,20])]
        self.assertEqual(inspect(body,rows)['total'],8)
        self.assertEqual(inspect(body,rows[:1])['total'],4)

    def test_ambiguous_scope_is_only_a_question(self):
        body = prism(6,0)
        findings = review(body, {'L':dict(machining=[ask(at(),scope='unknown')],scan=False)})
        data = findings['L']['machining']
        self.assertEqual(data['groups'][0]['choices'],[1,6])
        self.assertEqual(data['unique_resolved'],0)
        self.assertIsNone(data['total'])
        self.assertEqual(findings['L']['issues'],1)
        self.assertIn('confirm_scope',str(export(findings,True)['projection_review']))

    def test_edge_or_mismatch_or_wrong_type(self):
        for item in (ask(at(0)),ask(at(),sides=4),ask(at(),profile='socket'),ask([3,5,8])):
            self.assertIsNone(inspect(prism(6,0),[item])['total'])

    def test_secretly_different_pads_are_not_one_mirror_group(self):
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
        from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
        def block(x):
            stock=BRepPrimAPI_MakeBox(gp_Pnt(-12,-18,0),24,36,10).Shape()
            slot=BRepPrimAPI_MakeBox(gp_Pnt(-13,-6,5),26,12,6).Shape()
            m=BRepAlgoAPI_Cut(stock,slot).Shape()
            for a,b in ((1,-12),(x,12)):
                hole=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(a,b,7),gp_Dir(0,0,1)),2,5).Shape()
                m=BRepAlgoAPI_Cut(m,hole).Shape()
            return m
        plane=dict(point=[2,0,0],normal=[0,-3,0])
        pad=dict(id='pads',point=[-6,11,10],scope='symmetric',mirror=plane)
        foot=dict(pad,id='foot',point=[-6,11,0])
        part=block(1)
        report=inspect(part,[pad,foot])
        self.assertEqual(report['total'],3)
        self.assertEqual(report['groups'][0]['members'],[[-6,11,10],[-6,-11,10]])
        self.assertTrue(report['groups'][1]['shared_face'])
        self.assertIsNone(inspect(part,[pad,dict(id='repeat',point=[-5,-11,10],scope='face')])['total'])
        other=inspect(block(-1),[pad])
        self.assertEqual(other['groups'][0]['reason'],'check_reflected_face')
        self.assertIsNone(other['total'])
        q=review(part,{'U':dict(machining=[dict(pad,scope='unknown')],scan=False)})
        info=q['U']['machining']
        self.assertEqual(info['groups'][0]['choices'],[1,2])
        self.assertIsNone(info['total'])
        self.assertEqual(info['unique_resolved'],0)
        self.assertIn('confirm_scope',str(export(q,True)['projection_review']))

    def test_mirror_plane_must_match_an_outward_flat(self):
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.gp import gp_Pnt
        body=BRepPrimAPI_MakeBox(gp_Pnt(2,1,3),12,8,10).Shape()
        def req(x):
            return dict(id='faces',scope='symmetric',point=[2,3,6],
                        mirror=dict(point=[x,2,2],normal=[1,0,0]))
        self.assertEqual(inspect(body,[req(8)])['total'],2)
        self.assertIsNone(inspect(body,[req(2)])['total'])
        self.assertIsNone(inspect(body,[req(7)])['total'])
        for kw in (dict(axis='X'),dict(scope='face'),dict(mirror={}),dict(scope='band')):
            with self.assertRaises(ValueError):
                inspect(body,[dict(req(8),**kw)])

    def test_socket_is_not_the_exterior(self):
        from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
        from OCP.gp import gp_Pnt
        stock = BRepPrimAPI_MakeBox(gp_Pnt(-20,-20,1),44,44,8).Shape()
        part = BRepAlgoAPI_Cut(stock,prism(4,45)).Shape()
        choice = ask([3,5+6*sqrt(2),4],profile='socket')
        self.assertEqual(inspect(part,[choice])['total'],4)
        self.assertIsNone(inspect(part,[dict(choice,profile='outer')])['total'])

    def test_rotated_set_on_y_axis(self):
        from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
        from OCP.gp import gp_Trsf, gp_Ax1, gp_Pnt, gp_Dir
        from math import pi
        tr = gp_Trsf()
        tr.SetRotation(gp_Ax1(gp_Pnt(),gp_Dir(1,0,0)), -pi/2)
        part = BRepBuilderAPI_Transform(prism(6,0),tr,True).Shape()
        r = inspect(part,[ask([3,5,-(5+6*sqrt(3))],axis='Y')])
        self.assertEqual(r['total'],6)


class TrackProof(TestCase):
    def test_failed_group_receipt_reopens_coverage(self):
        args = stepped()
        args[4]['left'].clear()
        required = {823:.8,31:'0.80',32:.8}
        planned, = analyze_surfaces(*args,requirements=required)['additions']
        pos = planned['xy']
        far = 176. if pos[1]<118. else 133.
        proc = dict(symbol=1,lay=0,texture=-1,around=False,grinding=False,gost=False,
                    fields=['']*4+['0.8']+['']*5)
        native = dict(n='common',t=7,kind=1,p=[*pos,0],targets=[planned['edge']],
                      text=[['0.8',pos[0]-3,pos[1],0,3.5,0]],process=proc,
                      line=[[320.,pos[1],320.,far]])
        args[4]['section'].append(native)
        plan = analyze_surfaces(*args,requirements=required)
        self.assertEqual(plan['coverage']['verified'],sorted(required))
        self.assertEqual(len(plan['shared_finishes']),1)
        with patch('finish_tracks.receipt',return_value=None):
            broken = analyze_surfaces(*args,requirements=required)
        self.assertFalse(broken['coverage']['verified'])
        self.assertEqual(broken['coverage']['outstanding'],sorted(required))
        self.assertFalse(broken['additions'])
