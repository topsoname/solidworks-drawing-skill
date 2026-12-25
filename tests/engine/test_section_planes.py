"""Sections are material intersections. Projected concentric lines alone are not."""
from unittest import TestCase
from math import pi
from section_planes import _mark,sections


class SectionDirections(TestCase):
    bounds=((-23.,-13.,-11.),(43.,27.,15.))

    def test_half_round_on_a_real_ledge_not_a_quarter_or_slot_wall(self):
        from section_planes import groove_centers
        def line(a,b):return dict(a=a,b=b)
        chord=[line([-10,0],[-4,0]),dict(a=[-4,0],b=[4,0],center=[0,0],radius=4,sweep_rad=-pi),
               line([4,0],[10,0]),line([10,0],[-10,0])]
        def plan(f):
            return groove_centers([dict(outer=dict(edges=f))])
        self.assertEqual(plan(chord)[0]['center'],[0,0])
        split=[chord[0],dict(chord[1],b=[0,4],sweep_rad=-pi/2),
               dict(chord[1],a=[0,4],sweep_rad=-pi/2),*chord[2:]]
        self.assertEqual(plan(split)[0]['edges'],[1,2])
        self.assertEqual(plan(split[2:]+split[:2])[0]['edges'],[4,0])
        split[2]=dict(split[2],sweep_rad=pi/2)
        self.assertFalse(plan(split))
        chord[0]=line([-4,5],[-4,0])
        self.assertFalse(plan(chord))

    def test_full_projection_against_opposite_parent(self):
        spec=dict(kind='full',at=6,parent='U')
        above=_mark(spec,'F',self.bounds)
        below=_mark(dict(spec,parent='D'),'F',self.bounds)
        for p,q in zip(above['arms'],below['arms']):
            self.assertEqual((p['at'][1],q['at'][1]),(6.,-6.))
            self.assertEqual((p['arrow'],q['arrow']),([0,1],[0,-1]))
        self.assertIsNone(above['corner'])

    def test_view_transform_keeps_removed_quadrant(self):
        base=dict(kind='half',side='top',parent='L',at=4,divider=-1)
        for view,a,b in [('L',-4,-1),('R',4,1)]:
            for side,t in [('top',1),('bottom',-1)]:
                for target,k in [('F',1),('B',-1)]:
                    spec=dict(base,side=side,parent=view)
                    trace=_mark(spec,target,self.bounds)
                    self.assertEqual(trace['corner'],[a,-1])
                    p,q=trace['arms']
                    self.assertEqual(p['out'],[0,t])
                    self.assertEqual(q['out'],[-b*k,0])
                    self.assertEqual(p['arrow'],[b*k,0])
                    self.assertEqual(q['arrow'],[0,-t])
        plan=_mark(dict(base,parent='U',side='left',divider=-5),'F',self.bounds)
        self.assertEqual(plan['corner'],[-5,4])
        with self.assertRaises(ValueError):_mark(dict(base,side='right'),'F',self.bounds)
        with self.assertRaises(ValueError):_mark(dict(base,parent='B'),'F',self.bounds)

    def test_elbow_with_arrowheads_roundtrips_all_view_orders(self):
        from section_planes import half_from_path,AXES,_SIDE,Unclear
        count=0
        for parent,axes in AXES.items():
            for view,vaxes in AXES.items():
                if abs(axes[2])==abs(vaxes[2]):continue
                for side,(i,d) in _SIDE.items():
                    if abs(vaxes[i])==abs(axes[2]):continue
                    expected=dict(at=3.25,side=side,divider=-2.5)
                    trace=_mark(dict(expected,kind='half',parent=parent),view,self.bounds)
                    a,b=trace['arms']
                    for x,y in ((a,b),(b,a)):
                        path=[x['at'],trace['corner'],y['at']]
                        arrows=[x['arrow'],y['arrow']]
                        self.assertEqual(half_from_path(view,parent,path,arrows),expected)
                        self.assertEqual(half_from_path(view,parent,path),expected)
                        with self.assertRaises(Unclear):half_from_path(view,parent,path,arrows[::-1])
                        count+=1
        self.assertEqual(count,96)

    def test_corner_overrides_guess_and_disallows_opposite_view(self):
        from section_planes import half_from_path,Unclear
        path=[[2,38],[2,-3],[-41,-3]]
        resolved=dict(at=2.,side='top',divider=-3.)
        self.assertEqual(half_from_path('F','R',path,[[9,0],[0,-5]]),resolved)
        with self.assertRaises(Unclear):half_from_path('B','R',path)
        with self.assertRaises(Unclear):half_from_path('F','R',path,[[9,0],[0,5]])
        with self.assertRaises(Unclear):half_from_path('F','R',[[2,5],[2,2],[2,9]])
        with self.assertRaises(Unclear):half_from_path('F','R',[[1,5],[2,2],[-1,2]])

    def test_marking_policy_depends_on_evidence(self):
        base=dict(kind='full',parent='U',at=0,symmetry=True,adjacent=True)
        def mode(**changes):return _mark(dict(base,**changes),'F',self.bounds)['marking']
        self.assertEqual(mode(),'full')
        self.assertEqual(mode(marking='gb'),'optional')
        self.assertEqual(mode(marking='gb',symmetry=False),'arrows_optional')
        self.assertEqual(mode(marking='gb',adjacent=False),'full')
        with self.assertRaises(ValueError):mode(marking='gb',adjacent=1)


try:
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox,BRepPrimAPI_MakeCylinder
    from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut
    from OCP.gp import gp_Pnt,gp_Ax2,gp_Dir
    from step_sight import review,export
except ImportError:
    pass
else:
    def cylinder(radius,lo=-5.,to=35.,y=8.):
        return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(lo,y,-2),gp_Dir(1,0,0)),radius,to-lo).Shape()

    class Material(TestCase):
        def test_splines_are_classified_by_control_polygon_in_the_right_space(self):
            from OCP.BRepAdaptor import BRepAdaptor_Curve
            from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeEdge
            from OCP.Geom import Geom_BezierCurve
            try:from OCP.collections import Array1_gp_Pnt as TColgp_Array1OfPnt
            except ImportError:from OCP.TColgp import TColgp_Array1OfPnt
            from step_sight import _straight_projection
            def straight(pts,d=3):
                poles=TColgp_Array1OfPnt(1,len(pts))
                for i,p in enumerate(pts,1):poles.SetValue(i,gp_Pnt(*p))
                edge=BRepBuilderAPI_MakeEdge(Geom_BezierCurve(poles)).Edge()
                return _straight_projection(BRepAdaptor_Curve(edge),pts[0][:d],pts[-1][:d])
            self.assertTrue(straight([(1,2,4),(7,8,16),(8,9,18)]))
            curved=[(0,0,0),(1,0,2),(2,0,-2),(3,0,0)]
            self.assertTrue(straight(curved,2))
            self.assertFalse(straight(curved))
            self.assertFalse(straight([(0,0,0),(2,2,2),(1,1,1),(3,3,3)]))

        def test_loft_cut_has_a_trapezoid_with_both_sloping_edges(self):
            from OCP.BRepOffsetAPI import BRepOffsetAPI_ThruSections
            from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon
            loft=BRepOffsetAPI_ThruSections(True,True,1.e-7)
            for z,r in [(2,12),(27,6)]:
                loop=BRepBuilderAPI_MakePolygon()
                for i,j in ((-1,-1),(1,-1),(1,1),(-1,1)):
                    loop.Add(gp_Pnt(i*r,j*r,z))
                loop.Close()
                loft.AddWire(loop.Wire())
            loft.Build()
            for view in ('F','L'):
                cut,=sections(loft.Shape(),view,[dict(kind='break',at=0,id='section')])
                self.assertAlmostEqual(cut['area_mm2'],450)
                self.assertEqual(len(cut['regions'][0]['outer']['edges']),4)

        def test_tangent_seams_in_cylinder_do_not_void_a_real_port(self):
            from OCP.BRepAlgoAPI import BRepAlgoAPI_Fuse
            def join(a,b):
                op=BRepAlgoAPI_Fuse(a,b)
                op.SimplifyResult()
                return op.Shape()
            def box(x,z,u,v):
                return BRepPrimAPI_MakeBox(gp_Pnt(x,-8,z),gp_Pnt(u,8,v)).Shape()
            base=cylinder(10,0,24,0)
            body=join(join(base,box(4,4,18,10)),box(1,8,23,13))
            port=BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(6,-12,10),gp_Dir(0,1,0)),1,24).Shape()
            result=sections(BRepAlgoAPI_Cut(body,port).Shape(),'F',[
                dict(id='A',kind='full',at=0,parent='U',shown=[
                    dict(xy=[6,10],hatched=False),dict(xy=[2,9],hatched=True),
                    dict(xy=[21,5],hatched=True)])])[0]
            self.assertEqual(result['status'],'agrees',result)
            self.assertAlmostEqual(result['area_mm2'],24*20+22*5-pi)
            self.assertEqual(sum(len(q['openings']) for q in result['regions']),1)

        def test_stepped_blind_bore_has_a_disk_and_an_annulus(self):
            part=BRepAlgoAPI_Cut(cylinder(14.),cylinder(7.,-8.,4.)).Shape()
            seen=[dict(xy=[8,-2],hatched=True),dict(xy=[8,9],hatched=False),
                  dict(xy=[8,12],hatched=True)]
            a=dict(kind='break',at=-2.,id='cut',shown=seen)
            b=dict(kind='break',at=9.,id='other')
            out=review(part,{'R':dict(sections=[a,b]),'L':dict(sections=[b])})
            ring,shaft=out['R']['sections']
            self.assertEqual(out['R']['issues'],1)
            self.assertEqual(ring['regions'][0]['shape'],'annulus')
            self.assertEqual(ring['regions'][0]['outer']['center'],[8.,-2.])
            self.assertAlmostEqual(ring['regions'][0]['openings'][0]['radius'],7.)
            self.assertAlmostEqual(ring['area_mm2'],147.*pi)
            self.assertEqual(shaft['regions'][0]['shape'],'disk')
            self.assertAlmostEqual(shaft['area_mm2'],196.*pi)
            self.assertEqual(out['L']['sections'][0]['regions'][0]['outer']['center'],[-8.,-2.])
            self.assertEqual([r['action'] for r in ring['checks']],
                             ['clear_hatch','add_hatch','review_boundary'])
            task,=export(out,True)['projection_review']['tasks']
            self.assertIn('断口',task['reason'])
            self.assertEqual(task['evidence']['at'],-2.)
            self.assertEqual(task['view'],'R')
            self.assertEqual(export(out,False)['views']['R']['sections'],2)
            self.assertNotIn('regions',task['evidence'])
            self.assertEqual(shaft['status'],'planned')
            ok=sections(part,'R',[dict(a,shown=[dict(xy=[8,-2],hatched=False),
                                                 dict(xy=[8,9],hatched=True)])])[0]
            self.assertEqual(ok['status'],'agrees')

        def test_side_and_end_cuts_are_not_interchangeable(self):
            part=BRepAlgoAPI_Cut(cylinder(15.),cylinder(5.,-6.,37.,y=11.)).Shape()
            cross=sections(part,'R',[dict(id='cut',kind='break',at=3)])[0]
            self.assertEqual(cross['regions'][0]['shape'],'profile')
            self.assertEqual(cross['regions'][0]['openings'][0]['center'],[11.,-2.])
            spec=dict(id='A',kind='full',at=11.,parent='R')
            full,half=sections(part,'F',[spec,dict(spec,id='B',kind='half',divider=-2.,side='bottom')])
            self.assertEqual(len(full['regions']),2)
            self.assertEqual(len(half['regions']),1)
            self.assertAlmostEqual(full['area_mm2'],2*half['area_mm2'])
            self.assertTrue(half['regions'][0]['outer']['edges'])

        def test_original_face_and_false_inputs_do_not_generate_hatching(self):
            solid=BRepPrimAPI_MakeBox(15.,30.,22.).Shape()
            base=dict(kind='break',id='cross',at=4.)
            for z in (0.,-5.,22.):
                row,=sections(solid,'U',[dict(base,at=z)])
                self.assertEqual((row['status'],row['regions']),('uncertain',[]))
            for requests in ([base,base],[dict(base,at=True)],[dict(base,depth=4.)],
                             [dict(base,shown=[])],[dict(base,shown=[dict(xy=[2,4],hatched=1)])],
                             [dict(base,kind='half')],[dict(base,kind='full')]):
                with self.assertRaises(ValueError):sections(solid,'U',requests)

        def test_half_ring_uses_arcs_and_half_the_area(self):
            solid=BRepAlgoAPI_Cut(cylinder(10.),cylinder(4.,-6.,36.)).Shape()
            spec=dict(id='S',kind='half',parent='U',at=5.,divider=8.,side='right')
            rec,=sections(solid,'R',[spec])
            self.assertAlmostEqual(rec['area_mm2'],42*pi,places=4)
            rim=rec['regions'][0]['outer']['edges']
            self.assertTrue(any('sweep_rad' in arc for arc in rim))

        def test_cut_path_drives_hatch_and_marks_wrong_display_side(self):
            part=BRepPrimAPI_MakeBox(18.,12.,10.).Shape()
            spec=dict(id='Q',kind='half',parent='R',cut_path=[[4,15],[4,6],[-2,6]],
                      arrows=[[1,0],[0,-1]],shown_side='bottom')
            rec=review(part,{'F':dict(sections=[spec],scan=False)})
            row,=rec['F']['sections']
            self.assertEqual([row[k] for k in ('action','side','at','divider','status')],
                             ['switch_half','top',4.,6.,'review'])
            self.assertAlmostEqual(row['area_mm2'],18.*4.)
            item,=export(rec,True)['projection_review']['tasks']
            self.assertIn('上半剖',item['reason'])
            self.assertEqual(item['evidence']['shown_side'],'bottom')
            done,=sections(part,'F',[dict(spec,shown_side='top')])
            self.assertEqual(done['status'],'agrees')
            no,=sections(part,'F',[dict(spec,arrows=[[1,0],[0,1]])])
            self.assertEqual((no['status'],no['regions']),('uncertain',[]))
            for extra in (dict(at=4),dict(side='bottom'),dict(cut_path=[[2,5],[5,7]]),
                          dict(divider=6),dict(arrows=None),dict(shown_side='rear')):
                with self.assertRaises(ValueError):sections(part,'F',[dict(spec,**extra)])

        def test_hatch_excludes_original_face_at_cut_depth(self):
            blank=BRepPrimAPI_MakeBox(42.,25.,19.).Shape()
            recess=BRepPrimAPI_MakeBox(gp_Pnt(17.,-1.,8.),gp_Pnt(43.,26.,20.)).Shape()
            stepped=BRepAlgoAPI_Cut(blank,recess).Shape()
            spec=dict(id='Q',kind='half',parent='F',cut_path=[[4,21],[4,8],[45,8]],
                      shown=[dict(xy=[33,4],hatched=True),dict(xy=[12,20],hatched=True)])
            row,=sections(stepped,'U',[spec])
            self.assertEqual(row['side'],'right')
            self.assertEqual(row['coincident_faces'],1)
            self.assertEqual([q['action']for q in row['checks']],['clear_hatch','keep'])
            self.assertAlmostEqual(row['area_mm2'],13.*25.)
            only_face,=sections(stepped,'U',[dict(spec,cut_path=[[20,21],[20,8],[47,8]])])
            self.assertEqual(only_face['status'],'uncertain')
            end,=sections(stepped,'U',[dict(id='ep',kind='break',at=8.)])
            self.assertEqual(end['status'],'uncertain')
