from unittest import TestCase,skipUnless
from pathlib import Path
from tempfile import TemporaryDirectory
from check_stack import solve
from face_register import inspect_solids
try:
    from OCP.gp import gp_Pnt,gp_Trsf,gp_Ax2,gp_Ax1,gp_Dir
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeCone
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    from OCP.TopAbs import TopAbs_SOLID
    from section_planes import _objects
    from OCP.STEPControl import STEPControl_Writer,STEPControl_AsIs
except ImportError:BRepPrimAPI_MakeBox=None


def make(offset=0,depth=4,cone=False):
    def pos(x,z):
        return gp_Ax2(gp_Pnt(x,8,z),gp_Dir(0,0,1))
    def cyl(x,z,r,h):return BRepPrimAPI_MakeCylinder(pos(x,z),r,h).Shape()
    def plate(z):return BRepPrimAPI_MakeBox(gp_Pnt(0,0,z),48,16,6).Shape()
    def cut(a,b):return BRepAlgoAPI_Cut(a,b).Shape()
    def one(a):
        body,=_objects(a,TopAbs_SOLID)
        return body
    a=cut(cut(plate(-6),cyl(21,-7,3,9)),cyl(37,-7,2.8,9))
    a=BRepAlgoAPI_Fuse(a,cyl(7,-1,2,4)).Shape()
    b=cut(cut(plate(0),cyl(21+offset,-1,3,9)),cyl(37,-1,2.1,9))
    b=cut(b,cyl(7,-1,2,1+depth))
    if cone:b=cut(b,BRepPrimAPI_MakeCone(pos(7,0),3,2,1).Shape())
    q=dict(id='joint',kind='face_register',faces=[['cover',[2,2,0]],['box',[12,4,0]]],
           links=[dict(id='oil',use='passage',centers=[[21,8,0],[21+offset,8,0]])])
    return q,dict(cover=one(a),box=one(b))


@skipUnless(BRepPrimAPI_MakeBox,'optional OCP')
class FaceRegister(TestCase):
    def test_matching_centers_mixed_sizes(self):
        r=inspect_solids(*make())
        self.assertEqual(r['issues'],[])
        self.assertGreater(r['contact_mm2'],600)
        self.assertEqual([x['type'] for x in r['coincident']],
                         ['boss_opening','two_openings','two_openings'])
        self.assertEqual(r['coincident'][2]['mouths_mm'],[5.6,4.2])
        self.assertEqual(r['coincident'][0]['radial_margin_mm'],0)
        self.assertFalse(r['unpaired'])

    def test_passage_is_not_concentricity_or_full_path(self):
        q,b=make(offset=1)
        r=inspect_solids(q,b)
        self.assertEqual(len(r['coincident']),2)
        self.assertEqual(r['checks']['oil']['overlap'],'positive')
        self.assertFalse(r['issues'])
        q['links'][0]['use']='coaxial'
        self.assertEqual(inspect_solids(q,b)['issues'],['oil:different_axes'])
        q.pop('links')
        r=inspect_solids(q,b)
        self.assertIn('confirm_offset_mouths',r['issues'])
        self.assertEqual(len(r['unpaired']),2)

    def test_tangent_is_not_open_and_no_guess(self):
        for offset,state in [(6,'tangent_or_uncertain'),(7,'separate')]:
            q,b=make(offset)
            r=inspect_solids(q,b)
            self.assertEqual(r['checks']['oil']['overlap'],state)
            self.assertEqual(r['issues'],['oil:no_proven_open_area'])
            q['links'][0]['centers'][1][0]-=.1
            r=inspect_solids(q,b)
            self.assertIn('oil:confirm_mouth',r['issues'])
            self.assertFalse(r['checks'])

    def test_depth_and_entry_not_thread(self):
        q,b=make(depth=2,cone=True)
        q['links'].append(dict(id='stop',use='locating',centers=[[7,8,0],[7,8,0]]))
        r=inspect_solids(q,b)
        self.assertEqual(r['checks']['stop']['mouths_mm'],[4,6])
        self.assertEqual(r['faces'][1]['rims'][0]['wall'],'cone')
        self.assertEqual(r['issues'],['check_solid_intersection'])
        self.assertAlmostEqual(r['solid_overlap_mm3'],12.566370614)
        q['links'][0]['use']='locating'
        self.assertIn('oil:check_locator',inspect_solids(q,b)['issues'])

    def test_invalid_plane_contact_and_links(self):
        q,b=make()
        q['faces'][1][1]=[21,8,0]
        self.assertIn('select_material_interior',inspect_solids(q,b)['issues'])
        q['faces'][1][1]=[1,2,6]
        self.assertIn('not_opposed_in_plane',inspect_solids(q,b)['issues'])
        q['faces'][1][1]=[67,2,0]
        b['box']=BRepPrimAPI_MakeBox(gp_Pnt(62,0,0),16,16,6).Shape()
        self.assertIn('no_contact_patch',inspect_solids(q,b)['issues'])
        q['links']*=2
        with self.assertRaises(ValueError):inspect_solids(q,b)

    def test_assembly_frame(self):
        q,b=make(6)
        t=gp_Trsf()
        t.SetRotation(gp_Ax1(gp_Pnt(3,-2,6),gp_Dir(1,6,2)),1.11)
        b={k:BRepBuilderAPI_Transform(v,t,True).Shape() for k,v in b.items()}
        def point(p):return list(gp_Pnt(*p).Transformed(t).Coord())
        for v in q['faces']:v[1]=point(v[1])
        q['links'][0]['centers']=list(map(point,q['links'][0]['centers']))
        r=inspect_solids(q,b)
        self.assertEqual(r['issues'],['oil:no_proven_open_area'])
        self.assertEqual(len(r['coincident']),2)
        self.assertAlmostEqual(r['checks']['oil']['delta_mm'],6)

    def test_step_assembly_triage(self):
        q,b=make(6)
        with TemporaryDirectory() as tmp:
            p=Path(tmp)
            files={k:k+'.step' for k in b}
            for k,shape in b.items():
                w=STEPControl_Writer()
                w.Transfer(shape,STEPControl_AsIs)
                w.Write(str(p/files[k]))
            r=solve(dict(interface=q,models=files),p)
            self.assertEqual(r['issues'],['oil:no_proven_open_area'])
            self.assertEqual(r['review']['count'],1)
