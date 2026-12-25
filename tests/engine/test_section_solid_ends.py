import unittest
from section_planes import sections, _objects
from section_members import prepare
try:
    from OCP.gp import gp_Pnt, gp_Dir, gp_Ax2
    from OCP.TopAbs import TopAbs_SOLID
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakeBox
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
except ImportError:BRepPrimAPI_MakeBox=None


def cyl(p,d,r,h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*p),gp_Dir(*d)),r,h).Shape()


def box(a,b):
    return BRepPrimAPI_MakeBox(gp_Pnt(*a),gp_Pnt(*b)).Shape()


def modify(op,m,n):
    one,=_objects(op(m,n).Shape(),TopAbs_SOLID)
    return one


@unittest.skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class SolidEnds(unittest.TestCase):
    def setUp(self):
        stock=box((0,-9,-10),(16,9,10))
        a=cyl((0,0,2),(-1,0,0),5,14)
        b=cyl((16,0,-1),(1,0,0),4,20)
        self.body=modify(BRepAlgoAPI_Fuse,modify(BRepAlgoAPI_Fuse,stock,a),b)
        self.jobs=[dict(id='left',axis='X',role='pin',xy=[-4,2]),
                   dict(id='right',axis='X',role='solid_rod',xy=[30,-1])]
        self.req=dict(kind='full',id='A',at=0,parent='R',solid_ends=self.jobs)

    def test_two_ends_and_core_not_one_cut_state(self):
        shown=[dict(xy=p,hatched=flag) for p,flag in
               [([-7,3],True),([20,-1],False),([13,6],False),([30,8],False)]]
        row,=sections(self.body,'F',[dict(self.req,shown=shown,linework={})])
        self.assertEqual(row['status'],'review')
        self.assertEqual([p['action'] for p in row['checks']],['clear_hatch','keep','add_hatch','keep'])
        self.assertEqual([p['material'] for p in row['checks']],[True,True,True,False])
        self.assertAlmostEqual(row['material_area_mm2'],620.)
        self.assertAlmostEqual(row['area_mm2']+sum(p['clear_area_mm2'] for p in row['solid_ends']),620.)
        self.assertEqual(row['linework']['beyond'],[])
        for end in row['solid_ends']:
            self.assertEqual(len(end['limits']),2)
            self.assertEqual(end['limits'][0][-1],end['limits'][1][0])
        self.assertAlmostEqual(row['solid_ends'][0]['free_end'][0],-14)
        self.assertAlmostEqual(row['solid_ends'][1]['root'][0],16)

    def test_counterview_and_flats(self):
        body=self.body
        for a,b in ((-8,-3),(3,8)):
            body=modify(BRepAlgoAPI_Cut,body,box((-16,a,-5),(0,b,10)))
        jobs=[dict(p,xy=[-p['xy'][0],p['xy'][1]]) for p in self.jobs]
        row,=sections(body,'B',[dict(self.req,solid_ends=jobs)])
        self.assertEqual(row['status'],'planned')
        self.assertAlmostEqual(row['solid_ends'][0]['free_end'][0],14.)

    def test_off_plane_drilling_or_shortened_shoulder(self):
        for hole in (cyl((-16,2.,2),(1,0,0),.7,13),
                     cyl((-8,2,-7),(0,0,1),.7,17),cyl((-17,0,2),(1,0,0),2,6)):
            body=modify(BRepAlgoAPI_Cut,self.body,hole)
            row,=sections(body,'F',[self.req])
            self.assertEqual(row['status'],'uncertain',row)
            self.assertEqual(row['regions'],[])

    def test_assembly_preserves_full_silhouette(self):
        bodies={'shell':self.body,'shaft':cyl((40,0,0),(0,0,1),3,15)}
        req=dict(kind='section_members',id='s',at=0,view='F',solid_ends={'shell':self.jobs},
                 roles={'shell':'housing','shaft':dict(role='solid_shaft',direction=[0,0,1],point=[40,0,0])})
        out,selection=prepare(req,bodies)
        self.assertFalse(out['issues'])
        self.assertEqual(set(selection),{'shell','shaft'})
        self.assertEqual(out['sectioned'],['shell'])
        self.assertEqual(out['whole'],['shaft'])
        self.assertEqual(len(out['solid_ends']['shell']['solid_ends']),2)
        out,selection=prepare(dict(req,at=1),bodies)
        self.assertIn('shell:solid_end_scope',out['issues'])
        self.assertFalse(selection)
        with self.assertRaises(ValueError):prepare(dict(req,solid_ends={'shaft':self.jobs}),bodies)

    def test_wrong_selection_and_repeated_end(self):
        for spec in [dict(self.req,at=.25),
                     dict(self.req,solid_ends=[dict(self.jobs[0],axis='Y')]),
                     dict(self.req,solid_ends=[*self.jobs,dict(self.jobs[1],id='again')])]:
            row,=sections(self.body,'F',[spec])
            self.assertEqual(row['status'],'uncertain')
        for edits in [dict(solid_ends=[]),dict(shaft_axis='X'),dict(solid_ends=[*self.jobs,self.jobs[0]]),
                      dict(solid_ends=[dict(self.jobs[1],role='unknown')])]:
            with self.assertRaises(ValueError):sections(self.body,'F',[dict(self.req,**edits)])
