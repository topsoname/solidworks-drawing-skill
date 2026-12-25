from unittest import TestCase,skipUnless
from tempfile import TemporaryDirectory
from pathlib import Path
from assembly_ports import inspect_solids
from check_stack import solve

try:
    from OCP.gp import gp_Pnt,gp_Trsf,gp_Ax2,gp_Ax1,gp_Dir
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.TopoDS import TopoDS
    from OCP.TopAbs import TopAbs_SOLID
    from section_planes import _objects
    from OCP.STEPControl import STEPControl_Writer,STEPControl_AsIs
except ImportError:BRepPrimAPI_MakeBox=None


def tube(offset=0):
    cut=BRepAlgoAPI_Cut
    def cyl(x,y,r,h):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,y,5),gp_Dir(1,0,0)),r,h).Shape()
    s=cut(cyl(16,4,5,8),cyl(15,4+offset,2,10)).Shape()
    return TopoDS.Solid(next(_objects(s,TopAbs_SOLID)))


def spec(offset=0):
    b=dict(body=BRepPrimAPI_MakeBox(16,9,12).Shape(),cap=tube(offset),
           post=BRepPrimAPI_MakeBox(gp_Pnt(16,2,10),13,3,2).Shape())
    s=dict(kind='port_dimensions',id='outlet',ports=dict(out=['cap',[24,8,5]]),
           bases=dict(floor=['body',[1,2,0]],rear=['body',[0,3,5]]),
           shown=[dict(base='rear',target='overall',value_mm=29)])
    return s,b


@skipUnless(BRepPrimAPI_MakeBox,'optional OCP')
class PortDimensions(TestCase):
    def test_lip_location_not_outermost_point(self):
        q,b=spec()
        r=inspect_solids(q,b)
        self.assertCountEqual(r['issues'],['floor/out:missing','rear/out:missing'])
        self.assertEqual(r['overall']['rear']['low_parts'],['post'])
        self.assertEqual(r['ports']['out']['center'],[24,4,5])
        self.assertEqual({k['target']:k['value_mm'] for k in r['proposal']},{'axis':5,'end':24})
        q['shown'].extend(r['proposal'])
        r=inspect_solids(q,b)
        self.assertFalse(r['issues'])
        self.assertFalse(r['proposal'])

    def test_axis_not_edge_even_if_value_matches(self):
        q,b=spec()
        q['shown'].extend([dict(base='floor',port='out',target='edge',value_mm=5),
                           dict(base='rear',port='out',target='end',value_mm=29)])
        self.assertCountEqual(inspect_solids(q,b)['issues'],
                              ['floor/out:wrong_target','rear/out:check_distance'])

    def test_selected_controls_and_eccentric_ring(self):
        q,b=spec(.4)
        r=inspect_solids(q,b)
        self.assertEqual(r['issues'],['ports/out:confirm_annular_port'])
        self.assertFalse(r['proposal'])
        q,b=spec()
        q['locate']=[['rear','out']]
        r=inspect_solids(q,b)
        self.assertEqual(len(r['proposal']),1)
        self.assertEqual(r['proposal'][0]['target'],'end')

    def test_rotation_and_translation_invariance(self):
        q,b=spec()
        t=gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(-14,21,-7),gp_Dir(2,3,7)),1.39)
        bodies={k:BRepBuilderAPI_Transform(v,t,True).Shape() for k,v in b.items()}
        for name in ['bases','ports']:
            for v in q[name].values():v[1]=list(gp_Pnt(*v[1]).Transformed(t).Coord())
        r=inspect_solids(q,bodies)
        self.assertEqual(len(r['proposal']),2)
        self.assertAlmostEqual(r['proposal'][0]['value_mm'],5)
        self.assertAlmostEqual(r['proposal'][1]['value_mm'],24)
        self.assertAlmostEqual(r['overall']['rear']['value_mm'],29,places=5)
        self.assertNotIn('rear:check_overall',r['issues'])

    def test_oblique_and_missing_point_keep_other_measurements(self):
        q,b=spec()
        q['ports']['not_a_face']=['cap',[24,4,5]]
        t=gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(24,8,5),gp_Dir(0,0,1)),.65)
        b['cap']=BRepBuilderAPI_Transform(b['cap'],t,True).Shape()
        r=inspect_solids(q,b)
        self.assertIn('ports/not_a_face:confirm_plane',r['issues'])
        self.assertIn('rear/out:oblique',r['issues'])
        self.assertEqual(r['proposal'][0]['target'],'axis')

    def test_read_registered_step(self):
        q,b=spec()
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            files={k:k+'.step' for k in b}
            for k,shape in b.items():
                w=STEPControl_Writer()
                w.Transfer(shape,STEPControl_AsIs)
                w.Write(str(p/files[k]))
            job=dict(ports=q,models=files)
            r=solve(job,p)
            self.assertEqual(r['review']['count'],1)
            q['shown'].extend(r['proposal'])
            self.assertFalse(solve(job,p)['issues'])
