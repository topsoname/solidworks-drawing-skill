from itertools import product
from math import dist, sqrt, pi
from unittest import TestCase, skipUnless
import xml.etree.ElementTree as ET
from isometric_study import _q, render
try:
    from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
except ImportError:BRepPrimAPI_MakeBox=None


class Orientation(TestCase):
    def test_each_axis_is_unforeshortened(self):
        for eye in product((1,-1),repeat=3):
            origin=_q(eye,(3,4,7))
            for pt in ((5,4,7),(3,6,7),(3,4,9)):
                self.assertAlmostEqual(dist(_q(eye,pt),origin),2.)
            self.assertAlmostEqual(dist(_q(eye,eye),(0.,0.)),0.)


@skipUnless(BRepPrimAPI_MakeBox,'optional geometry kernel')
class StudyDrawing(TestCase):
    def setUp(self):
        self.m=BRepPrimAPI_MakeBox(40.,16.,32.).Shape()
        self.plan=dict(eye=[-1,-1,1],anchor=dict(point=[0,0,0],lowest=True,
                     tag='N',at=[90,88]),paper=[160,110])
        self.cut=dict(parent='F',cut_path=[[12,39],[12,17],[-6,17]],
                      arrows=[[1,0],[0,-1]],lining='solid')

    def test_oblique_projection_checks_a_slot_by_independent_occlusion(self):
        from isometric_study import _cabinet,_project
        from projection_shadow import _flat,_picture
        from view_envelope import discrepancy
        solid=BRepAlgoAPI_Cut(self.m,BRepPrimAPI_MakeBox(
            gp_Pnt(5,-1,8),gp_Pnt(30,7,33)).Shape()).Shape()
        faces,edges,_=_flat(solid)
        for x,z in product((1,-1),repeat=2):
            eye=x,-1,z
            def frame(records):
                return [[(*_cabinet(eye,p),-p[1]) for p in line] for line in records]
            truth=_picture(frame(faces),frame(edges),'U')
            picture=list(_project(solid,eye,1.,cabinet=True))
            result=discrepancy(dict(visible=picture),truth,.0002)
            self.assertEqual(result['length'],0)
            _,info=render(solid,dict(projection='cabinet',eye=eye,scale=1.5))
            self.assertAlmostEqual(dist((0,0),info['depth_axis_mm']),.75)

    def test_front_hole_stays_circular_with_one_partial_back_rim(self):
        from isometric_study import _project
        axis=gp_Ax2(gp_Pnt(18,-1,16),gp_Dir(0,1,0))
        solid=BRepAlgoAPI_Cut(self.m,BRepPrimAPI_MakeCylinder(axis,7.,23.).Shape()).Shape()
        arcs=[s for s in _project(solid,(-1,-1,1),1.,cabinet=True) if len(s)>2]
        self.assertTrue(arcs)
        front=(18,-16)
        rear=tuple(c-16*sqrt(.125) for c in front)
        marks=set()
        for arc in arcs:
            centers=[c for c in (front,rear) if all(abs(dist(c,p)-7.)<1.e-6 for p in arc)]
            self.assertEqual(len(centers),1)
            marks.add(centers[0])
            if centers==[rear]:
                self.assertLessEqual(max(dist(front,p) for p in arc),7.0001)
        self.assertEqual(marks,{front,rear})
        svg,info=render(solid,dict(projection='cabinet',auto_axes=True))
        ET.fromstring(svg)
        self.assertEqual(info['projection'],'cabinet')
        for extra in [dict(eye=[1,1,1]),dict(cut=self.cut)]:
            with self.assertRaises(ValueError):
                render(solid,dict(projection='cabinet',**extra))

    def test_both_faces_of_partial_cut_and_anchor(self):
        svg,row=render(self.m,dict(self.plan,cut=self.cut))
        ET.fromstring(svg)
        self.assertEqual(row['at'],[90.,88.])
        self.assertAlmostEqual(row['section_mm2']['L'],16*15)
        self.assertAlmostEqual(row['section_mm2']['U'],16*12)
        self.assertEqual(svg.count('fill-rule="evenodd"'),2)
        self.assertAlmostEqual(row['width_mm'],56*sqrt(3)/2)
        self.assertIn('>N</text>',svg)

    def test_arc_crosses_the_section_corner_only_once(self):
        axis=gp_Ax2(gp_Pnt(12.,-1.,17.),gp_Dir(0.,1.,0.))
        hole=BRepPrimAPI_MakeCylinder(axis,5.,18.).Shape()
        block=BRepAlgoAPI_Cut(self.m,hole).Shape()
        circle=dict(center=[12,0,17],axis='Y',radius=5)
        svg,r=render(block,dict(self.plan,cut=self.cut,circles=[circle]))
        self.assertAlmostEqual(r['section_mm2']['L'],16*10)
        self.assertAlmostEqual(r['section_mm2']['U'],16*7)
        self.assertEqual(svg.count('id="axes"'),1)
        for key,value in [('center',[12,1,17]),('axis','X'),('radius',6)]:
            with self.assertRaises(ValueError):
                render(block,dict(self.plan,circles=[dict(circle,**{key:value})]))

    def test_opening_in_new_face_excludes_hole(self):
        axis=gp_Ax2(gp_Pnt(-1.,8.,24.),gp_Dir(1.,0.,0.))
        h=BRepPrimAPI_MakeCylinder(axis,3.,42.).Shape()
        block=BRepAlgoAPI_Cut(self.m,h).Shape()
        svg,r=render(block,dict(self.plan,cut=self.cut))
        self.assertAlmostEqual(r['section_mm2']['L'],16*15-pi*9)
        patch=next(line for line in svg.splitlines() if 'fill="url(#hL)"' in line)
        self.assertEqual(patch.count('Z'),2)
        self.assertEqual(render(self.m,self.plan)[1]['section_mm2'],{})

    def test_virtual_dimension_corner_checked_against_both_views(self):
        notch=BRepPrimAPI_MakeBox(gp_Pnt(34,-2,-1),gp_Pnt(41,5,4)).Shape()
        solid=BRepAlgoAPI_Cut(self.m,notch).Shape()
        anchor=dict(kind='envelope',views={'F':[40,0],'R':[0,0],'U':[40,0]},tag='S',lowest=True)
        svg,row=render(solid,dict(eye=[1,-1,1],anchor=anchor))
        self.assertEqual(row['anchor_xyz_mm'],[40.,0.,0.])
        self.assertAlmostEqual(row['anchor_offset_mm'],2.5)
        self.assertFalse(row['anchor_on_vertex'])
        self.assertIn('id="construction"',svg)
        for bad in [dict(anchor,kind='vertex'),dict(anchor,point=[40,0,0]),
                    dict(anchor,views={'U':[40,0],'F':[39,0]}),
                    dict(anchor,views={'U':[40,0],'D':[40,0]}),
                    dict(anchor,views={'F':[40,0],'L':[-2,0]})]:
            with self.assertRaises(ValueError):render(solid,dict(eye=[1,-1,1],anchor=bad))
        # The opposite side uses negative Y in a left view.
        xy=dict(anchor,views={'F':[40,0],'L':[-16,0]})
        _,r=render(solid,dict(eye=[1,1,1],anchor=xy))
        self.assertTrue(r['anchor_on_vertex'])

    def test_sector_guides_do_not_fabricate_an_arc_from_a_full_circle(self):
        for sweep in (pi/2,pi):
            m=BRepPrimAPI_MakeCylinder(10.,14.,sweep).Shape()
            c=dict(center=[0,0,14],radius=10,axis='Z',arc=True)
            svg,row=render(m,dict(eye=[1,-1,1],circles=[c]))
            self.assertEqual(svg.count('id="axes"'),1)
            self.assertEqual(svg.split('id="construction"')[1].split('</g>')[0].count('<path'),round(sweep/(pi/2))*3)
            with self.assertRaises(ValueError):render(m,dict(eye=[1,-1,1],circles=[c,dict(c,arc=False)]))
        for sweep in (2*pi,2*pi/3):
            shape=BRepPrimAPI_MakeCylinder(10.,14.,sweep).Shape()
            with self.assertRaises(ValueError):render(shape,dict(eye=[1,-1,1],circles=[c]))

    def test_clipped_arcs_require_a_point_on_the_surviving_arc(self):
        for a,count in ((pi/6,1),(2*pi/3,2),(5*pi/3,4)):
            shape=BRepPrimAPI_MakeCylinder(10.,12.,a).Shape()
            c=dict(axis='Z',center=[0,0,12],radius=10,arc=True,through=[10*.96,10*.28,12])
            svg,r=render(shape,dict(eye=[1,-1,1],circles=[c,c]))
            arc,=r['trimmed_arcs']
            self.assertAlmostEqual(arc['sweep_deg'],180*a/pi)
            self.assertEqual(arc['segments'],count)
            self.assertEqual(svg.split('id="construction"')[1].split('</g>')[0].count('<path'),count*2)
            self.assertEqual(svg.count('id="axes"'),1)
            for change in (dict(through=[10,0,12]),dict(through=[10*.96,-10*.28,12]),
                           dict(through=[9.6,2.8,10]),dict(through=[9.5,2,12]),
                           dict(arc=False),dict(repeat_visible=True)):
                with self.assertRaises(ValueError):
                    render(shape,dict(eye=[1,-1,1],circles=[dict(c,**change)]))
        with self.assertRaises(ValueError):
            render(BRepPrimAPI_MakeCylinder(10.,12.).Shape(),dict(eye=[1,-1,1],circles=[c]))

    def test_axis_follows_a_bore_only_at_visible_new_openings(self):
        ax=gp_Ax2(gp_Pnt(-2.,8.,16.),gp_Dir(1.,0.,0.))
        hole=BRepPrimAPI_MakeCylinder(ax,4.,45.).Shape()
        plain=BRepAlgoAPI_Cut(self.m,hole).Shape()
        plan=dict(eye=[1,-1,1],circles=[dict(center=[40,8,16],axis='X',radius=4,repeat_visible=True)])
        # The exit viewed through the mouth is not a second front rim.
        self.assertEqual(render(plain,plan)[1]['repeated_rims'],[])
        slot=BRepPrimAPI_MakeBox(gp_Pnt(6,-1,-1),gp_Pnt(33,7,35)).Shape()
        opened=BRepAlgoAPI_Cut(plain,slot).Shape()
        _,rep=render(opened,plan)
        self.assertEqual(len(rep['repeated_rims']),1)
        self.assertAlmostEqual(dist(rep['repeated_rims'][0]['center'],[6,8,16]),0.)
        # A width far smaller than the upper wall height occludes the same edge.
        slot=BRepPrimAPI_MakeBox(gp_Pnt(6,-1,-1),gp_Pnt(6.2,7,35)).Shape()
        thin=BRepAlgoAPI_Cut(plain,slot).Shape()
        self.assertEqual(render(thin,plan)[1]['repeated_rims'],[])
        with self.assertRaises(ValueError):render(plain,dict(plan,axes=[[[0,0,0],[1,-1,1]]]))

    def test_fail_before_drawing_wrong_cut_or_point(self):
        for change in (dict(cut=dict(self.cut,arrows=[[1,0],[0,1]])),
                       dict(cut=dict(self.cut,lining='rib')),
                       dict(cut=self.cut,eye=[1,-1,1]),
                       dict(anchor=dict(point=[3,2,1])),
                       dict(anchor=dict(point=[40,16,32],lowest=True)),
                       dict(eye=[2,1,1]),dict(scale=-1),dict(paper=[45,36])):
            with self.assertRaises(ValueError):
                render(self.m,dict(self.plan,**change))
